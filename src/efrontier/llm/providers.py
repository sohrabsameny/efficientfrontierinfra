"""LLM clients: Claude (Anthropic Messages API) and OpenRouter (OpenAI-compatible chat completions).

Both expose one small interface: start a chat with a system prompt and tool definitions, then
send user text or tool results and receive text plus tool calls. Each session keeps the native
message history of its API and sends earlier assistant turns back unchanged, which preserves any
thinking or reasoning blocks (both APIs require that when tools are used).

Tool choice is always ``auto``: Anthropic rejects forced tool choice on its newest models, so the
agent asks for a final ``submit_asset`` call in its instructions instead.

API keys are never stored or logged; error messages and ``repr`` show ``redact(key)`` only.
"""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import requests

from .. import __version__
from ..errors import LLMError
from ..i18n import msg

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2026-10-21"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "anthropic/claude-sonnet-5.5"
DEFAULT_MAX_TOKENS = 8192
DEFAULT_TIMEOUT = 180
RETRY_STATUS = (429, 500, 502, 503, 504, 529)
PROVIDERS = ("anthropic", "openrouter")


def redact(key: str | None) -> str:
    if not key:
        return "<none>"
    return f"{key[:6]}...{key[-4:]}" if len(key) > 12 else "***"


def detect_provider(key: str) -> str | None:
    """Anthropic keys start with ``sk-ant-``; OpenRouter keys with ``sk-or-``."""
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("sk-or-"):
        return "openrouter"
    return None


# --------------------------------------------------------------------------- neutral types


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict
    error: str | None = None  # set when the arguments could not be parsed


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    content: str
    is_error: bool = False


@dataclass
class AssistantTurn:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str | None
    usage: dict = field(default_factory=dict)


class ChatSession(ABC):
    def __init__(self) -> None:
        self.usage = {"input_tokens": 0, "output_tokens": 0, "requests": 0}

    @abstractmethod
    def send_user(self, text: str) -> AssistantTurn: ...

    @abstractmethod
    def send_tool_results(self, results: list[ToolResult]) -> AssistantTurn: ...

    def _count(self, inp: int | None, out: int | None) -> None:
        self.usage["requests"] += 1
        self.usage["input_tokens"] += int(inp or 0)
        self.usage["output_tokens"] += int(out or 0)


class LLMProvider(ABC):
    name: str = "base"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        extra: dict | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        session: Any = None,
        retries: int = 3,
    ):
        if not api_key:
            raise LLMError(msg("{provider}: an API key is required", provider=self.name))
        self._api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.extra = dict(extra or {})
        self.timeout = timeout
        self.session = session or requests.Session()
        self.retries = retries

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(model={self.model!r}, key={redact(self._api_key)})"

    @abstractmethod
    def start(self, system: str, tools: list[ToolSpec]) -> ChatSession: ...

    @abstractmethod
    def _headers(self) -> dict: ...

    def _post(self, url: str, body: dict) -> dict:
        last = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self.session.post(url, headers=self._headers(), json=body, timeout=self.timeout)
            except requests.RequestException as exc:
                last = msg("network error: {error}", error=exc.__class__.__name__)
                if attempt < self.retries:
                    time.sleep(min(2**attempt, 20))
                    continue
                raise LLMError(msg("{provider}: {reason}", provider=self.name, reason=last)) from None
            if resp.status_code in RETRY_STATUS and attempt < self.retries:
                delay = _retry_after(resp) or float(2**attempt)
                time.sleep(min(delay, 30.0))
                continue
            if resp.status_code >= 400:
                raise LLMError(msg("{provider}: HTTP {status}: {reason}", provider=self.name, status=resp.status_code,
                                   reason=_error_message(resp)))
            try:
                data = resp.json()
            except ValueError:
                raise LLMError(msg("{provider}: response is not JSON", provider=self.name)) from None
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                said = err.get("message") if isinstance(err, dict) else str(err)
                raise LLMError(msg("{provider}: {reason}", provider=self.name, reason=said))
            return data
        raise LLMError(msg("{provider}: request failed ({reason})", provider=self.name,
                           reason=last or msg("retries exhausted")))


