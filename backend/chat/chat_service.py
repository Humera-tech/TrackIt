"""Coach chat use-cases: history, limits, and sending a message with a streamed reply.

    reply = send_message(user_id, text)   # validates, saves the user message, may raise ChatError
    for chunk in reply:                   # streams the provider's reply; saved when finished
        ...

send_message checks everything that can be checked *before* returning, so the
UI can show an error instead of an empty reply. Errors raised while streaming
are ChatError too. Limits:
- a message is 1..CHAT_MAX_MESSAGE_CHARS characters (after trimming);
- CHAT_DAILY_LIMIT answered messages per user per local day (user's timezone).
  Only messages that got a reply count, so provider failures don't use up the quota.
  The count is kept in chat_usage, so clearing the chat doesn't reset it.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterator
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine

from backend import repositories as repo
from backend.chat import coach_prompt
from backend.chat.providers import (
    KEY_URLS, SDK_PACKAGES, ChatConfig, ChatProvider, ProviderError, get_provider, load_config,
    sdk_installed,
)
from backend.db import get_session
from backend.errors import ServiceError
from backend.models import ChatMessage, ChatUsage
from backend.security import is_valid_timezone
from config import CHAT_DAILY_LIMIT, CHAT_HISTORY_MESSAGES, CHAT_MAX_MESSAGE_CHARS

log = logging.getLogger(__name__)

INTERRUPTED_SUFFIX = "\n\n*(reply interrupted)*"


# ---- errors -------------------------------------------------------------------
class ChatError(ServiceError):
    code = "chat_error"


class ChatUserNotFoundError(ChatError):
    code = "user_not_found"


class ChatNotConfiguredError(ChatError):
    code = "chat_not_configured"          # no API key (details: provider, key_url)


class ChatMisconfiguredError(ChatError):
    code = "chat_misconfigured"           # unknown provider name in secrets


class ChatSdkMissingError(ChatError):
    code = "chat_sdk_missing"             # details: package


class EmptyMessageError(ChatError):
    code = "empty_message"
    field = "message"


class MessageTooLongError(ChatError):
    code = "message_too_long"
    field = "message"


class DailyLimitError(ChatError):
    code = "chat_daily_limit"             # details: limit


class ProviderAuthError(ChatError):
    code = "chat_provider_auth"           # key rejected


class ProviderRateLimitError(ChatError):
    code = "chat_provider_rate_limit"     # the provider's own rate limit / quota


class ProviderTimeoutError(ChatError):
    code = "chat_provider_timeout"


class ProviderFailedError(ChatError):
    code = "chat_provider_error"          # details: reason (bad_request | unavailable | error)


def _from_provider(err: ProviderError, config: ChatConfig | None) -> ChatError:
    provider = config.provider if config else None
    model = config.model if config else None
    if err.kind == "config":
        return (ChatMisconfiguredError(provider=err.details.get("provider")) if "Unknown" in str(err)
                else ChatNotConfiguredError(provider=provider, key_url=KEY_URLS.get(provider)))
    if err.kind == "missing_sdk":
        return ChatSdkMissingError(package=err.details.get("package") or SDK_PACKAGES.get(provider))
    if err.kind == "auth":
        return ProviderAuthError(provider=provider)
    if err.kind == "rate_limit":
        return ProviderRateLimitError(provider=provider)
    if err.kind == "timeout":
        return ProviderTimeoutError(provider=provider)
    return ProviderFailedError(provider=provider, model=model, reason=err.kind)


# ---- status -----------------------------------------------------------------------
@dataclass(frozen=True)
class ChatStatus:
    configured: bool           # key set, provider name valid and its SDK installed
    provider: str | None
    model: str | None
    used_today: int            # answered messages today (user's local day)
    limit: int
    problem: str | None = None  # error code when not usable: chat_not_configured | chat_misconfigured | chat_sdk_missing
    package: str | None = None  # the SDK to install when problem == chat_sdk_missing

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used_today)


@dataclass(frozen=True)
class ChatMessageView:
    id: int
    role: str
    content: str
    created_at: datetime


def _local_today(tz: str, now: datetime | None = None) -> date:
    zone = ZoneInfo(tz if is_valid_timezone(tz) else "UTC")
    return (now or datetime.now(timezone.utc)).astimezone(zone).date()


def _used_today(session, user_id: int, tz: str, now: datetime | None = None) -> int:
    return session.scalar(
        select(ChatUsage.count).where(ChatUsage.user_id == user_id, ChatUsage.day == _local_today(tz, now))
    ) or 0


def _count_reply(session, user_id: int) -> None:
    """Add one answered message to today's usage (the user's local day)."""
    user = repo.get_user_by_id(session, user_id)
    day = _local_today(user.timezone if user else "UTC")
    usage = session.scalar(select(ChatUsage).where(ChatUsage.user_id == user_id, ChatUsage.day == day))
    if usage is None:
        session.add(ChatUsage(user_id=user_id, day=day, count=1))
    else:
        usage.count += 1
    session.flush()


def _active_user(session, user_id: int):
    user = repo.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise ChatUserNotFoundError()
    return user


def chat_status(user_id: int, *, secrets: dict | None = None, engine: Engine | None = None) -> ChatStatus:
    """Is the chat set up, and how many messages are left today?"""
    with get_session(engine) as session:
        user = _active_user(session, user_id)
        used = _used_today(session, user_id, user.timezone)
    try:
        config = load_config(secrets)
    except ProviderError:
        return ChatStatus(False, None, None, used, CHAT_DAILY_LIMIT, problem="chat_misconfigured")
    if not config.configured:
        return ChatStatus(False, config.provider, config.model, used, CHAT_DAILY_LIMIT, problem="chat_not_configured")
    if not sdk_installed(config.provider):
        return ChatStatus(False, config.provider, config.model, used, CHAT_DAILY_LIMIT,
                          problem="chat_sdk_missing", package=SDK_PACKAGES[config.provider])
    return ChatStatus(True, config.provider, config.model, used, CHAT_DAILY_LIMIT)


def history(user_id: int, limit: int = 50, *, engine: Engine | None = None) -> list[ChatMessageView]:
    """The latest messages, oldest first."""
    with get_session(engine) as session:
        return [ChatMessageView(m.id, m.role, m.content, m.created_at)
                for m in repo.list_chat_messages(session, user_id, limit=limit)]


def clear_history(user_id: int, *, engine: Engine | None = None) -> int:
    """Delete all of the user's chat messages. Returns how many were deleted.
    Today's usage count is kept, so the daily limit is not reset."""
    with get_session(engine) as session:
        _active_user(session, user_id)
        result = session.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id))
        return result.rowcount or 0


