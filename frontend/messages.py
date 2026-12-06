"""User-facing text for service errors, a safe wrapper for service calls,
and toasts that survive st.rerun().

Every ServiceError `code` used by auth_service, workout_service,
meeting_service and stats_service has a sentence here.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

import streamlit as st

from backend import security
from backend.errors import ServiceError
from config import COACH_TIMEZONE, MEETING_END, MEETING_START


def _callout(text, kind):
    from frontend.ui import info_callout
    info_callout(text, kind)


log = logging.getLogger("trackit.ui")

GENERIC_ERROR = "Something went wrong, please try again."

USERNAME_RULES = (f"{security.USERNAME_MIN}–{security.USERNAME_MAX} characters: letters, numbers "
                  "and underscore. Not case-sensitive.")
PASSWORD_RULES = (f"At least {security.PASSWORD_MIN_LENGTH} characters, with at least one letter "
                  f"and one number (max {security.PASSWORD_MAX_BYTES} bytes).")

_PASSWORD_PROBLEMS = {
    security.PW_TOO_SHORT: f"at least {security.PASSWORD_MIN_LENGTH} characters",
    security.PW_NO_LETTER: "at least one letter",
    security.PW_NO_DIGIT: "at least one number",
    security.PW_TOO_LONG: f"at most {security.PASSWORD_MAX_BYTES} bytes (about {security.PASSWORD_MAX_BYTES} plain characters)",
}

_COACH_HOURS = f"{MEETING_START:%H:%M}–{MEETING_END:%H:%M} ({COACH_TIMEZONE})"

# code -> sentence. {placeholders} are filled from the error's details.
MESSAGES: dict[str, str] = {
    # generic / shared
    "service_error": GENERIC_ERROR,
    "auth_error": GENERIC_ERROR,
    "workout_error": GENERIC_ERROR,
    "meeting_error": GENERIC_ERROR,
    "stats_error": GENERIC_ERROR,
    "user_not_found": "Your account could not be found. Please log in again.",
    "invalid_timezone": "Please choose a timezone from the list.",
    # auth
    "invalid_username": f"Invalid username. {USERNAME_RULES}",
    "invalid_email": "Please enter a valid email address, like name@example.com.",
    "invalid_password": "That password doesn't meet the rules. " + PASSWORD_RULES,
    "password_mismatch": "The passwords don't match.",
    "username_taken": "That username is already taken. Please choose another.",
    "email_taken": "An account with that email already exists. Try logging in instead.",
    "wrong_password": "Your current password is incorrect.",
    "invalid_access_level": "Unknown plan.",
    "registration_failed": "Please fix the problems above and try again.",
    # workouts
    "naive_datetime": "The workout time is missing its timezone. Please restart the timer.",
    "end_not_after_start": "The workout must end after it starts.",
    "duration_out_of_range": "A workout must last between {min_s} seconds and {max_s_minutes} minutes "
                             "(this one was {duration_s} seconds).",
    "invalid_level": "Please choose a level: Beginner, Intermediate or Advanced.",
    "invalid_rep_count": "Reps must be a whole number of 0 or more.",
    "invalid_value": "Please enter a number of 0 or more.",
    "notes_too_long": "Notes can be at most {max_length} characters.",
    "unknown_exercise": "That exercise doesn't exist.",
    "invalid_form_score": "The form score must be between 0 and 100.",
    "workout_not_found": "That workout no longer exists. It may already have been deleted.",
    # meetings
    "slot_in_past": "That time has already passed. Please pick a later slot.",
    "too_far_ahead": "You can book up to {days_ahead} days ahead.",
    "outside_coach_hours": f"The coach is available {_COACH_HOURS}.",
    "not_on_slot_boundary": "Meetings start on the hour or half hour ({slot_minutes}-minute slots).",
    "slot_taken": "Sorry, someone just booked that slot. Please choose another time.",
    "too_many_upcoming": "You already have {limit} upcoming meetings. Cancel one to book another.",
    "topic_too_long": "The topic can be at most {max_length} characters.",
    "meeting_not_found": "That meeting no longer exists.",
    "meeting_not_cancellable": "This meeting can't be cancelled.",
    "meeting_not_cancellable:not_booked": "This meeting is already cancelled or finished.",
    "meeting_not_cancellable:already_started": "This meeting has already started, so it can't be cancelled.",
    # posture
    "posture_error": GENERIC_ERROR,
    "posture_duration_out_of_range": "A posture session must last at least {min_s} seconds "
                                     "(this one was {duration_s} seconds). Nothing was saved.",
    "invalid_good_seconds": "The good-posture time is invalid. Please start a new session.",
    "invalid_posture_score": "The posture score must be between 0 and 100.",
    "invalid_posture_event": "Some posture alerts couldn't be saved. Please start a new session.",
    "posture_session_not_found": "That posture session no longer exists.",
    # coach chat
    "chat_error": GENERIC_ERROR,
    "chat_not_configured": "The coach chat isn't set up yet: no API key was found in .streamlit/secrets.toml.",
    "chat_misconfigured": "The coach chat is set up with an unknown provider. Use gemini, openai or anthropic.",
    "chat_sdk_missing": "The coach chat needs the {package} package. Run: pip install {package}",
    "empty_message": "Please type a message first.",
    "message_too_long": "Messages can be at most {max_length} characters (yours has {length}).",
    "chat_daily_limit": "You've used all {limit} coach messages for today. Come back tomorrow!",
    "chat_provider_auth": "The AI provider rejected the API key. Please check [chat] api_key in secrets.toml.",
    "chat_provider_rate_limit": "The AI provider is busy or the key's quota is used up. Please try again in a minute.",
    "chat_provider_timeout": "The coach took too long to answer. Please try again.",
    "chat_provider_error": "The coach couldn't answer right now. Please try again in a moment.",
    "chat_provider_error:bad_request": "The AI provider refused the request (model {model} may not be "
                                       "available for this key). Check [chat] model in secrets.toml.",
    "chat_provider_error:empty_reply": "The coach sent an empty reply. Please rephrase and try again.",
    # stats
    "start_after_end": "The start date must be on or before the end date.",
    "range_too_long": "Please choose a range of at most {max_days} days (about 2 years).",
    "invalid_frame": "Please choose Daily, Weekly, Monthly or Quarterly.",
    "invalid_metric": "Please choose Duration, Reps or Sessions.",
}


def messages_for(err: ServiceError) -> list[str]:
    """Friendly sentence(s) for an error (several for a sign-up with many problems)."""
    errors = getattr(err, "errors", None)
    if errors:  # auth_service.RegistrationError
        return [msg for e in errors for msg in messages_for(e)]
    problems = getattr(err, "problems", None)
    if err.code == "invalid_password" and problems:
        return [f"Password needs {', '.join(_PASSWORD_PROBLEMS.get(p, p) for p in problems)}."]

    details = dict(getattr(err, "details", {}) or {})
    if "max_s" in details:
        details["max_s_minutes"] = details["max_s"] // 60
    reason = details.get("reason")
    template = MESSAGES.get(f"{err.code}:{reason}") if reason else None
    template = template or MESSAGES.get(err.code, GENERIC_ERROR)
    try:
        return [template.format(**details)]
    except (KeyError, IndexError, ValueError):
        return [template]


def show_error(err: ServiceError) -> None:
    for message in messages_for(err):
        _callout(message, "error")


def safe_call(fn: Callable[..., Any], *args, **kwargs) -> tuple[bool, Any]:
    """Run a service call. Returns (True, result) or (False, None) after showing
    a friendly error. Unexpected exceptions are logged with a traceback."""
    try:
        return True, fn(*args, **kwargs)
    except ServiceError as err:
        show_error(err)
    except Exception:
        log.exception("Unexpected error in %s", getattr(fn, "__qualname__", fn))
        _callout(GENERIC_ERROR, "error")
    return False, None


# ---- toasts that survive a rerun -------------------------------------------
_TOAST_KEY = "pending_toasts"


def toast_after_rerun(message: str, icon: str | None = None) -> None:
    """Queue a toast to show on the next run (use before st.rerun())."""
    st.session_state.setdefault(_TOAST_KEY, []).append((message, icon))


def show_pending_toasts() -> None:
    for message, icon in st.session_state.pop(_TOAST_KEY, []):
        st.toast(message, icon=icon)