def _retry_after(resp) -> float | None:
    try:
        return float(resp.headers.get("retry-after"))
    except (TypeError, ValueError):
        return None


def _error_message(resp) -> str:
    try:
        data = resp.json()
        err = data.get("error", data)
        if isinstance(err, dict):
            return str(err.get("message") or err)[:500]
        return str(err)[:500]
    except ValueError:
        return " ".join(resp.text[:500].split())


# --------------------------------------------------------------------------- Anthropic


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str | None = None, *, api_version: str = ANTHROPIC_VERSION, **kw):
        super().__init__(api_key, model or DEFAULT_ANTHROPIC_MODEL, **kw)
        self.api_version = api_version

    def _headers(self) -> dict:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": self.api_version,
            "content-type": "application/json",
            "user-agent": f"efrontier/{__version__}",
        }

    def start(self, system: str, tools: list[ToolSpec]) -> ChatSession:
        return _AnthropicSession(self, system, tools)


class _AnthropicSession(ChatSession):
    def __init__(self, provider: AnthropicProvider, system: str, tools: list[ToolSpec]):
        super().__init__()
        self.p = provider
        self.system = system
        self.tools = [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]
        self.messages: list[dict] = []

    def _call(self) -> AssistantTurn:
        body = {
            "model": self.p.model,
            "max_tokens": self.p.max_tokens,
            "system": self.system,
            "messages": self.messages,
            "tools": self.tools,
        }
        body.update(self.p.extra)
        data = self.p._post(ANTHROPIC_URL, body)
        content = data.get("content") or []
        self.messages.append({"role": "assistant", "content": content})  # unchanged, thinking blocks included
        stop = data.get("stop_reason")
        usage = data.get("usage") or {}
        self._count(usage.get("input_tokens"), usage.get("output_tokens"))
        if stop == "refusal":
            raise LLMError(msg("anthropic: the model declined to answer (stop_reason 'refusal')"))
        text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
        calls = [
            ToolCall(str(b.get("id")), str(b.get("name")), dict(b.get("input") or {}))
            for b in content
            if b.get("type") == "tool_use"
        ]
        return AssistantTurn(text, calls, stop, usage)

    def send_user(self, text: str) -> AssistantTurn:
        self.messages.append({"role": "user", "content": [{"type": "text", "text": text}]})
        return self._call()

    def send_tool_results(self, results: list[ToolResult]) -> AssistantTurn:
        blocks = []
        for r in results:
            block = {"type": "tool_result", "tool_use_id": r.call_id, "content": r.content}
            if r.is_error:
                block["is_error"] = True
            blocks.append(block)
        self.messages.append({"role": "user", "content": blocks})
        return self._call()


# --------------------------------------------------------------------------- OpenRouter


class OpenRouterProvider(LLMProvider):
    name = "openrouter"

    def __init__(self, api_key: str, model: str | None = None, **kw):
        super().__init__(api_key, model or DEFAULT_OPENROUTER_MODEL, **kw)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "X-Title": "efrontier",
            "User-Agent": f"efrontier/{__version__}",
        }

    def start(self, system: str, tools: list[ToolSpec]) -> ChatSession:
        return _OpenRouterSession(self, system, tools)