# ---- sending --------------------------------------------------------------------------
def _prepare_messages(rows: list[ChatMessage]) -> list[dict]:
    """Make the history valid for every provider: start with a user message, and
    alternate roles. A user message that never got a reply (failed earlier) is
    dropped when another user message follows it."""
    out: list[dict] = []
    for m in rows:
        if m.role == "user" and out and out[-1]["role"] == "user":
            out[-1] = {"role": "user", "content": m.content}
        elif m.role == "assistant" and (not out or out[-1]["role"] == "assistant"):
            continue
        else:
            out.append({"role": m.role, "content": m.content})
    return out


def send_message(user_id: int, text: str, *, provider: ChatProvider | None = None,
                 secrets: dict | None = None, engine: Engine | None = None,
                 now: datetime | None = None) -> Iterator[str]:
    """Validate and save the user's message, then return an iterator over the reply.

    Raises (before returning) EmptyMessageError, MessageTooLongError,
    DailyLimitError, ChatNotConfiguredError, ChatSdkMissingError, ChatMisconfiguredError.
    The iterator may raise ProviderAuthError, ProviderRateLimitError,
    ProviderTimeoutError or ProviderFailedError. `provider` is for tests.
    """
    text = (text or "").strip()
    if not text:
        raise EmptyMessageError()
    if len(text) > CHAT_MAX_MESSAGE_CHARS:
        raise MessageTooLongError(max_length=CHAT_MAX_MESSAGE_CHARS, length=len(text))

    config = None
    if provider is None:
        try:
            config = load_config(secrets)
            provider = get_provider(config)
        except ProviderError as err:
            raise _from_provider(err, config) from err

    with get_session(engine) as session:
        user = _active_user(session, user_id)
        if _used_today(session, user_id, user.timezone, now) >= CHAT_DAILY_LIMIT:
            raise DailyLimitError(limit=CHAT_DAILY_LIMIT)
        repo.add_chat_message(session, user_id, "user", text)
        rows = repo.list_chat_messages(session, user_id, limit=CHAT_HISTORY_MESSAGES)
        messages = _prepare_messages(rows)
        try:
            context = coach_prompt.build_context(user, engine=engine)
        except Exception:
            log.warning("Coach context failed; replying without it", exc_info=True)
            context = None
    system_prompt = coach_prompt.build_system_prompt(context)
    return _stream(user_id, provider, system_prompt, messages, config, engine)


def _stream(user_id: int, provider: ChatProvider, system_prompt: str, messages: list[dict],
            config: ChatConfig | None, engine: Engine | None) -> Iterator[str]:
    parts: list[str] = []
    try:
        for chunk in provider.stream_reply(system_prompt, messages):
            parts.append(chunk)
            yield chunk
    except ProviderError as err:
        if parts:   # keep what arrived, so the conversation still makes sense
            _save_reply(user_id, "".join(parts) + INTERRUPTED_SUFFIX, engine)
        raise _from_provider(err, config) from err
    except GeneratorExit:   # the caller stopped reading (e.g. page rerun): keep the partial reply
        if parts:
            _save_reply(user_id, "".join(parts) + INTERRUPTED_SUFFIX, engine)
        raise
    reply = "".join(parts).strip()
    if not reply:
        raise ProviderFailedError(provider=getattr(provider, "name", None), reason="empty_reply")
    _save_reply(user_id, reply, engine)


def _save_reply(user_id: int, content: str, engine: Engine | None) -> None:
    try:
        with get_session(engine) as session:
            repo.add_chat_message(session, user_id, "assistant", content)
            _count_reply(session, user_id)
    except Exception:
        log.exception("Could not save the chat reply")
