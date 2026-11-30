from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from app.config import Settings
from app.investigation import run_investigation
from app.providers.decision import DecisionHttpClient, DecisionOutput, validate_finding_draft
from app.providers.http import ProviderError


@pytest.mark.asyncio
async def test_openai_compatible_wire_format_and_secret_header() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        content = json.dumps(
            {
                "tool_requests": [
                    {"name": "query_logs", "arguments": {"labels": {}, "since_seconds": 60}}
                ],
                "finding": None,
            }
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_api_key="secret-token",
        decision_max_retries=0,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(handler)
    result = await client.decide(settings, '{"incident":{}}')
    assert result.tool_requests == [
        {"name": "query_logs", "arguments": {"labels": {}, "since_seconds": 60}}
    ]
    assert captured[0].url.path == "/v1/chat/completions"
    assert captured[0].headers["authorization"] == "Bearer secret-token"
    assert b"secret-token" not in captured[0].content
    assert json.loads(captured[0].content)["max_tokens"] == settings.decision_max_tokens


@pytest.mark.asyncio
async def test_ollama_wire_format() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200, json={"message": {"content": json.dumps({"tool_requests": [], "finding": None})}}
        )

    settings = Settings(
        decision_provider_mode="ollama",
        decision_endpoint_url="http://ollama.example.test:11434",
        decision_model="local-model",
        decision_max_retries=0,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(handler)
    result = await client.decide(settings, "prompt")
    assert result.tool_requests == []
    assert captured[0].url.path == "/api/chat"
    body = json.loads(captured[0].content)
    assert body["model"] == "local-model" and body["stream"] is False
    assert body["options"]["num_predict"] == settings.decision_max_tokens


async def _public_resolver(host: str, port: int) -> tuple[str, ...]:
    return ("8.8.8.8",)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        '{"tool_requests":[{"name":"shell","arguments":{}}],"finding":null}',
        '{"tool_requests":[{"name":"query_logs","arguments":{"labels":{},"since_seconds":1,"unsafe":1}}],"finding":null}',
        '{"tool_requests":[],"finding":null,"extra":"forbidden"}',
    ],
)
async def test_malformed_or_unknown_tools_are_rejected(content: str) -> None:
    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_max_retries=0,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(
        lambda _: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    )
    with pytest.raises(ProviderError):
        await client.decide(settings, "prompt")


@pytest.mark.asyncio
async def test_context_limit_is_enforced() -> None:
    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_max_context_bytes=3,
    )
    client = DecisionHttpClient(settings)
    with pytest.raises(ProviderError, match="context exceeded"):
        await client.decide(settings, "long")


def test_finding_requires_valid_citations_and_includes_authoritative_evidence() -> None:
    row = SimpleNamespace(
        id="evidence-1",
        tool="query_logs",
        captured_at=datetime.now(UTC),
        provenance="query_logs",
        content={"available": True},
    )
    draft = {
        "summary": "The cause is not established.",
        "status": "inconclusive",
        "observed_facts": [{"statement": "Logs were queried.", "evidence_ids": ["missing"]}],
        "hypotheses": [],
        "unknowns": [],
        "recommended_actions": [],
    }
    with pytest.raises(ProviderError, match="did not cite valid evidence"):
        validate_finding_draft(draft, [row])
    draft["observed_facts"] = [{"statement": "Logs were queried.", "evidence_ids": ["evidence-1"]}]
    finding = validate_finding_draft(draft, [row])
    assert finding.evidence[0].id == "evidence-1"


