"""Coach chat (Premium): talk to TrackiT Coach, an AI fitness assistant that knows
your TrackiT numbers. Replies are streamed; history is saved per user.

Layout: messages-left bar + Clear chat, the coach's greeting (avatar), suggestion
chips (st.pills), the conversation, the chat input and a small disclaimer."""
from __future__ import annotations

import logging

import streamlit as st

from backend.chat import chat_service
from backend.chat.providers import DEFAULT_MODELS, KEY_URLS, PROVIDERS
from backend.errors import ServiceError
from config import CHAT_MAX_MESSAGE_CHARS
from frontend.auth_helpers import require_premium
from frontend.messages import GENERIC_ERROR, messages_for, safe_call, show_error, toast_after_rerun
from frontend import ui
from frontend.ui import page_header


log = logging.getLogger("trackit.chat")

COACH = "TrackiT Coach"
DISCLAIMER = (f":material/info: {COACH} gives general fitness tips, not medical advice. "
              "For pain, injury or a health condition, please talk to a doctor.")
GREETING = (f"Hi, I'm **{COACH}**. I can see your workout numbers (never your email or password), "
            "so ask me about technique, a training plan, posture or what to eat.")
SUGGESTIONS = [
    "Make me a 4-week push-up plan",
    "Why do my hips sag in plank?",
    "What should I eat after a workout?",
    "How am I doing this week?",
]
AVATARS = {"user": ":material/person:", "assistant": ":material/sports:"}
K_PENDING = "chat_pending_prompt"   # a suggestion button that was clicked


def _setup_help(status) -> None:
    provider = status.provider or "gemini"
    if status.problem == "chat_sdk_missing":
        st.info(f"**The coach chat needs one more package.** Install it in your virtual environment, "
                f"then restart the app:", icon=":material/package_2:")
        st.code(f"pip install {status.package}", language="bash")
        return
    st.info(
        "**The coach chat isn't set up yet.**\n\n"
        f"1. Get an API key: [{provider.title()} API keys]({KEY_URLS.get(provider, KEY_URLS['gemini'])}).\n"
        "2. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (if you haven't already).\n"
        "3. Add your key under `[chat]` and restart the app:",
        icon=":material/key:",
    )
    st.code(f'[chat]\nprovider = "{provider}"      # {" | ".join(PROVIDERS)}\n'
            f'api_key = "paste-your-key-here"\nmodel = ""                # empty = {DEFAULT_MODELS[provider]}',
            language="toml")
    if status.problem == "chat_misconfigured":
        ui.info_callout("The `provider` value in secrets.toml isn't recognised. Use gemini, openai or "
                        "anthropic.", "warning")


def _top_bar(user, status) -> None:
    """Messages left today (bar + words) and the Clear chat popover."""
    left, right = st.columns([3, 1], vertical_alignment="center")
    used = max(status.limit - status.remaining, 0)
    left.progress(1 - used / status.limit if status.limit else 0.0,
                  text=f":material/chat: **{status.remaining}** of {status.limit} messages left today")
    with right.popover("Clear chat", icon=":material/delete:", width="stretch"):
        st.write(f"Delete your whole conversation with {COACH}? This can't be undone. "
                 "(Your messages left today don't change.)")
        if st.button("Yes, clear chat", type="primary", key="chat_clear_confirm", icon=":material/delete:"):
            ok, deleted = safe_call(chat_service.clear_history, user.id)
            if ok:
                toast_after_rerun(f"Chat cleared ({deleted} messages).", icon=":material/delete:")
                st.rerun()


def _pick_suggestion() -> None:
    """st.pills callback: send the chosen suggestion, then clear the selection."""
    choice = st.session_state.get("chat_suggestions")
    if choice:
        st.session_state[K_PENDING] = choice
    st.session_state["chat_suggestions"] = None


def _suggestions(disabled: bool) -> None:
    st.pills("Try one of these", SUGGESTIONS, key="chat_suggestions", on_change=_pick_suggestion,
             disabled=disabled)


def _reply(user, prompt: str) -> bool:
    """Send `prompt` and stream the answer. Returns True when a reply was saved."""
    with st.chat_message("user", avatar=AVATARS["user"]):
        st.markdown(prompt)
    try:
        stream = chat_service.send_message(user.id, prompt)
    except ServiceError as err:
        show_error(err)
        return False
    except Exception:
        log.exception("Chat send failed")
        ui.info_callout(GENERIC_ERROR, "error")
        return False
    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        try:
            with st.spinner(f"{COACH} is thinking…"):
                first = next(stream, None)
            if first is None:   # stream ended without text (the service raises for that, but be safe)
                return False

            def rest():
                yield first
                yield from stream
            st.write_stream(rest())
            return True
        except ServiceError as err:
            for message in messages_for(err):
                ui.info_callout(message, "error")
        except Exception:
            log.exception("Chat streaming failed")
            ui.info_callout(GENERIC_ERROR, "error")
    return False


def app():
    user = require_premium(key="guard_chatbot")
    if user is None:
        return
    page_header("Coach chat", "Ask about exercises, form, posture, workout plans or food.", ":material/forum:")

    ok, status = safe_call(chat_service.chat_status, user.id)
    if not ok:
        return
    if not status.configured:
        _setup_help(status)
        st.caption(DISCLAIMER)
        return
    _top_bar(user, status)

    ok, past = safe_call(chat_service.history, user.id, 50)
    if not ok:
        return
    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        st.markdown(GREETING)
    for m in past:
        with st.chat_message(m.role, avatar=AVATARS.get(m.role)):
            st.markdown(m.content)

    pending = st.session_state.pop(K_PENDING, None)
    if pending is None:
        _suggestions(disabled=status.remaining <= 0)

    if status.remaining <= 0:
        ui.info_callout(f"You've used all {status.limit} coach messages for today. Come back tomorrow!",
                        "info", icon=":material/hourglass_empty:")
    typed = st.chat_input(f"Ask {COACH}…", max_chars=CHAT_MAX_MESSAGE_CHARS,
                          disabled=status.remaining <= 0, key="chat_input")
    st.caption(DISCLAIMER)
    prompt = typed or pending
    if prompt and status.remaining > 0:
        if _reply(user, prompt):
            st.rerun()   # redraw the history and the "messages left" counter


if __name__ == "__main__":
    app()
