"""The activity log (audit log): who did what, and when.

Rows are only ever ADDED. Nothing in the program changes or deletes them.
"""

from utils import file_handler
from utils.database import execute, fetch_all
from utils.exceptions import DatabaseError
from utils.validation import validate_int


def record(username, action, target="", details=""):
    """Add one line to the activity log.

    If the log cannot be written, the real work (the sale, the void...) must still succeed,
    so the error is only written to errors.log."""
    try:
        execute(
            "INSERT INTO audit_log (username, action, target, details) VALUES (%s, %s, %s, %s)",
            (str(username or "-")[:40], action[:40], str(target)[:80], str(details)[:500]),
        )
    except DatabaseError as error:
        file_handler.log_error(error)


def recent(limit=100):
    """The newest log lines first."""
    limit = validate_int(limit, "limit", 1, 500)
    return fetch_all(
        "SELECT audit_id, at, username, action, target, details FROM audit_log "
        "ORDER BY audit_id DESC LIMIT %s",
        (limit,),
    )