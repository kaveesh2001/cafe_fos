import json
import re
from collections import namedtuple
from datetime import date, datetime
from decimal import Decimal
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from services import (
    analytics_service,
    audit_service,
    auth_service,
    checkout_service,
    closing_service,
    menu_service,
    order_service,
)
from utils import file_handler
from utils.exceptions import (
    AlreadyClosedError,
    AuthenticationError,
    CafeError,
    DatabaseError,
    DataFileError,
    InvalidInputError,
    ItemNotFoundError,
    OutOfStockError,
    PermissionDeniedError,
)

HOST = "127.0.0.1"
PORT = 8000
WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 2_000_000  # bytes (a photo sent as text is about 1.4 MB at most)

# A handler returns this instead of a dict when the answer is a file (a photo), not JSON.
FileAnswer = namedtuple("FileAnswer", "content content_type")

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

# Which HTTP status each kind of error becomes (anything else CafeError = 400).
STATUS_FOR_ERROR = {
    AuthenticationError: 401,
    PermissionDeniedError: 403,
    ItemNotFoundError: 404,
    OutOfStockError: 409,
    AlreadyClosedError: 409,
    DatabaseError: 500,
    DataFileError: 500,
}
SERIOUS_ERRORS = (DatabaseError, DataFileError)

COOKIE_NAME = "cafe_session"
COOKIE_FLAGS = "HttpOnly; SameSite=Strict; Path=/"   # JavaScript cannot read it; other sites cannot send it


def required_role(method, path):
    """Who may call this API route? "admin", or "any" (any logged-in user)."""
    if path.startswith(("/api/analytics/", "/api/closing", "/api/audit")):
        return "admin"
    if method == "POST" and path.startswith("/api/menu"):
        return "admin"
    if method == "DELETE" or path.endswith("/void"):
        return "admin"                                   # only an admin may void an order
    return "any"


# ---------- small helpers ----------

