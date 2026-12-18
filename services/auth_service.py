"""Staff accounts, password hashing and login sessions.

Logins and wrong-password tries are kept in the DATABASE, not in Python's memory,
so restarting the server (or a new deploy) does not log everyone out.
"""

import hashlib
import hmac
import secrets

from services import audit_service
from utils.database import execute, fetch_all
from utils.exceptions import AuthenticationError, DatabaseError, InvalidInputError
from utils.validation import validate_choice, validate_text

ROLES = ("admin", "cashier")
ITERATIONS = 200_000            # how slow one password check is (slow = hard to guess)
SESSION_SECONDS = 8 * 60 * 60   # a login lasts one shift
MIN_PASSWORD_LENGTH = 8
MAX_FAILURES = 5                # wrong passwords allowed ...
LOCK_MINUTES = 5                # ... within this many minutes


# ---------- passwords: never store the real one ----------

def hash_password(password, salt=None):
    """Return 'salt$hash' (both in hex). A new random salt is used for every user."""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return salt.hex() + "$" + digest.hex()


def verify_password(password, stored):
    try:
        salt_hex, _ = stored.split("$")
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def token_hash(token):
    """The database keeps only a hash of the login token, never the token itself.

    Someone who steals a copy of the database still cannot log in with it."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_DUMMY_HASH = hash_password("not-a-real-password")   # used when the username does not exist


# ---------- users (the database part) ----------

def create_user(username, password, role="cashier"):
    username = validate_text(username, "username", 3, 40).strip().lower()
    role = validate_choice(role, "role", ROLES)
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidInputError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    try:
        execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
            (username, hash_password(password), role),
        )
    except DatabaseError as error:
        if "Duplicate" in str(error):
            raise InvalidInputError("That username is already taken.") from error
        raise
    return {"username": username, "role": role}


# ---------- login / sessions ----------

def _check_not_locked(username):
    rows = fetch_all(
        "SELECT COUNT(*) AS tries FROM login_failures "
        "WHERE username = %s AND failed_at > NOW() - INTERVAL %s MINUTE",
        (username, LOCK_MINUTES),
    )
    if rows[0]["tries"] >= MAX_FAILURES:
        raise AuthenticationError("Too many wrong passwords. Try again in a few minutes.")


def login(username, password):
    """Check the password. Returns (token, user). Raises AuthenticationError."""
    username = str(username or "").strip().lower()[:40]
    password = str(password or "")
    _check_not_locked(username)

    rows = fetch_all(
        "SELECT user_id, username, password_hash, role FROM users "
        "WHERE username = %s AND is_active = 1",
        (username,),
    )
    stored = rows[0]["password_hash"] if rows else _DUMMY_HASH
    matches = verify_password(password, stored)

    if not rows or not matches:
        execute("INSERT INTO login_failures (username) VALUES (%s)", (username,))
        audit_service.record(username, "login_failed")
        # One message for both cases, so nobody can learn which usernames exist.
        raise AuthenticationError("Wrong username or password.")

    user = {"user_id": rows[0]["user_id"], "username": rows[0]["username"], "role": rows[0]["role"]}
    token = secrets.token_urlsafe(32)

    execute("DELETE FROM login_failures WHERE username = %s", (username,))
    execute("DELETE FROM sessions WHERE expires_at < NOW()")            # tidy up old logins
    execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) "
        "VALUES (%s, %s, NOW() + INTERVAL %s SECOND)",
        (token_hash(token), user["user_id"], SESSION_SECONDS),
    )
    audit_service.record(user["username"], "login")
    return token, user


def user_for_token(token):
    """The logged-in user for this cookie value, or None.

    The JOIN with users means a switched-off account (is_active = 0) is logged out at once."""
    if not token or len(token) > 100:
        return None
    rows = fetch_all(
        "SELECT u.user_id, u.username, u.role FROM sessions s "
        "JOIN users u ON u.user_id = s.user_id "
        "WHERE s.token_hash = %s AND s.expires_at > NOW() AND u.is_active = 1",
        (token_hash(token),),
    )
    return rows[0] if rows else None


def logout(token):
    user = user_for_token(token)
    if token:
        execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash(token),))
    if user:
        audit_service.record(user["username"], "logout")