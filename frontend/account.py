"""Account page.

Logged out: log in / sign up in a centred card with the logo.
Logged in: a profile header, then tabs Profile, Security (password, devices), Plan and
a red Danger zone. ?section=plan (from upgrade screens) opens the Plan tab."""
from __future__ import annotations

import time

import streamlit as st

from backend import auth_service as auth
from backend.security import DEFAULT_TIMEZONE
from config import IMAGES_DIR, REMEMBER_ME_DAYS
from frontend import auth_cookie, nav, ui
from frontend.auth_helpers import (
    PASSWORD_RULES, USERNAME_RULES, current_user,
    flash, local_time, login, logout, plan_label,
)
from frontend.messages import safe_call

REMEMBER_LABEL = f"Remember me for {REMEMBER_ME_DAYS} days"
REMEMBER_HELP = "Stay logged in on this browser. Don't tick this on a shared computer."
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

# Shown in the timezone pickers; the user's own zone is added if it isn't listed.
COMMON_TIMEZONES = [
    DEFAULT_TIMEZONE,  # Asia/Kolkata first
    "UTC",
    "Asia/Karachi", "Asia/Dhaka", "Asia/Kathmandu", "Asia/Colombo", "Asia/Dubai",
    "Asia/Riyadh", "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney",
    "Europe/London", "Europe/Berlin", "Europe/Paris", "Africa/Cairo", "Africa/Lagos",
    "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
    "America/Toronto", "America/Sao_Paulo",
]


def _timezone_options(current: str | None = None) -> list[str]:
    if current and current not in COMMON_TIMEZONES:
        return [current, *COMMON_TIMEZONES]
    return COMMON_TIMEZONES


# ---- logged out -------------------------------------------------------------
def _lockout_remaining() -> int:
    until = st.session_state.get("login_locked_until")
    if until is None:
        return 0
    remaining = int(until - time.time()) + 1
    if remaining <= 0:
        st.session_state.pop("login_locked_until", None)
        return 0
    return remaining


def _login_tab() -> None:
    remaining = _lockout_remaining()
    if remaining:
        ui.info_callout(f"Too many failed attempts. Please wait {remaining} seconds before trying again.", "error")

    with st.form("login_form"):
        login_name = st.text_input("Username or email")
        password = st.text_input("Password", type="password")
        remember = st.checkbox(REMEMBER_LABEL, help=REMEMBER_HELP, key="login_remember")
        submitted = st.form_submit_button("Log in", type="primary", icon=":material/login:",
                                          disabled=bool(remaining), width="stretch")

    if not submitted:
        return
    if _lockout_remaining():  # guard against a stale page
        return
    if not login_name.strip() or not password:
        ui.info_callout("Please enter your username (or email) and password.", "error")
        return

    ok, user = safe_call(auth.authenticate, login_name, password)
    if not ok:
        return
    if user is None:
        failures = st.session_state.get("login_failures", 0) + 1
        if failures >= MAX_LOGIN_ATTEMPTS:
            st.session_state["login_failures"] = 0
            st.session_state["login_locked_until"] = time.time() + LOCKOUT_SECONDS
            st.rerun()  # redraw with the form locked
        st.session_state["login_failures"] = failures
        left = MAX_LOGIN_ATTEMPTS - failures
        ui.info_callout(f"Incorrect username/email or password. {left} attempt{'s' if left != 1 else ''} left.", "error")
        return

    login(user)
    if remember:
        auth_cookie.remember(user)
    flash("success", f"Welcome back, {user.username}!")
    st.rerun()


def _signup_tab() -> None:
    with st.form("signup_form"):
        username = st.text_input("Username", help=USERNAME_RULES, max_chars=20)
        email = st.text_input("Email")
        password = st.text_input("Password", type="password", help=PASSWORD_RULES)
        confirm = st.text_input("Confirm password", type="password")
        timezone = st.selectbox("Timezone", COMMON_TIMEZONES, index=0,
                                help="Used to show your workout times and meetings in local time.")
        st.caption(PASSWORD_RULES)
        remember = st.checkbox(REMEMBER_LABEL, help=REMEMBER_HELP, key="signup_remember")
        submitted = st.form_submit_button("Create free account", type="primary",
                                          icon=":material/person_add:", width="stretch")

    if not submitted:
        return
    ok, user = safe_call(auth.register_user, username, email, password, confirm, timezone)
    if not ok:
        return

    login(user)
    if remember:
        auth_cookie.remember(user)
    flash("success", f"Welcome to TrackiT, {user.username}! Your free account is ready.")
    st.rerun()


