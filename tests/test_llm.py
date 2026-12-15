"""LLM providers (request and response formats, retries, key handling) and the resolver agent."""

import json

import pytest

from efrontier.errors import LLMError, ResolutionError
from efrontier.llm import providers as prov
from efrontier.llm.providers import (
    AnthropicProvider,
    AssistantTurn,
    ChatSession,
    LLMProvider,
    OpenRouterProvider,
    ToolCall,
    ToolResult,
    ToolSpec,
    make_provider,
    redact,
)

TOOL = ToolSpec("search_instruments", "Search.", {"type": "object", "properties": {"query": {"type": "string"}}})


class FakeResponse:
    def __init__(self, status, payload, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class FakeHTTP:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)


def test_anthropic_tool_round_trip():
    content = [
        {"type": "thinking", "thinking": "plan", "signature": "sig-1"},
        {"type": "text", "text": "Searching."},
        {"type": "tool_use", "id": "toolu_1", "name": "search_instruments", "input": {"query": "tesla"}},
    ]
    http = FakeHTTP([
        FakeResponse(200, {"content": content, "stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5}}),
        FakeResponse(200, {"content": [{"type": "text", "text": "done"}], "stop_reason": "end_turn", "usage": {}}),
    ])
    p = AnthropicProvider("sk-ant-test-key-123456", session=http)
    s = p.start("system prompt", [TOOL])
    turn = s.send_user("find tesla")
    assert turn.tool_calls == [ToolCall("toolu_1", "search_instruments", {"query": "tesla"})]
    assert turn.text == "Searching."
    req = http.requests[0]
    assert req["url"] == "https://api.anthropic.com/v1/messages"
    assert req["headers"]["x-api-key"] == "sk-ant-test-key-123456"
    assert req["headers"]["anthropic-version"] == "2026-10-21"
    body = req["json"]
    assert body["model"] == "claude-sonnet-5-5" and body["system"] == "system prompt"
    assert body["tools"][0]["input_schema"]["type"] == "object"
    assert "temperature" not in body and "tool_choice" not in body
    s.send_tool_results([ToolResult("toolu_1", "search_instruments", '{"error": "x"}', True)])
    msgs = http.requests[1]["json"]["messages"]
    assert msgs[1] == {"role": "assistant", "content": content}  # unchanged, thinking block included
    assert msgs[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"error": "x"}', "is_error": True}
    ]
    assert s.usage["requests"] == 2 and s.usage["input_tokens"] == 10


def test_openrouter_tool_round_trip_and_bad_arguments():
    message = {
        "role": "assistant",
        "content": None,
        "reasoning_details": [{"type": "reasoning.encrypted", "id": "r1", "data": "xyz"}],
        "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "search_instruments", "arguments": '{"query": "eth"}'}},
            {"id": "call_2", "type": "function", "function": {"name": "search_instruments", "arguments": "{bad json"}},
        ],
    }
    http = FakeHTTP([
        FakeResponse(200, {"choices": [{"message": message, "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 3, "completion_tokens": 4}}),
        FakeResponse(200, {"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]}),
    ])
    p = OpenRouterProvider("sk-or-v1-abcdefghijkl", session=http)
    s = p.start("sys", [TOOL])
    turn = s.send_user("hi")
    assert turn.tool_calls[0].arguments == {"query": "eth"}
    assert turn.tool_calls[1].error and turn.tool_calls[1].arguments == {}
    body = http.requests[0]["json"]
    assert http.requests[0]["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert http.requests[0]["headers"]["Authorization"] == "Bearer sk-or-v1-abcdefghijkl"
    assert body["model"] == "anthropic/claude-sonnet-5.5" and body["tool_choice"] == "auto"
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert body["tools"][0] == {"type": "function", "function": {"name": "search_instruments", "description": "Search.", "parameters": TOOL.parameters}}
    s.send_tool_results([ToolResult("call_1", "search_instruments", "[]"), ToolResult("call_2", "search_instruments", "{}", True)])
    msgs = http.requests[1]["json"]["messages"]
    assert msgs[2]["reasoning_details"] == message["reasoning_details"]
    assert msgs[2]["tool_calls"] == message["tool_calls"]
    assert msgs[3] == {"role": "tool", "tool_call_id": "call_1", "name": "search_instruments", "content": "[]"}


def test_retry_then_error_without_leaking_key():
    http = FakeHTTP([
        FakeResponse(529, {"error": {"message": "overloaded"}}, {"retry-after": "1"}),
        FakeResponse(200, {"content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn"}),
    ])
    p = AnthropicProvider("sk-ant-secret-key-000000", session=http)
    assert p.start("s", []).send_user("x").text == "hi"
    http = FakeHTTP([FakeResponse(401, {"error": {"type": "authentication_error", "message": "invalid x-api-key"}})])
    p = AnthropicProvider("sk-ant-secret-key-000000", session=http)
    with pytest.raises(LLMError) as err:
        p.start("s", []).send_user("x")
    assert "401" in str(err.value) and "secret" not in str(err.value)
    assert "secret" not in repr(p)


def test_openrouter_error_in_body():
    http = FakeHTTP([FakeResponse(200, {"error": {"message": "model not found", "code": 404}})])
    with pytest.raises(LLMError, match="model not found"):
        OpenRouterProvider("sk-or-v1-abcdefghijkl", session=http).start("s", []).send_user("x")


def test_make_provider_detection(monkeypatch):
    for var in ("EFRONTIER_LLM_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "MY_KEY"):
        monkeypatch.delenv(var, raising=False)
    assert make_provider(required=False) is None
    with pytest.raises(LLMError):
        make_provider()
    assert isinstance(make_provider(api_key="sk-ant-abc123456789"), AnthropicProvider)
    assert isinstance(make_provider(api_key="sk-or-v1-abc123456789"), OpenRouterProvider)
    with pytest.raises(LLMError, match="cannot tell"):
        make_provider(api_key="plainkey123456789")
    assert isinstance(make_provider("openrouter", api_key="plainkey123456789"), OpenRouterProvider)
    monkeypatch.setenv("OPENROUTER_API_KEY", "custom-or-key-123456")
    assert isinstance(make_provider(), OpenRouterProvider)  # provider taken from the variable name
    monkeypatch.setenv("MY_KEY", "sk-ant-from-named-var-1")
    p = make_provider(api_key_env="MY_KEY", model="claude-haiku-5-5")
    assert isinstance(p, AnthropicProvider) and p.model == "claude-haiku-5-5"
    assert redact("sk-ant-abcdefghijklmnop") == "sk-ant...mnop"


# --------------------------------------------------------------------------- resolver


class ScriptedSession(ChatSession):
    def __init__(self, script):
        super().__init__()
        self.script = list(script)
        self.received = []

    def _next(self):
        self.usage["requests"] += 1
        return self.script.pop(0)

    def send_user(self, text):
        self.received.append(("user", text))
        return self._next()

    def send_tool_results(self, results):
        self.received.append(("tools", results))
        return self._next()


class ScriptedLLM(LLMProvider):
    name = "scripted"

    def __init__(self, script):  # no HTTP, no key
        self.model = "test-model"
        self.script = script
        self.session = None

    def _headers(self):
        return {}

    def start(self, system, tools):
        assert "submit_asset" in [t.name for t in tools]
        self.session = ScriptedSession(self.script)
        return self.session


def call(i, tool, **args):
    return ToolCall(f"c{i}", tool, args)


def turn(*calls, text=""):
    return AssistantTurn(text, list(calls), "tool_use" if calls else "end_turn")


SUBMIT = dict(key="TSLA", name="Tesla, Inc.", asset_class="equity", provider="yahoo", symbol="TSLA",
              currency="USD", confidence=0.93, rationale="Yahoo search returned TSLA on NASDAQ; probe matches.",
              caveats=[], alternatives=[{"provider": "yahoo", "symbol": "TL0.DE", "name": "Tesla (Xetra)"}])


def test_resolver_happy_path(workspace):
    llm = ScriptedLLM([
        turn(call(1, "search_instruments", query="Tesla")),
        turn(call(2, "probe_price_history", provider="yahoo", symbol="TSLA")),
        turn(call(3, "submit_asset", **SUBMIT)),
    ])
    r = workspace.resolver(llm).resolve("Tesla")
    assert r.spec.key == "TSLA" and r.spec.origin == "llm" and r.spec.provider == "yahoo"
    assert "Tesla" in r.spec.aliases
    assert r.probe["observations"] > 1000
    assert [t["tool"] for t in r.tool_trace] == ["search_instruments", "probe_price_history", "submit_asset"]
    audit = r.spec.resolution
    assert audit["llm_model"] == "test-model" and audit["confidence"] == 0.93 and len(audit["tool_trace"]) == 3
    search_result = json.loads(llm.session.received[1][1][0].content)
    assert search_result["yahoo"][0]["symbol"] == "TSLA"


def test_resolver_rejects_bad_symbol_then_accepts(workspace):
    bad = dict(SUBMIT, symbol="NOPE")
    llm = ScriptedLLM([turn(call(1, "submit_asset", **bad)), turn(call(2, "submit_asset", **SUBMIT))])
    r = workspace.resolver(llm).resolve("Tesla")
    first = llm.session.received[1][1][0]
    assert first.is_error and "NOPE" in first.content
    assert r.spec.symbol == "TSLA"
    assert r.tool_trace[0]["ok"] is False


def test_resolver_rejects_key_collision(workspace):
    clash = dict(SUBMIT, key="SPY")  # SPY is a built-in pointing at a different symbol
    llm = ScriptedLLM([turn(call(1, "submit_asset", **clash)), turn(call(2, "submit_asset", **SUBMIT))])
    r = workspace.resolver(llm).resolve("Tesla")
    assert "already used" in llm.session.received[1][1][0].content
    assert r.spec.key == "TSLA"


def test_resolver_nudges_then_gives_up(workspace):
    llm = ScriptedLLM([turn(text="I am not sure."), turn(call(1, "submit_asset", **SUBMIT))])
    assert workspace.resolver(llm).resolve("Tesla").spec.key == "TSLA"
    assert "submit_asset" in llm.session.received[1][1]
    llm = ScriptedLLM([turn(text="thinking"), turn(text="No source covers this private company.")])
    with pytest.raises(ResolutionError, match="private company"):
        workspace.resolver(llm).resolve("Acme Private Ltd")


def test_resolver_turn_limit(workspace):
    llm = ScriptedLLM([turn(call(i, "search_instruments", query="x")) for i in range(5)])
    with pytest.raises(ResolutionError, match="within 3"):
        workspace.resolver(llm, max_turns=3).resolve("x")


def test_resolver_takes_the_category_it_is_given(workspace):
    def resolve(**extra):
        llm = ScriptedLLM([
            turn(call(1, "probe_price_history", provider="yahoo", symbol="TSLA")),
            turn(call(2, "submit_asset", **{**SUBMIT, **extra})),
        ])
        return workspace.resolver(llm).resolve("Tesla").spec

    assert resolve(category="equities").category == "equities"
    assert resolve(asset_class="etf", category="nonsense").category == "other"  # ignored, not an error
    from efrontier.llm.resolver import TOOLS

    submit = next(t for t in TOOLS if t.name == "submit_asset")
    assert submit.parameters["properties"]["category"]["enum"][:2] == ["equities", "bonds"]