def to_json(value):
    """Tell json.dumps how to write types it does not know."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):  # check datetime before date
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Cannot write {type(value).__name__} as JSON")


def query_value(query, name, default=None):
    values = query.get(name)
    return values[0] if values else default


def field(body, name):
    """Get a required field from the JSON body."""
    if not isinstance(body, dict) or body.get(name) is None:
        raise InvalidInputError(f"'{name}' is required.")
    return body[name]


def range_args(query):
    return {
        "start": query_value(query, "start"),
        "end": query_value(query, "end"),
        "days": query_value(query, "days", 7),
    }


# ---------- API handlers: each returns (status, data) ----------

def api_list_menu(params, query, body):
    keyword = query_value(query, "q")
    if keyword:
        items = menu_service.search_items(keyword)
    else:
        items = menu_service.get_all_items(category=query_value(query, "category"))
    return 200, [item.to_dict() for item in items]


def api_low_stock(params, query, body):
    return 200, [item.to_dict() for item in menu_service.low_stock_items()]


def api_get_menu_item(params, query, body):
    return 200, menu_service.get_item(params[0]).to_dict()


def api_add_menu_item(params, query, body):
    item = menu_service.add_item(
        field(body, "name"),
        field(body, "category"),
        field(body, "price"),
        body.get("stock", 0),
        by=body["_user"],
    )
    return 201, item.to_dict()


def api_change_price(params, query, body):
    item = menu_service.update_price(params[0], field(body, "price"), by=body["_user"])
    return 200, item.to_dict()


def api_restock(params, query, body):
    item = menu_service.restock(params[0], field(body, "quantity"), by=body["_user"])
    return 200, item.to_dict()


def api_menu_image(params, query, body):
    content, content_type = menu_service.get_image(params[0])
    return 200, FileAnswer(content, content_type)


def api_set_image(params, query, body):
    return 200, menu_service.set_image(params[0], field(body, "image"), by=body["_user"]).to_dict()


def api_remove_image(params, query, body):
    return 200, menu_service.remove_image(params[0], by=body["_user"]).to_dict()


def api_hide(params, query, body):
    return 200, menu_service.deactivate_item(params[0], by=body["_user"]).to_dict()


def api_list_orders(params, query, body):
    return 200, order_service.list_orders(query_value(query, "limit", 20))


def api_preview_order(params, query, body):
    return 200, checkout_service.preview(body)


def api_create_order(params, query, body):
    return 201, checkout_service.checkout(body)


def api_get_order(params, query, body):
    return 200, order_service.get_order(params[0])


def api_get_receipt(params, query, body):
    return 200, {"order_id": int(params[0]), "receipt": file_handler.read_receipt(params[0])}


def api_void_order(params, query, body):
    order = order_service.void_order(
        params[0], field(body, "reason"), body["_user"], restock=bool(body.get("restock", True))
    )
    return 200, order


def api_cancel_order(params, query, body):
    """Old address, kept so nothing breaks: it now VOIDS the order, it never deletes it."""
    order_service.void_order(params[0], body.get("reason") or "Cancelled by admin", body["_user"])
    return 200, {"cancelled": int(params[0]), "status": "void"}


def api_closing_preview(params, query, body):
    return 200, closing_service.preview(query_value(query, "day"), query_value(query, "float", 0))


def api_closing_history(params, query, body):
    return 200, closing_service.list_closings(query_value(query, "limit", 10))


def api_closing_summary(params, query, body):
    return 200, closing_service.history_summary(query_value(query, "limit", 10))


def api_close_day(params, query, body):
    counted = field(body, "counted_cash")
    return 201, closing_service.close_day(
        body.get("day"), counted, body.get("opening_float", 0), body.get("note"), body["_user"]
    )


def api_summary(params, query, body):
    return 200, analytics_service.summary(**range_args(query))


def api_daily(params, query, body):
    return 200, analytics_service.daily_sales(**range_args(query))


def api_hourly(params, query, body):
    return 200, analytics_service.sales_by_hour(**range_args(query))


def api_top(params, query, body):
    limit = query_value(query, "limit", 5)
    return 200, analytics_service.top_items(**range_args(query), limit=limit)


def api_categories(params, query, body):
    return 200, analytics_service.sales_by_category(**range_args(query))


def api_payments(params, query, body):
    return 200, analytics_service.payment_split(**range_args(query))


def api_unsold(params, query, body):
    return 200, analytics_service.unsold_items(**range_args(query))


def api_audit(params, query, body):
    return 200, audit_service.recent(query_value(query, "limit", 100))


# (HTTP method, URL pattern, handler). (\d+) captures an id.
ROUTES = [
    ("GET", r"/api/menu", api_list_menu),
    ("GET", r"/api/menu/low-stock", api_low_stock),
    ("GET", r"/api/menu/(\d+)", api_get_menu_item),
    ("POST", r"/api/menu", api_add_menu_item),
    ("POST", r"/api/menu/(\d+)/price", api_change_price),
    ("POST", r"/api/menu/(\d+)/restock", api_restock),
    ("POST", r"/api/menu/(\d+)/hide", api_hide),
    ("GET", r"/api/menu/(\d+)/image", api_menu_image),
    ("POST", r"/api/menu/(\d+)/image", api_set_image),
    ("DELETE", r"/api/menu/(\d+)/image", api_remove_image),
    ("GET", r"/api/orders", api_list_orders),
    ("POST", r"/api/orders/preview", api_preview_order),
    ("POST", r"/api/orders", api_create_order),
    ("GET", r"/api/orders/(\d+)", api_get_order),
    ("GET", r"/api/orders/(\d+)/receipt", api_get_receipt),
    ("POST", r"/api/orders/(\d+)/void", api_void_order),
    ("DELETE", r"/api/orders/(\d+)", api_cancel_order),
    ("GET", r"/api/closing/preview", api_closing_preview),
    ("GET", r"/api/closing/summary", api_closing_summary),
    ("GET", r"/api/closing", api_closing_history),
    ("POST", r"/api/closing", api_close_day),
    ("GET", r"/api/analytics/summary", api_summary),
    ("GET", r"/api/analytics/daily", api_daily),
    ("GET", r"/api/analytics/hourly", api_hourly),
    ("GET", r"/api/analytics/top", api_top),
    ("GET", r"/api/analytics/categories", api_categories),
    ("GET", r"/api/analytics/payments", api_payments),
    ("GET", r"/api/analytics/unsold", api_unsold),
    ("GET", r"/api/audit", api_audit),
]


def find_route(method, path):
    for route_method, pattern, handler in ROUTES:
        if route_method != method:
            continue
        match = re.fullmatch(pattern, path)
        if match:
            return handler, match.groups()
    raise ItemNotFoundError(f"No API route for {method} {path}.")


# ---------- the HTTP part ----------

class CafeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def do_DELETE(self):
        self.handle_request("DELETE")

    def handle_request(self, method):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            self.handle_api(method, path, query)
        elif method == "GET":
            self.serve_static(path)
        else:
            self.send_json(405, {"error": "Method not allowed."})

    # ---------- who is calling? ----------

    def session_token(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        return cookies[COOKIE_NAME].value if COOKIE_NAME in cookies else None

    def require_user(self):
        user = auth_service.user_for_token(self.session_token())
        if user is None:
            raise AuthenticationError("Please log in.")
        return user

    def check_access(self, method, path):
        user = self.require_user()
        if required_role(method, path) == "admin" and user["role"] != "admin":
            raise PermissionDeniedError("Only an admin can do that.")
        return user

    def handle_auth(self, method, path):
        """Login, logout and 'who am I'. Returns (status, data, extra headers)."""
        if method == "POST" and path == "/api/auth/login":
            body = self.read_body()
            token, user = auth_service.login(field(body, "username"), field(body, "password"))
            cookie = f"{COOKIE_NAME}={token}; {COOKIE_FLAGS}; Max-Age={auth_service.SESSION_SECONDS}"
            return 200, user, {"Set-Cookie": cookie}
        if method == "POST" and path == "/api/auth/logout":
            auth_service.logout(self.session_token())
            return 200, {"ok": True}, {"Set-Cookie": f"{COOKIE_NAME}=; {COOKIE_FLAGS}; Max-Age=0"}
        if method == "GET" and path == "/api/auth/me":
            return 200, self.require_user(), {}
        raise ItemNotFoundError(f"No API route for {method} {path}.")

    # ---------- the API ----------

    def handle_api(self, method, path, query):
        headers = {}
        try:
            if path.startswith("/api/auth/"):
                status, data, headers = self.handle_auth(method, path)
            else:
                handler, params = find_route(method, path)
                user = self.check_access(method, path)   # 401 / 403 stop here
                body = self.read_body() if method == "POST" else {}
                if isinstance(body, dict):
                    body["_user"] = user["username"]     # login una user, browser eken enawa nowei
                status, data = handler(params, query, body)
                if isinstance(data, FileAnswer):
                    self.send_file(data)
                    return
        except CafeError as error:
            status = STATUS_FOR_ERROR.get(type(error), 400)
            data = {"error": str(error)}
            if isinstance(error, SERIOUS_ERRORS):
                file_handler.log_error(error)
        except Exception as error:  # last safety net
            file_handler.log_error(error)
            status, data = 500, {"error": "Something unexpected went wrong."}
        self.send_json(status, data, headers)

    def read_body(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError as error:
            raise InvalidInputError("Bad Content-Length header.") from error
        if length < 0 or length > MAX_BODY:
            raise InvalidInputError("Request body is too large.")

        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InvalidInputError("Request body is not valid JSON.") from error

    def send_json(self, status, data, headers=None):
        payload = json.dumps(data, default=to_json).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def send_file(self, answer):
        """Send a photo. Its address has ?v=<version>, so the browser may keep it for a year."""
        self.send_response(200)
        self.send_header("Content-Type", answer.content_type)
        self.send_header("Content-Length", str(len(answer.content)))
        self.send_header("Cache-Control", "private, max-age=31536000")
        self.send_header("X-Content-Type-Options", "nosniff")   # the browser must not guess the type
        self.end_headers()
        self.wfile.write(answer.content)

    def serve_static(self, path):
        relative = "index.html" if path == "/" else path.lstrip("/")
        file_path = (WEB_DIR / relative).resolve()

        # Never serve anything outside the web folder (blocks ../ tricks).
        if WEB_DIR.resolve() not in file_path.parents or not file_path.is_file():
            self.send_json(404, {"error": f"File not found: {path}"})
            return

        content = file_path.read_bytes()
        mime = MIME_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)


def run():
    try:
        server = ThreadingHTTPServer((HOST, PORT), CafeHandler)
    except OSError as error:
        print(f"Cannot start the server on port {PORT}: {error}")
        return

    print(f"Lanka Brew Cafe server: http://{HOST}:{PORT}   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()