from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from app.config import Settings
from app.providers.decision import DecisionHttpClient, validate_finding_draft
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