class _OpenRouterSession(ChatSession):
    def __init__(self, provider: OpenRouterProvider, system: str, tools: list[ToolSpec]):
        super().__init__()
        self.p = provider
        self.tools = [
            {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
            for t in tools
        ]
        self.messages: list[dict] = [{"role": "system", "content": system}]

    def _call(self) -> AssistantTurn:
        body = {
            "model": self.p.model,
            "messages": self.messages,
            "tools": self.tools,
            "tool_choice": "auto",
            "max_tokens": self.p.max_tokens,
        }
        body.update(self.p.extra)
        data = self.p._post(OPENROUTER_URL, body)
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(msg("openrouter: response has no choices"))
        choice = choices[0]
        message = choice.get("message") or {}
        kept: dict = {"role": "assistant", "content": message.get("content")}
        if message.get("tool_calls"):
            kept["tool_calls"] = message["tool_calls"]
        if message.get("reasoning_details"):
            kept["reasoning_details"] = message["reasoning_details"]  # sent back unmodified, in order
        elif message.get("reasoning"):
            kept["reasoning"] = message["reasoning"]
        self.messages.append(kept)
        usage = data.get("usage") or {}
        self._count(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        calls = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw = fn.get("arguments")
            err = None
            try:
                args = json.loads(raw) if isinstance(raw, str) and raw.strip() else dict(raw or {})
                if not isinstance(args, dict):
                    args, err = {}, "arguments must be a JSON object"
            except (ValueError, TypeError) as exc:
                args, err = {}, f"arguments are not valid JSON ({exc})"
            calls.append(ToolCall(str(tc.get("id")), str(fn.get("name")), args, err))
        return AssistantTurn(message.get("content") or "", calls, choice.get("finish_reason"), usage)

    def send_user(self, text: str) -> AssistantTurn:
        self.messages.append({"role": "user", "content": text})
        return self._call()

    def send_tool_results(self, results: list[ToolResult]) -> AssistantTurn:
        for r in results:
            self.messages.append({"role": "tool", "tool_call_id": r.call_id, "name": r.name, "content": r.content})
        return self._call()


# --------------------------------------------------------------------------- factory


ENV_GENERIC = "EFRONTIER_LLM_API_KEY"
ENV_BY_PROVIDER = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY"}


def find_api_key(provider: str = "auto", api_key: str | None = None, api_key_env: str | None = None) -> tuple[str | None, str | None]:
    """Return (key, provider hint from where the key was found)."""
    if api_key:
        return api_key.strip(), None
    if api_key_env and os.environ.get(api_key_env):
        return os.environ[api_key_env].strip(), None
    if os.environ.get(ENV_GENERIC):
        return os.environ[ENV_GENERIC].strip(), None
    order = PROVIDERS if provider == "auto" else (provider,)
    for p in order:
        env = ENV_BY_PROVIDER.get(p)
        if env and os.environ.get(env):
            return os.environ[env].strip(), p
    return None, None


def make_provider(
    provider: str = "auto",
    api_key: str | None = None,
    model: str | None = None,
    *,
    api_key_env: str | None = None,
    required: bool = True,
    **kwargs,
) -> LLMProvider | None:
    """Build a provider from an explicit key or the environment.

    Key lookup order: ``api_key``, the variable named by ``api_key_env``, ``EFRONTIER_LLM_API_KEY``,
    then ``ANTHROPIC_API_KEY`` and ``OPENROUTER_API_KEY``. With ``provider="auto"`` the provider is
    taken from the key prefix (``sk-ant-`` or ``sk-or-``), or from the variable the key came from.
    """
    provider = (provider or "auto").lower()
    if provider not in ("auto", *PROVIDERS):
        raise LLMError(msg("unknown LLM provider '{provider}'; choose auto, anthropic or openrouter",
                           provider=provider))
    key, hint = find_api_key(provider, api_key, api_key_env)
    if not key:
        if required:
            raise LLMError(
                msg("no LLM API key: pass one, or set ANTHROPIC_API_KEY, OPENROUTER_API_KEY or EFRONTIER_LLM_API_KEY")
            )
        return None
    if provider == "auto":
        provider = detect_provider(key) or hint or ""
        if not provider:
            raise LLMError(
                msg("cannot tell whether key {key} is for Anthropic or OpenRouter; set the provider explicitly",
                    key=redact(key))
            )
    cls = AnthropicProvider if provider == "anthropic" else OpenRouterProvider
    return cls(key, model, **kwargs)
