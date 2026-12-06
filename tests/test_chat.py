import json

import httpx
import pytest
from app.chat import ChatStreamParser, ConfiguredChatResponder, DeterministicChatResponder
from app.chat_service import body_hash, validate_citations
from app.config import Settings
from app.providers.http import ProviderError


def test_request_hash_is_stable_and_body_sensitive() -> None:
    assert body_hash("same") == body_hash("same")
    assert body_hash("same") != body_hash("same ")


def test_citations_are_limited_to_loaded_investigation_evidence() -> None:
    assert validate_citations("See [evidence:ev-1]", {"ev-1"}) == ["ev-1"]
    with pytest.raises(ValueError, match="outside"):
        validate_citations("See [evidence:ev-2]", {"ev-1"})
    with pytest.raises(ValueError, match="must cite"):
        validate_citations("The root cause was a queue regression.", {"ev-1"})
    assert validate_citations("Evidence is insufficient to establish a finding.", set()) == []


@pytest.mark.asyncio
async def test_deterministic_responder_streams_multiple_evidence_backed_chunks() -> None:
    responder = DeterministicChatResponder()
    context = json.dumps(
        {
            "finding": {"summary": "queue latency increased"},
            "evidence": [{"id": "ev-1", "content": {"available": True}}],
        }
    )
    chunks = [chunk async for chunk in responder.stream(context, "why?")]
    assert len(chunks) >= 3
    assert "queue latency increased" in "".join(chunks)
    assert "[evidence:ev-1]" in "".join(chunks)


async def _deterministic_answer(evidence: object) -> str:
    responder = DeterministicChatResponder(chunk_delay_seconds=0)
    context = json.dumps({"finding": {"summary": "A bounded finding."}, "evidence": evidence})
    return "".join([chunk async for chunk in responder.stream(context, "What supports this?")])


@pytest.mark.asyncio
async def test_deterministic_responder_skips_unavailable_evidence_before_available_evidence() -> (
    None
):
    answer = await _deterministic_answer(
        [
            {"id": "metrics-unavailable", "content": {"available": False}},
            {"id": "logs-unavailable", "content": {"available": False}},
            {"id": "knowledge-available", "content": {"available": True}},
        ]
    )

    assert "[evidence:knowledge-available]" in answer
    assert "metrics-unavailable" not in answer
    assert "logs-unavailable" not in answer
    assert validate_citations(
        answer, {"metrics-unavailable", "logs-unavailable", "knowledge-available"}
    ) == ["knowledge-available"]


@pytest.mark.asyncio
async def test_deterministic_responder_chooses_first_of_multiple_available_evidence_items() -> None:
    answer = await _deterministic_answer(
        [
            {"id": "knowledge-first", "content": {"available": True}},
            {"id": "knowledge-second", "content": {"available": True}},
        ]
    )

    assert "[evidence:knowledge-first]" in answer
    assert "knowledge-second" not in answer
    assert validate_citations(answer, {"knowledge-first", "knowledge-second"}) == [
        "knowledge-first"
    ]


@pytest.mark.asyncio
async def test_responder_keeps_insufficient_when_summary_missing() -> None:
    responder = DeterministicChatResponder(chunk_delay_seconds=0)
    context = json.dumps(
        {
            "finding": {},
            "evidence": [{"id": "knowledge-available", "content": {"available": True}}],
        }
    )
    answer = "".join([chunk async for chunk in responder.stream(context, "What supports this?")])

    assert answer == "Evidence is insufficient to establish a finding."
    assert validate_citations(answer, set()) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "evidence",
    [
        [],
        [{"id": "metrics", "content": {"available": False}}],
        [
            {"id": "missing-availability", "content": {}},
            {"id": "integer-availability", "content": {"available": 1}},
            {"id": "string-availability", "content": {"available": "true"}},
            {"id": "null-availability", "content": {"available": None}},
            {"id": "null-content", "content": None},
            {"id": "not-a-row"},
            {"content": {"available": True}},
            {"id": "", "content": {"available": True}},
            {"id": "top-level-availability", "available": True},
        ],
    ],
    ids=["empty", "all-unavailable", "unknown-and-malformed-availability"],
)
async def test_deterministic_responder_states_insufficiency_without_available_citable_evidence(
    evidence: object,
) -> None:
    answer = await _deterministic_answer(evidence)

    assert answer == "Evidence is insufficient to support a conclusion."
    assert "[evidence:" not in answer
    assert validate_citations(answer, set()) == []