@pytest.mark.asyncio
async def test_retries_transient_response_and_does_not_expose_error_body() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, text="private upstream diagnostics")
        return httpx.Response(
            200, json={"message": {"content": '{"tool_requests":[],"finding":null}'}}
        )

    settings = Settings(
        decision_provider_mode="ollama",
        decision_endpoint_url="http://ollama.example.test:11434",
        decision_model="local-model",
        decision_max_retries=1,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(handler)
    await client.decide(settings, "prompt")
    assert calls == 2


@pytest.mark.asyncio
async def test_timeout_error_is_normalized_without_response_or_secret() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private-timeout-detail-secret")

    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_api_key="secret-token",
        decision_max_retries=0,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(handler)
    with pytest.raises(ProviderError) as error:
        await client.decide(settings, "prompt")
    assert "private-timeout" not in str(error.value)
    assert "secret-token" not in repr(settings)


@pytest.mark.asyncio
async def test_oversized_upstream_response_is_rejected() -> None:
    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_max_response_bytes=2_048,
        decision_max_retries=0,
    )
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(
        lambda _: httpx.Response(
            200,
            json={"choices": [{"message": {"content": "x" * 2_500}}]},
        )
    )
    with pytest.raises(ProviderError, match="response exceeded limit"):
        await client.decide(settings, "prompt")


@pytest.mark.asyncio
async def test_output_token_limit_is_bounded() -> None:
    with pytest.raises(ValueError, match="token limit"):
        DecisionHttpClient(
            Settings(
                decision_provider_mode="openai_compatible",
                decision_endpoint_url="https://llm.example.test",
                decision_model="unit-model",
                decision_max_tokens=16_001,
            )
        )


@pytest.mark.asyncio
async def test_malformed_finding_is_rejected_at_http_boundary() -> None:
    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_max_retries=0,
    )
    malformed = {
        "tool_requests": [],
        "finding": {
            "summary": "bad status",
            "status": "everything_is_fine",
            "observed_facts": [],
            "hypotheses": [],
            "unknowns": [],
            "recommended_actions": [],
        },
    }
    client = DecisionHttpClient(settings)
    client._resolver = _public_resolver
    client._transport_factory = lambda *_: httpx.MockTransport(
        lambda _: httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(malformed)}}]},
        )
    )
    with pytest.raises(ProviderError, match="response was invalid"):
        await client.decide(settings, "prompt")


def _valid_finding_payload() -> dict[str, object]:
    return {
        "summary": "No cause is established.",
        "status": "inconclusive",
        "observed_facts": [],
        "hypotheses": [],
        "unknowns": ["Evidence is insufficient."],
        "recommended_actions": [],
    }


@pytest.mark.asyncio
async def test_tool_request_and_finding_in_same_response_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.providers.decision import DecisionHttpClient

    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
    )

    async def combined(_: DecisionHttpClient, __: Settings, ___: str) -> DecisionOutput:
        return DecisionOutput(
            tool_requests=[{"name": "query_metrics", "arguments": {"labels": {}}}],
            finding=_valid_finding_payload(),
        )

    monkeypatch.setattr(DecisionHttpClient, "decide", combined)
    with pytest.raises(ValueError, match="must not request tools and finalize"):
        await run_investigation(AsyncMock(), settings, uuid4(), uuid4(), "test", {})


@pytest.mark.asyncio
async def test_tool_round_limit_stops_before_executing_extra_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.investigation as investigation
    from app.providers.decision import DecisionHttpClient

    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="unit-model",
        decision_max_tool_rounds=1,
    )
    model_calls = 0
    tool_calls = 0

    async def keep_requesting(_: DecisionHttpClient, __: Settings, ___: str) -> DecisionOutput:
        nonlocal model_calls
        model_calls += 1
        return DecisionOutput(
            tool_requests=[{"name": "query_metrics", "arguments": {"labels": {}}}],
            finding=None,
        )

    async def execute_once(*args: object, **kwargs: object) -> tuple[object, dict[str, object]]:
        nonlocal tool_calls
        tool_calls += 1
        return (
            SimpleNamespace(
                id=uuid4(), tool="query_metrics", provenance="test", content={"available": False}
            ),
            {"available": False},
        )

    async def no_event(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr(DecisionHttpClient, "decide", keep_requesting)
    monkeypatch.setattr(investigation.ToolOrchestrator, "execute", execute_once)
    monkeypatch.setattr(investigation, "record_evidence_event", no_event)
    with pytest.raises(ValueError, match="tool round limit"):
        await run_investigation(AsyncMock(), settings, uuid4(), uuid4(), "test", {})
    assert model_calls == 2
    assert tool_calls == 1
