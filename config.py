"""All settings come from the .env file (or the environment), not from the code.

Never put .env in git: it holds passwords.
"""

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(path=BASE_DIR / ".env"):
    """Read KEY=value lines from .env into os.environ. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue                                   # skip empty lines and comments
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip()        # drop a comment after the value
        os.environ.setdefault(key.strip(), value)


load_dotenv()


def setting(name, default=None):
    """One setting. Without a default it must be in .env, or the program stops with a clear message."""
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Setting {name} is missing. Add it to the .env file.")
    return value


DB = {
    "host": setting("DB_HOST", "localhost"),
    "port": int(setting("DB_PORT", "3306")),
    "user": setting("DB_USER"),
    "password": setting("DB_PASSWORD"),
    "database": setting("DB_NAME", "cafe_pos"),
}


# ---------- time: always the cafe's clock, never the server's ----------

TIMEZONE = ZoneInfo(setting("APP_TIMEZONE", "Asia/Colombo"))


def now():
    """The time at the cafe right now. A cloud server usually runs on UTC (5.5 hours behind)."""
    return datetime.now(TIMEZONE).replace(tzinfo=None)


def today():
    """Today's date at the cafe."""
    return now().date()


def utc_offset():
    """'+05:30' for Sri Lanka. MySQL uses it, so NOW() and CURRENT_TIMESTAMP are cafe time too."""
    minutes = int(datetime.now(TIMEZONE).utcoffset().total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    hours, minutes = divmod(abs(minutes), 60)
    return f"{sign}{hours:02d}:{minutes:02d}"