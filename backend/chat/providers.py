"""LLM providers for the coach chat, behind one small interface:

    provider.stream_reply(system_prompt, messages) -> Iterator[str]

`messages` is a list of {"role": "user" | "assistant", "content": str}, oldest
first, starting with a user message and alternating (chat_service makes sure).

Chosen by .streamlit/secrets.toml:

    [chat]
    provider = "gemini"        # "gemini" (default) | "openai" | "anthropic"
    api_key = "..."
    model = ""                 # optional; empty = the default below

Only the selected provider's SDK is imported. Every SDK error is turned into a
ProviderError with a `kind` the service maps to an error code.
No Streamlit here: secrets are read with tomllib (via config).
"""
from __future__ import annotations

import importlib.util
import logging
import os
from dataclasses import dataclass
from typing import Iterator, Protocol

from config import CHAT_MAX_OUTPUT_TOKENS, CHAT_TIMEOUT_S, read_secrets

log = logging.getLogger(__name__)

PROVIDERS = ("gemini", "openai", "anthropic")
DEFAULT_PROVIDER = "gemini"
# Current general-purpose, fast/low-cost models per provider (checked Dec 2026).
# Override with [chat] model = "..." if your account uses a different one.
DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "openai": "gpt-5.5",
    "anthropic": "claude-haiku-5-5",
}
SDK_PACKAGES = {"gemini": "google-genai", "openai": "openai", "anthropic": "anthropic"}
SDK_MODULES = {"gemini": "google.genai", "openai": "openai", "anthropic": "anthropic"}
# Environment variables used when secrets.toml has no api_key (the SDKs' usual names).
KEY_ENV_VARS = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
}
KEY_URLS = {
    "gemini": "https://aistudio.google.com/apikey",
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/settings/keys",
}


class ProviderError(Exception):
    """kind: config | missing_sdk | auth | rate_limit | timeout | bad_request | unavailable | error"""

    def __init__(self, kind: str, message: str = "", **details):
        super().__init__(message or kind)
        self.kind = kind
        self.details = details


@dataclass(frozen=True)
class ChatConfig:
    provider: str
    api_key: str
    model: str
    timeout_s: float = CHAT_TIMEOUT_S
    max_output_tokens: int = CHAT_MAX_OUTPUT_TOKENS

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


class ChatProvider(Protocol):
    name: str
    model: str

    def stream_reply(self, system_prompt: str, messages: list[dict]) -> Iterator[str]: ...


# ---- configuration ------------------------------------------------------------
def load_config(secrets: dict | None = None) -> ChatConfig:
    """Read [chat] from secrets.toml (or the dict given). Raises ProviderError('config')
    for an unknown provider. A missing key gives a config with api_key == ""."""
    section = (secrets if secrets is not None else read_secrets()).get("chat") or {}
    provider = str(section.get("provider") or DEFAULT_PROVIDER).strip().lower()
    if provider not in PROVIDERS:
        raise ProviderError("config", f"Unknown chat provider {provider!r}", provider=provider)
    api_key = str(section.get("api_key") or "").strip()
    if not api_key:
        api_key = next((os.environ[v].strip() for v in KEY_ENV_VARS[provider] if os.environ.get(v)), "")
    model = str(section.get("model") or "").strip() or DEFAULT_MODELS[provider]
    return ChatConfig(provider=provider, api_key=api_key, model=model)


def sdk_installed(provider: str) -> bool:
    """Is the provider's SDK importable? (Checked without importing it.)"""
    try:
        return importlib.util.find_spec(SDK_MODULES[provider]) is not None
    except (ImportError, ValueError):   # e.g. no `google` namespace package at all
        return False


def get_provider(config: ChatConfig) -> ChatProvider:
    """Build the provider client. Imports only that provider's SDK."""
    if not config.configured:
        raise ProviderError("config", "No API key", provider=config.provider)
    cls = {"gemini": GeminiProvider, "openai": OpenAIProvider, "anthropic": AnthropicProvider}[config.provider]
    return cls(config)