def _logged_out_view() -> None:
    _, middle, _ = st.columns([1, 2, 1])
    with middle, st.container(border=True):
        with st.container(horizontal_alignment="center"):
            st.image(str(IMAGES_DIR / "track3.jpg"), width=120, alt="TrackiT logo")
            st.title("Welcome to TrackiT", anchor=False, text_alignment="center")
            st.caption("Log in, or create a free account in under a minute.", text_alignment="center")
        log_in, sign_up = st.tabs([":material/login: Log in", ":material/person_add: Sign up"])
        with log_in:
            _login_tab()
        with sign_up:
            _signup_tab()
    _, middle, _ = st.columns([1, 2, 1])
    with middle:
        ui.info_callout("A free account includes Blogs, videos, recipes and Community Support. "
                        "Upgrade any time for the Virtual Coach, Dashboard and more.", "tip")


# ---- logged in --------------------------------------------------------------
def _profile_header(user) -> None:
    with st.container(border=True):
        name_col, plan_col = st.columns([3, 1], vertical_alignment="center")
        with name_col:
            st.title(f":material/account_circle: {user.username}", anchor=False)
            st.caption(user.email)
        with plan_col, st.container(horizontal_alignment="right"):
            ui.plan_badge(plan_label(user))
        ui.stat_row([
            {"label": "Member since", "value": local_time(user.created_at, user, "%b %Y"),
             "icon": ":material/calendar_month:"},
            {"label": "Timezone", "value": user.timezone.split("/")[-1].replace("_", " "),
             "icon": ":material/schedule:", "help": user.timezone},
            {"label": "Last login", "value": local_time(user.last_login_at, user, "%d %b"),
             "icon": ":material/history:",
             "help": f"{local_time(user.last_login_at, user)} ({user.timezone})"},
        ])


def _edit_profile(user) -> None:
    ui.section("Profile", "Your email and the timezone used for workout times and meetings.",
               ":material/badge:")
    with st.form("profile_form"):
        email = st.text_input("Email", value=user.email)
        options = _timezone_options(user.timezone)
        timezone = st.selectbox("Timezone", options, index=options.index(user.timezone))
        submitted = st.form_submit_button("Save profile", type="primary", icon=":material/save:")
    if submitted:
        new_email = email if email.strip().lower() != user.email else None
        new_tz = timezone if timezone != user.timezone else None
        if new_email is None and new_tz is None:
            ui.info_callout("Nothing to change.", "info")
            return
        ok, _ = safe_call(auth.update_profile, user.id, email=new_email, timezone=new_tz)
        if not ok:
            return
        flash("success", "Profile updated.")
        st.rerun()


def _change_password(user) -> None:
    ui.section("Password", "Changing it logs you out on every other device.", ":material/key:")
    with st.form("password_form", clear_on_submit=True):
        old = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password", help=PASSWORD_RULES)
        confirm = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Change password", type="primary", icon=":material/save:")
    if submitted:
        ok, _ = safe_call(auth.change_password, user.id, old, new, confirm)
        if not ok:
            return
        auth_cookie.forget(revoke=False)   # the service already revoked every token
        flash("success", "Password changed. Other devices have been logged out.")
        st.rerun()


