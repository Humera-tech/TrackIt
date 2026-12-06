"""'Remember me' login with a browser cookie.

- The cookie `trackit_auth` holds a random token (never a password). The database
  keeps only its SHA-256 (backend/auth_service: create_remember_token & co).
- Reading: st.context.cookies (the cookies the browser sent when the page loaded).
- Writing/deleting: a tiny st.components.v2 component (built into Streamlit, no
  extra package). Its JavaScript runs on the app page, so it sets the cookie for
  the app's own site: path=/, SameSite=Lax, 30 days, Secure when not on localhost.
  JavaScript can't set HttpOnly cookies; the token is still useless once revoked
  or expired, and only its hash is stored.

Cookie changes are queued in session state and applied by render_cookie_ops(),
which app.py calls on every run. The component confirms each change, then the
queued change is removed.

Sessions that use a token (logged in from the cookie, or with "remember me" ticked)
keep only the token's SHA-256 in session state. current_user() re-checks it on every
run (check_session_token), so revoking a token logs that browser out straight away.
"""
from __future__ import annotations

import logging
import secrets
from urllib.parse import urlparse

import streamlit as st

from backend import auth_service as auth
from config import AUTH_COOKIE_NAME, REMEMBER_ME_DAYS
from frontend.auth_helpers import TOKEN_HASH_KEY, login

log = logging.getLogger("trackit.auth")

K_OP = "auth_cookie_op"            # queued {"op": "set"/"delete", "value", "nonce"}
K_TOKEN_HASH = TOKEN_HASH_KEY      # SHA-256 of this session's token (never the raw token)
K_CHECKED = "auth_cookie_checked"  # the cookie was already tried in this session
COMPONENT_KEY = "auth_cookie_component"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}

_JS = """
export default function(component) {
  const { data, setTriggerValue } = component;
  if (!data || !data.op || !data.nonce) return;
  window.__trackitCookieOps = window.__trackitCookieOps || {};
  if (window.__trackitCookieOps[data.nonce]) return;   // apply each change once
  window.__trackitCookieOps[data.nonce] = true;
  const parts = [data.name + "=" + (data.op === "set" ? encodeURIComponent(data.value) : ""),
                 "path=/", "SameSite=Lax", "max-age=" + (data.op === "set" ? data.max_age : 0)];
  if (data.secure) parts.push("Secure");
  document.cookie = parts.join("; ");
  setTriggerValue("done", data.nonce);
}
"""
_cookie_component = st.components.v2.component("trackit_auth_cookie", js=_JS)


def _is_secure_site() -> bool:
    """Secure cookies everywhere except localhost (plain http is fine there)."""
    try:
        host = (urlparse(st.context.url or "").hostname or "").lower()
    except Exception:
        host = ""
    return host not in LOCAL_HOSTS


def _queue(op: str, value: str = "") -> None:
    st.session_state[K_OP] = {"op": op, "value": value, "nonce": secrets.token_hex(8)}


def render_cookie_ops() -> None:
    """Apply a queued cookie change (call once per run, e.g. in the sidebar)."""
    op = st.session_state.get(K_OP)
    if not op:
        return
    result = _cookie_component(
        key=COMPONENT_KEY, height=0, on_done_change=lambda: None,
        data={"op": op["op"], "value": op["value"], "nonce": op["nonce"], "name": AUTH_COOKIE_NAME,
              "max_age": REMEMBER_ME_DAYS * 24 * 60 * 60, "secure": _is_secure_site()},
    )
    if getattr(result, "done", None) == op["nonce"]:
        st.session_state.pop(K_OP, None)


def remember(user) -> None:
    """Create a 30-day token for `user` and store it in the browser cookie."""
    try:
        raw = auth.create_remember_token(user.id, user_agent=st.context.headers.get("User-Agent"))
    except Exception:
        log.exception("Could not create a remember-me token")
        return
    st.session_state[K_TOKEN_HASH] = auth.hash_token(raw)
    _queue("set", raw)


def forget(revoke: bool = True) -> None:
    """Delete the cookie (and revoke its token). Call before logout()."""
    token_hash = st.session_state.pop(K_TOKEN_HASH, None)
    raw = st.context.cookies.get(AUTH_COOKIE_NAME)
    if revoke and (token_hash or raw):
        try:
            auth.revoke_token_hash(token_hash) if token_hash else auth.revoke_token(raw)
        except Exception:
            log.exception("Could not revoke a remember-me token")
    if token_hash or raw:
        _queue("delete")


def check_session_token(user_id: int) -> bool:
    """For sessions that use a token: is it still valid? Sessions without one (plain
    password login) always pass. On False the caller logs the user out."""
    token_hash = st.session_state.get(K_TOKEN_HASH)
    if token_hash is None:
        return True
    if auth.token_is_valid(user_id, token_hash):
        return True
    st.session_state.pop(K_TOKEN_HASH, None)
    _queue("delete")   # the browser's cookie is useless now
    return False


def try_cookie_login():
    """Once per browser session: log in silently from a valid cookie.
    Returns the user, or None. An invalid/expired cookie is deleted."""
    if st.session_state.get(K_CHECKED):
        return None
    st.session_state[K_CHECKED] = True
    raw = st.context.cookies.get(AUTH_COOKIE_NAME)
    if not raw:
        return None
    try:
        user = auth.get_user_by_token(raw)
    except Exception:
        log.exception("Remember-me login failed")
        return None
    if user is None:
        _queue("delete")
        return None
    login(user)
    st.session_state[K_TOKEN_HASH] = auth.hash_token(raw)
    return user