# ---- error mapping --------------------------------------------------------------
def _classify(exc: Exception) -> ProviderError:
    """Map any SDK exception to a ProviderError kind (SDKs differ, so match loosely)."""
    if isinstance(exc, ProviderError):
        return exc
    name = type(exc).__name__.lower()
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None) or getattr(exc, "status", None)
    status = status if isinstance(status, int) else None
    text = str(exc).lower()
    if "timeout" in name or "timed out" in text:
        kind = "timeout"
    elif status in (401, 403) or "authentication" in name or "permission" in name or "api key" in text:
        kind = "auth"
    elif status == 429 or "ratelimit" in name or "resource_exhausted" in text or "quota" in text:
        kind = "rate_limit"
    elif status in (400, 404, 422) or "badrequest" in name or "notfound" in name:
        kind = "bad_request"   # most often a wrong model name
    elif (status is not None and status >= 500) or "connection" in name or "overloaded" in text:
        kind = "unavailable"
    else:
        kind = "error"
    log.warning("Chat provider error (%s): %s: %s", kind, type(exc).__name__, str(exc)[:300])
    return ProviderError(kind, str(exc)[:300], status=status)


def _missing_sdk(provider: str) -> ProviderError:
    return ProviderError("missing_sdk", f"{SDK_PACKAGES[provider]} is not installed",
                         package=SDK_PACKAGES[provider])


# ---- providers --------------------------------------------------------------------
class GeminiProvider:
    """Google Gemini via the google-genai SDK (`pip install google-genai`)."""

    name = "gemini"

    def __init__(self, config: ChatConfig):
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise _missing_sdk("gemini") from exc
        self.model = config.model
        self._types = types
        self._client = genai.Client(api_key=config.api_key,
                                    http_options=types.HttpOptions(timeout=int(config.timeout_s * 1000)))

    def stream_reply(self, system_prompt: str, messages: list[dict]) -> Iterator[str]:
        t = self._types
        contents = [t.Content(role="model" if m["role"] == "assistant" else "user",
                              parts=[t.Part(text=m["content"])]) for m in messages]
        # No max_output_tokens: on thinking models it also caps the hidden thinking and can
        # cut replies off. The system prompt keeps answers short instead.
        cfg = t.GenerateContentConfig(system_instruction=system_prompt, temperature=0.7)
        try:
            for chunk in self._client.models.generate_content_stream(model=self.model, contents=contents, config=cfg):
                text = getattr(chunk, "text", None)
                if text:
                    yield text
        except Exception as exc:
            raise _classify(exc) from exc


class OpenAIProvider:
    """OpenAI via the official SDK's Responses API (`pip install openai`)."""

    name = "openai"

    def __init__(self, config: ChatConfig):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise _missing_sdk("openai") from exc
        self.model = config.model
        self._client = OpenAI(api_key=config.api_key, timeout=config.timeout_s, max_retries=1)

    def stream_reply(self, system_prompt: str, messages: list[dict]) -> Iterator[str]:
        try:
            # No max_output_tokens: reasoning models count hidden reasoning against it.
            stream = self._client.responses.create(
                model=self.model, instructions=system_prompt, stream=True,
                input=[{"role": m["role"], "content": m["content"]} for m in messages],
            )
            for event in stream:
                kind = getattr(event, "type", "")
                if kind == "response.output_text.delta":
                    yield event.delta
                elif kind in ("response.failed", "error"):
                    raise ProviderError("error", f"OpenAI stream event {kind}")
        except Exception as exc:
            raise _classify(exc) from exc


class AnthropicProvider:
    """Anthropic Claude via the official SDK (`pip install anthropic`)."""

    name = "anthropic"

    def __init__(self, config: ChatConfig):
        try:
            import anthropic
        except ImportError as exc:
            raise _missing_sdk("anthropic") from exc
        self.model = config.model
        self._max_tokens = config.max_output_tokens
        self._client = anthropic.Anthropic(api_key=config.api_key, timeout=config.timeout_s, max_retries=1)

    def stream_reply(self, system_prompt: str, messages: list[dict]) -> Iterator[str]:
        try:
            with self._client.messages.stream(
                model=self.model, max_tokens=self._max_tokens, system=system_prompt,
                messages=[{"role": m["role"], "content": m["content"]} for m in messages],
            ) as stream:
                for text in stream.text_stream:
                    yield text
        except Exception as exc:
            raise _classify(exc) from exc
