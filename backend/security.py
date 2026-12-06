"""Password hashing and input rules. Pure functions, no database, no UI text.

Validators return machine-readable problem codes; the frontend turns them into messages.
"""
from __future__ import annotations

import re
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

import bcrypt

DEFAULT_TIMEZONE = "Asia/Kolkata"

USERNAME_MIN, USERNAME_MAX = 3, 20
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_BYTES = 72  # bcrypt only uses the first 72 bytes; longer is rejected

_USERNAME_RE = re.compile(rf"^[a-z0-9_]{{{USERNAME_MIN},{USERNAME_MAX}}}$")
# Deliberately simple: something@something.tld, no spaces. Real proof is a confirmation mail.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_MAX_LENGTH = 254

# Password problem codes
PW_TOO_SHORT = "too_short"
PW_TOO_LONG = "too_long"
PW_NO_LETTER = "no_letter"
PW_NO_DIGIT = "no_digit"


# ---- normalisation ----------------------------------------------------------
def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


# ---- validation -------------------------------------------------------------
def is_valid_username(username: str) -> bool:
    """3–20 characters: letters, numbers, underscore (checked after lowercasing)."""
    return bool(_USERNAME_RE.fullmatch(normalize_username(username)))


def is_valid_email(email: str) -> bool:
    email = normalize_email(email)
    return len(email) <= EMAIL_MAX_LENGTH and bool(_EMAIL_RE.fullmatch(email))


def password_problems(password: str) -> list[str]:
    """Empty list = acceptable. Otherwise the PW_* codes that apply."""
    password = password or ""
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(PW_TOO_SHORT)
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        problems.append(PW_TOO_LONG)
    if not any(ch.isalpha() for ch in password):
        problems.append(PW_NO_LETTER)
    if not any(ch.isdigit() for ch in password):
        problems.append(PW_NO_DIGIT)
    return problems


@lru_cache(maxsize=1)
def _all_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(name: str) -> bool:
    """True for IANA zone names such as 'Asia/Kolkata' or 'UTC'."""
    if not name or name not in _all_timezones():
        return False
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


# ---- hashing ----------------------------------------------------------------
def hash_password(password: str) -> str:
    """bcrypt hash (salted, cost 12) as a str. Raises ValueError above 72 bytes."""
    raw = password.encode("utf-8")
    if len(raw) > PASSWORD_MAX_BYTES:
        raise ValueError(f"Password longer than {PASSWORD_MAX_BYTES} bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check. Any malformed input simply fails."""
    try:
        return bcrypt.checkpw((password or "").encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError, AttributeError):
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A real hash to verify against when a user doesn't exist, so a login
    attempt takes the same time whether or not the username is registered."""
    return hash_password("not-a-real-password-0")
