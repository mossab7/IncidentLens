from typing import Any

import pytest
from app.middleware import RequestBodyLimit


async def _run_middleware(
    messages: list[dict[str, Any]], headers: list[tuple[bytes, bytes]] | None = None
) -> tuple[list[dict[str, Any]], bool]:
    received = iter(messages)
    responses: list[dict[str, Any]] = []
    app_called = False

    async def receive() -> dict[str, Any]:
        return next(received)

    async def send(message: dict[str, Any]) -> None:
        responses.append(message)

    async def app(scope: dict[str, Any], _receive: Any, _send: Any) -> None:
        nonlocal app_called
        app_called = True

    middleware = RequestBodyLimit(app)
    scope = {"type": "http", "method": "POST", "headers": headers or []}
    await middleware(scope, receive, send)
    return responses, app_called


@pytest.mark.anyio
async def test_body_limit_rejects_declared_oversize_before_calling_application() -> None:
    responses, app_called = await _run_middleware([], [(b"content-length", b"1048577")])

    assert responses[0]["status"] == 413
    assert app_called is False


@pytest.mark.anyio
async def test_body_limit_rejects_chunked_oversize_without_buffering_remaining_body() -> None:
    responses, app_called = await _run_middleware(
        [
            {"type": "http.request", "body": b"x" * 600_000, "more_body": True},
            {"type": "http.request", "body": b"y" * 500_000, "more_body": True},
        ]
    )

    assert responses[0]["status"] == 413
    assert app_called is False