def test_openai_stream_parser_handles_arbitrary_utf8_chunk_boundaries() -> None:
    parser = ChatStreamParser(ollama=False, max_bytes=1024)
    wire = b'data: {"choices":[{"delta":{"content":"hello"}}]}\r\n\r\ndata: [DONE]\n'
    lines: list[str] = []
    for index in range(0, len(wire), 3):
        lines.extend(parser.feed(wire[index : index + 3]))
    lines.extend(parser.feed(b"", final=True))
    decoded = [parser.parse_line(line) for line in lines]
    assert ("hello", False) in decoded
    assert (None, True) in decoded
    parser.require_completion()


def test_chat_stream_parser_rejects_malformed_and_oversized_streams() -> None:
    parser = ChatStreamParser(ollama=False, max_bytes=16)
    with pytest.raises(ProviderError, match="exceeded"):
        parser.feed(b"x" * 17)
    malformed = ChatStreamParser(ollama=False, max_bytes=128)
    with pytest.raises(ProviderError, match="malformed"):
        malformed.parse_line("data: {bad json}")


def test_ollama_parser_extracts_delta_and_terminal_marker() -> None:
    parser = ChatStreamParser(ollama=True, max_bytes=128)
    assert parser.parse_line('{"message":{"content":"one"},"done":false}') == ("one", False)
    assert parser.parse_line('{"message":{"content":""},"done":true}') == ("", True)
    parser.require_completion()


def test_provider_stream_eof_without_terminal_marker_is_truncated() -> None:
    openai = ChatStreamParser(ollama=False, max_bytes=256)
    assert openai.parse_line('data: {"choices":[{"delta":{"content":"partial"}}]}') == (
        "partial",
        False,
    )
    with pytest.raises(ProviderError, match="before completion"):
        openai.require_completion()

    ollama = ChatStreamParser(ollama=True, max_bytes=256)
    assert ollama.parse_line('{"message":{"content":"partial"},"done":false}') == (
        "partial",
        False,
    )
    with pytest.raises(ProviderError, match="before completion"):
        ollama.require_completion()


@pytest.mark.parametrize(
    ("mode", "complete", "truncated"),
    [
        (
            "openai_compatible",
            b'data: {"choices":[{"delta":{"content":"answer"}}]}\n\ndata: [DONE]\n',
            b'data: {"choices":[{"delta":{"content":"partial"}}]}\n',
        ),
        (
            "ollama",
            b'{"message":{"content":"answer"},"done":true}\n',
            b'{"message":{"content":"partial"},"done":false}\n',
        ),
    ],
)
@pytest.mark.asyncio
async def test_configured_chat_adapter_requires_provider_terminal_marker(
    mode: str,
    complete: bytes,
    truncated: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = complete
    responder = ConfiguredChatResponder(
        Settings(
            chat_provider_mode=mode,
            decision_endpoint_url="http://provider.test",
            decision_model="test-model",
            decision_timeout_seconds=2,
        )
    )

    async def pins() -> dict[tuple[str, int], str]:
        return {("provider.test", 80): "203.0.113.7"}

    def transport_factory(*_: object) -> httpx.MockTransport:
        async def handle(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=body)

        return httpx.MockTransport(handle)

    monkeypatch.setattr(responder.client, "_validated_pins", pins)
    monkeypatch.setattr(responder.client, "_transport_factory", transport_factory)
    assert [chunk async for chunk in responder.stream("{}", "question")] == ["answer"]

    body = truncated
    with pytest.raises(ProviderError, match="before completion"):
        _ = [chunk async for chunk in responder.stream("{}", "question")]
