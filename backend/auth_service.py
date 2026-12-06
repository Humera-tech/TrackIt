"""Account use-cases: register, log in, change password, profile, plan, delete,
and "remember me" tokens.

Each function opens its own transaction (get_session) and returns model objects,
or raises an AuthError subclass. Errors carry codes, never UI text; the frontend
maps them to messages.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import Engine, delete, select
from sqlalchemy.exc import IntegrityError

from backend import repositories as repo
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import ACCESS_LEVELS, AuthToken, User, utcnow
from backend.security import (
    DEFAULT_TIMEZONE, dummy_hash, hash_password, is_valid_email, is_valid_timezone,
    is_valid_username, normalize_email, normalize_username, password_problems, verify_password,
)
from config import REMEMBER_ME_DAYS


# ---- errors -----------------------------------------------------------------
class AuthError(ServiceError):
    """Base class for account errors. `code` is stable and machine-readable."""
    code = "auth_error"


class InvalidUsernameError(AuthError):
    code, field = "invalid_username", "username"


class InvalidEmailError(AuthError):
    code, field = "invalid_email", "email"


class InvalidPasswordError(AuthError):
    code, field = "invalid_password", "password"

    def __init__(self, problems: list[str]):
        super().__init__(f"{self.code}: {', '.join(problems)}")
        self.problems = problems  # security.PW_* codes


class PasswordMismatchError(AuthError):
    code, field = "password_mismatch", "confirm"


class InvalidTimezoneError(AuthError):
    code, field = "invalid_timezone", "timezone"


class UsernameTakenError(AuthError):
    code, field = "username_taken", "username"


class EmailTakenError(AuthError):
    code, field = "email_taken", "email"


class WrongPasswordError(AuthError):
    """The current password given to confirm a change/deletion is wrong."""
    code, field = "wrong_password", "password"


class UserNotFoundError(AuthError):
    code = "user_not_found"


class InvalidAccessLevelError(AuthError):
    code, field = "invalid_access_level", "access_level"


class RegistrationError(AuthError):
    """Every problem found in a sign-up form at once (so the UI can list them all)."""
    code = "registration_failed"

    def __init__(self, errors: list[AuthError]):
        super().__init__(", ".join(e.code for e in errors))
        self.errors = errors


# ---- helpers ----------------------------------------------------------------
def _password_error(password: str, confirm: str | None) -> list[AuthError]:
    errors: list[AuthError] = []
    problems = password_problems(password)
    if problems:
        errors.append(InvalidPasswordError(problems))
    if confirm is not None and password != confirm:
        errors.append(PasswordMismatchError())
    return errors


def _require_user(session, user_id: int) -> User:
    user = repo.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise UserNotFoundError()
    return user


# ---- use-cases --------------------------------------------------------------
def register_user(username: str, email: str, password: str, confirm: str,
                  timezone: str | None = None, *, engine: Engine | None = None) -> User:
    """Create a free account. Raises RegistrationError listing every problem."""
    username, email = normalize_username(username), normalize_email(email)
    timezone = timezone or DEFAULT_TIMEZONE

    errors: list[AuthError] = []
    if not is_valid_username(username):
        errors.append(InvalidUsernameError())
    if not is_valid_email(email):
        errors.append(InvalidEmailError())
    errors += _password_error(password, confirm)
    if not is_valid_timezone(timezone):
        errors.append(InvalidTimezoneError())

    with get_session(engine) as session:
        if is_valid_username(username) and repo.get_user_by_username(session, username):
            errors.append(UsernameTakenError())
        if is_valid_email(email) and repo.get_user_by_email(session, email):
            errors.append(EmailTakenError())
        if errors:
            raise RegistrationError(errors)
        try:
            return repo.create_user(session, username, hash_password(password), email,
                                    access_level="free", timezone=timezone)
        except IntegrityError:
            # Someone registered the same name/email between our check and insert.
            session.rollback()
            taken = (UsernameTakenError() if repo.get_user_by_username(session, username)
                     else EmailTakenError())
            raise RegistrationError([taken]) from None


def authenticate(username_or_email: str, password: str, *, engine: Engine | None = None) -> User | None:
    """The user if the credentials are right and the account is active, else None.

    Unknown user, wrong password and inactive account all return None, and a
    password hash is always checked, so the response doesn't reveal which it was.
    """
    with get_session(engine) as session:
        user = repo.get_user_by_login(session, username_or_email)
        ok = verify_password(password, user.password_hash if user else dummy_hash())
        if not (user and ok and user.is_active):
            return None
        user.last_login_at = utcnow()
        return user


def change_password(user_id: int, old: str, new: str, confirm: str | None = None,
                    *, engine: Engine | None = None) -> None:
    with get_session(engine) as session:
        user = _require_user(session, user_id)
        if not verify_password(old, user.password_hash):
            raise WrongPasswordError()
        errors = _password_error(new, confirm)
        if errors:
            raise errors[0]
        user.password_hash = hash_password(new)
        # A new password logs out every "remember me" device.
        session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))


def update_profile(user_id: int, email: str | None = None, timezone: str | None = None,
                   *, engine: Engine | None = None) -> User:
    """Change email and/or timezone. None means 'leave as is'."""
    with get_session(engine) as session:
        user = _require_user(session, user_id)
        if email is not None:
            email = normalize_email(email)
            if not is_valid_email(email):
                raise InvalidEmailError()
            other = repo.get_user_by_email(session, email)
            if other is not None and other.id != user.id:
                raise EmailTakenError()
            user.email = email
        if timezone is not None:
            if not is_valid_timezone(timezone):
                raise InvalidTimezoneError()
            user.timezone = timezone
        try:
            session.flush()
        except IntegrityError:
            raise EmailTakenError() from None
        return user


def set_access_level(user_id: int, access_level: str, *, engine: Engine | None = None) -> User:
    """Mock upgrade/downgrade between 'free' and 'premium'. No payment involved."""
    if access_level not in ACCESS_LEVELS:
        raise InvalidAccessLevelError()
    with get_session(engine) as session:
        user = _require_user(session, user_id)
        user.access_level = access_level
        return user


def delete_account(user_id: int, password: str, *, engine: Engine | None = None) -> None:
    """Permanently delete the account and (by cascade) all of the user's data."""
    with get_session(engine) as session:
        user = _require_user(session, user_id)
        if not verify_password(password, user.password_hash):
            raise WrongPasswordError()
        session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
        repo.delete_user(session, user)