def _plan(user) -> None:
    pending = st.session_state.get("pending_plan")
    ui.section("Plan", None, ":material/workspace_premium:")
    ui.info_callout("**Demo only:** switching plans is instant and free. No payment is taken.",
                    "info", icon=":material/science:")
    free, premium = st.columns(2)
    with free, st.container(border=True, height="stretch"):
        st.markdown("#### Free")
        ui.plan_badge("Free")
        st.markdown("- Blogs, videos and recipes\n- Community Support and FAQs\n- Your account")
    with premium, st.container(border=True, height="stretch"):
        st.markdown("#### Premium")
        ui.plan_badge("Premium")
        st.markdown("- Everything in Free\n- Exercises with the Virtual Coach\n- Posture Fixer\n"
                    "- Dashboard and coach chat\n- Coach meetings")
    if user.access_level == "premium":
        ui.info_callout("You're on **Premium**: all features are unlocked.", "success")
        target, label = "free", "Switch to Free"
    else:
        target, label = "premium", "Upgrade to Premium"

    if pending != target:
        if st.button(label, key="plan_start", type="primary" if target == "premium" else "secondary",
                     icon=":material/star:" if target == "premium" else ":material/arrow_downward:"):
            st.session_state["pending_plan"] = target
            st.rerun()
        return

    warning = ("Switch to Free? You'll lose access to Premium pages (your data is kept)."
               if target == "free" else "Upgrade to Premium? (Demo: no payment needed.)")
    ui.info_callout(warning, "warning")
    confirm_col, cancel_col = st.columns(2)
    if confirm_col.button("Yes, confirm", key="plan_confirm", type="primary", width="stretch"):
        st.session_state.pop("pending_plan", None)
        ok, _ = safe_call(auth.set_access_level, user.id, target)
        if not ok:
            return
        flash("success", "Welcome to Premium! Every feature is unlocked." if target == "premium" else "You're now on the Free plan.")
        st.rerun()
    if cancel_col.button("Cancel", key="plan_cancel", width="stretch"):
        st.session_state.pop("pending_plan", None)
        st.rerun()


def _delete_account(user) -> None:
    with st.container(border=True, key="danger_zone"):
        ui.section(":red[Danger zone]", None, ":material/dangerous:")
        st.markdown("**Delete account**")
        ui.info_callout("This permanently deletes your account and all your workouts, meetings "
                        "and chat history. It can't be undone.", "error")
        with st.form("delete_form", clear_on_submit=True):
            password = st.text_input("Type your password to confirm", type="password")
            understood = st.checkbox("I understand this cannot be undone.")
            submitted = st.form_submit_button("Delete my account", type="primary", icon=":material/delete_forever:")
        if submitted:
            if not understood:
                ui.info_callout("Please tick the box to confirm.", "error")
                return
            ok, _ = safe_call(auth.delete_account, user.id, password)
            if not ok:
                return
            auth_cookie.forget(revoke=False)   # tokens were deleted with the account
            logout(message="Your account has been deleted.")
            st.rerun()


def _devices(user) -> None:
    ui.section("Devices", None, ":material/devices:")
    st.write(f"\"{REMEMBER_LABEL}\" keeps you logged in on a browser. If you used it on a device you "
             "no longer use, or think someone else has access, log out everywhere.")
    if st.button("Log out of all devices", key="logout_all", icon=":material/logout:"):
        ok, _ = safe_call(auth.revoke_all_tokens, user.id)
        if ok:
            auth_cookie.forget(revoke=False)
            logout(message="You've been logged out of all devices.")
            st.rerun()


TABS = {"profile": ":material/badge: Profile", "security": ":material/lock: Security",
        "plan": ":material/workspace_premium: Plan", "danger": ":material/dangerous: Danger zone"}


def _logged_in_view(user) -> None:
    _profile_header(user)
    # The tab key keeps the open tab across reruns; ?section=plan picks it on arrival.
    wanted = st.query_params.get(nav.ACCOUNT_SECTION_PARAM)
    default = TABS["plan"] if wanted == "plan" else TABS["profile"]
    profile, security, plan, danger = st.tabs(list(TABS.values()), default=default, key="account_tabs")
    with profile:
        _edit_profile(user)
    with security:
        _change_password(user)
        st.divider()
        _devices(user)
    with plan:
        _plan(user)
    with danger:
        _delete_account(user)


def run():
    user = current_user()
    if user is None:
        _logged_out_view()
    else:
        _logged_in_view(user)
