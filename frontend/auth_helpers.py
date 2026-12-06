"""Session handling and page guards for the UI (navigation: frontend/nav.py).

Only the user's id is kept in st.session_state; the user row is re-read from the
database on every rerun so plan/profile changes show up immediately.
"""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from backend import repositories as repo
from backend.db import get_session
from backend.models import User
from frontend.messages import GENERIC_ERROR, PASSWORD_RULES, USERNAME_RULES  # noqa: F401 (re-exported)


def _callout(text, kind):
    from frontend.ui import info_callout
    info_callout(text, kind)


log = logging.getLogger("trackit.auth")

USER_ID_KEY = "user_id"
FLASH_KEY = "flash"                  # one-time (level, message) shown after a rerun

# Everything that belongs to a logged-in user's session (timer keys are matched by suffix).
TOKEN_HASH_KEY = "auth_token_hash"   # set by frontend/auth_cookie for remember-me sessions
AUTH_KEYS = (USER_ID_KEY, TOKEN_HASH_KEY, "pending_plan", "login_failures",
             "login_locked_until")
# Exercise state per slug: timer, locked level, last save, delete confirmation, Virtual Coach.
TIMER_SUFFIXES = ("_start_time", "_end_time", "_timer_level", "_last_save", "_confirm_delete",
                  "_coach_live", "_coach_playing", "_coach_pending", "_coach_preview")
# Posture Fixer state (camera bridge, draft session, last summary, ...).
SESSION_PREFIXES = ("posture_", "chat_")


# ---- session ----------------------------------------------------------------
def current_user() -> User | None:
    """The logged-in user, fresh from the database, or None."""
    user_id = st.session_state.get(USER_ID_KEY)
    if user_id is None:
        return None
    from frontend import auth_cookie  # local import: auth_cookie imports this module

    try:
        with get_session() as session:
            user = repo.get_user_by_id(session, user_id)
        token_ok = user is not None and auth_cookie.check_session_token(user.id)
    except Exception:  # database unavailable: stop this run with a clear message
        log.exception("Could not load the current user")
        _callout(GENERIC_ERROR, "error")
        st.stop()
    if user is not None and not token_ok:  # remember-me token revoked or expired elsewhere
        logout(message=None)
        flash("info", "You were logged out on this device.")
        return None
    if user is None or not user.is_active:  # deleted/deactivated elsewhere
        st.session_state.pop(USER_ID_KEY, None)
        st.session_state.pop(TOKEN_HASH_KEY, None)
        return None
    return user


def login(user: User) -> None:
    """Start a session for `user` (a remember-me token hash is added afterwards if used)."""
    st.session_state.pop(TOKEN_HASH_KEY, None)
    st.session_state[USER_ID_KEY] = user.id
    st.session_state.pop("login_failures", None)
    st.session_state.pop("login_locked_until", None)


def logout(message: str | None = "You have logged out.") -> None:
    """Remove all auth and exercise-timer state. Optionally flash a message."""
    for key in list(st.session_state.keys()):
        if key in AUTH_KEYS or str(key).endswith(TIMER_SUFFIXES) or str(key).startswith(SESSION_PREFIXES):
            del st.session_state[key]
    if message:
        flash("success", message)


def flash(level: str, message: str) -> None:
    st.session_state[FLASH_KEY] = (level, message)


def show_flash(container=st) -> None:
    """Show the pending one-time message, if any. It is cleared once shown, except while a
    remember-me cookie change is still being written: that triggers one more rerun, and
    the message must survive it (otherwise "Welcome" / "You have logged out." vanish)."""
    from frontend.auth_cookie import K_OP  # local import: auth_cookie imports this module

    cookie_pending = bool(st.session_state.get(K_OP))
    pending = st.session_state.get(FLASH_KEY) if cookie_pending else st.session_state.pop(FLASH_KEY, None)
    if pending:
        level, message = pending
        _callout(message, level if level in ("info", "success", "warning", "error") else "info")


# ---- guards -----------------------------------------------------------------
# frontend/nav.py already keeps logged-out visitors away from these pages and shows
# Free users an upgrade screen; the guards below are the second line of defence.
def require_login(key: str = "guard_login") -> User | None:
    """The user, or None after showing a friendly prompt with a link to Account."""
    user = current_user()
    if user is None:
        from frontend import ui

        ui.info_callout("Please log in or create a free account to see this page.", "info",
                        icon=":material/lock:")
        ui.cta_link("account", "Log in / Sign up", icon=":material/login:", widget_key=f"cta_{key}")
    return user


def require_premium(key: str = "guard_premium") -> User | None:
    """The user if on Premium; otherwise a prompt (log in, or upgrade) and None."""
    user = require_login(key=f"{key}_login")
    if user is None:
        return None
    if user.access_level != "premium":
        from frontend import nav, ui

        ui.info_callout("This feature is part of TrackiT Premium.", "info", icon=":material/star:")
        ui.cta_link("account", "See Premium plans", icon=":material/star:",
                    query={nav.ACCOUNT_SECTION_PARAM: "plan"}, widget_key=f"cta_{key}")
        return None
    return user


# ---- display helpers --------------------------------------------------------
def plan_label(user: User) -> str:
    return "Premium" if user.access_level == "premium" else "Free"


def local_time(dt: datetime | None, user: User, fmt: str = "%d %b %Y, %H:%M") -> str:
    """Format a UTC datetime in the user's timezone."""
    if dt is None:
        return "—"
    return dt.astimezone(ZoneInfo(user.timezone)).strftime(fmt)