# ---- "remember me" tokens ---------------------------------------------------------
TOKEN_BYTES = 32        # secrets.token_urlsafe(32): ~43 characters, 256 bits of randomness
MAX_TOKEN_LENGTH = 200  # anything longer can't be one of ours


def hash_token(raw: str) -> str:
    """SHA-256 hex of a raw token: what the database stores (and the session may keep)."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_remember_token(user_id: int, user_agent: str | None = None, *, days: int = REMEMBER_ME_DAYS,
                          engine: Engine | None = None) -> str:
    """Create a login token valid for `days` and return the RAW token (store it only in
    the user's cookie). The database keeps just its SHA-256 hash."""
    raw = secrets.token_urlsafe(TOKEN_BYTES)
    now = utcnow()
    with get_session(engine) as session:
        _require_user(session, user_id)
        session.add(AuthToken(user_id=user_id, token_hash=hash_token(raw), created_at=now,
                              expires_at=now + timedelta(days=days),
                              user_agent=(user_agent or None) and user_agent[:255]))
    return raw


def get_user_by_token(raw: str | None, *, engine: Engine | None = None) -> User | None:
    """The active user for a valid, unexpired token (and record its use), else None.
    Expired tokens are deleted when seen."""
    if not raw or len(raw) > MAX_TOKEN_LENGTH:
        return None
    with get_session(engine) as session:
        token = session.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(raw)))
        if token is None:
            return None
        now = utcnow()
        if token.expires_at <= now:
            session.delete(token)
            return None
        user = repo.get_user_by_id(session, token.user_id)
        if user is None or not user.is_active:
            return None
        token.last_used_at = now
        user.last_login_at = now
        return user


def revoke_token(raw: str | None, *, engine: Engine | None = None) -> bool:
    """Delete one token (on logout). Returns True if it existed."""
    if not raw or len(raw) > MAX_TOKEN_LENGTH:
        return False
    with get_session(engine) as session:
        result = session.execute(delete(AuthToken).where(AuthToken.token_hash == hash_token(raw)))
        return bool(result.rowcount)


def token_is_valid(user_id: int, token_hash: str | None, *, engine: Engine | None = None) -> bool:
    """Is this token (by hash) still there, unexpired and the user's? One indexed lookup
    (token_hash is unique). Used on every run for sessions that came from a cookie."""
    if not token_hash:
        return False
    with get_session(engine) as session:
        found = session.scalar(
            select(AuthToken.id).where(AuthToken.token_hash == token_hash, AuthToken.user_id == user_id,
                                       AuthToken.expires_at > utcnow())
        )
        return found is not None


def revoke_token_hash(token_hash: str | None, *, engine: Engine | None = None) -> bool:
    """Delete one token by its hash. Returns True if it existed."""
    if not token_hash:
        return False
    with get_session(engine) as session:
        result = session.execute(delete(AuthToken).where(AuthToken.token_hash == token_hash))
        return bool(result.rowcount)


def revoke_all_tokens(user_id: int, *, engine: Engine | None = None) -> int:
    """Delete all of a user's tokens ("log out of all devices"). Returns how many."""
    with get_session(engine) as session:
        result = session.execute(delete(AuthToken).where(AuthToken.user_id == user_id))
        return result.rowcount or 0


def purge_expired_tokens(*, engine: Engine | None = None) -> int:
    """Delete expired tokens (run at startup). Returns how many."""
    with get_session(engine) as session:
        result = session.execute(delete(AuthToken).where(AuthToken.expires_at <= utcnow()))
        return result.rowcount or 0
