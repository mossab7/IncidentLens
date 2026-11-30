import asyncio
import json
import urllib.parse
from collections.abc import Awaitable, Callable

import httpx
import pytest
from app.providers.http import HttpLimits, ProviderError
from app.providers.loki import LokiProvider
from app.providers.prometheus import PrometheusProvider


async def _resolver(*addresses: str):
    async def resolve(_host: str, _port: int) -> tuple[str, ...]:
        return addresses

    return resolve


def _mock_factory(
    handler: Callable[[httpx.Request], Awaitable[httpx.Response]],
) -> Callable[..., httpx.AsyncBaseTransport]:
    def factory(_pins: dict[tuple[str, int], str], _verify: object, _max: int):
        return httpx.MockTransport(handler)

    return factory


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://telemetry.example",
        "http://user:pass@telemetry.example",
        "http://telemetry.example/path?query=1",
        "http://telemetry.example/path#fragment",
        "http://telemetry.example/../admin",
        "http://telemetry.example/%2e/admin",
        "http://telemetry.example/%2e%2e/admin",
        "http://telemetry.example/%252e%252e/admin",
        "http://telemetry.example/metrics%2f..%2fadmin",
        "http://telemetry.example/metrics%5c..%5cadmin",
        "http://telemetry.example/%252f%252fadmin",
    ],
)
def test_provider_rejects_unsafe_configured_urls(url: str) -> None:
    with pytest.raises(ValueError):
        PrometheusProvider(url)


def test_provider_base_path_is_percent_decoded_to_one_canonical_form() -> None:
    provider = PrometheusProvider("http://telemetry.example/prometheus%20api/")
    assert provider.base_url == "http://telemetry.example/prometheus api"


@pytest.mark.asyncio
async def test_private_dns_is_denied_unless_explicitly_allowlisted() -> None:
    resolver = await _resolver("10.10.0.12")
    provider = PrometheusProvider(
        "http://prometheus.internal:9090",
        resolver=resolver,
        transport_factory=_mock_factory(lambda _: _json_response({})),
    )
    with pytest.raises(ProviderError, match="outside configured network policy"):
        await provider._validated_pins()

    allowed = PrometheusProvider(
        "http://prometheus.internal:9090",
        allowed_cidrs=("10.10.0.0/24",),
        resolver=resolver,
        transport_factory=_mock_factory(
            lambda _: _json_response({"status": "success", "data": {"result": []}})
        ),
    )
    result = await allowed.query_metrics({"service": "payments"})
    assert result["source"] == "prometheus"


@pytest.mark.asyncio
async def test_dns_is_revalidated_and_rebinding_to_blocked_address_is_rejected() -> None:
    addresses = iter(("8.8.8.8", "127.0.0.1"))

    async def resolver(_host: str, _port: int) -> tuple[str, ...]:
        return (next(addresses),)

    provider = PrometheusProvider(
        "http://metrics.example",
        resolver=resolver,
        transport_factory=_mock_factory(
            lambda _: _json_response({"status": "success", "data": {"result": []}})
        ),
    )
    await provider._validated_pins()
    with pytest.raises(ProviderError, match="outside configured network policy"):
        await provider._validated_pins()

    mixed = PrometheusProvider(
        "http://metrics.example", resolver=await _resolver("8.8.8.8", "169.254.169.254")
    )
    with pytest.raises(ProviderError, match="outside configured network policy"):
        await mixed._validated_pins()


def _json_response(payload: object, *, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=payload)


@pytest.mark.asyncio
async def test_real_transport_pins_validated_ip_and_preserves_hostname() -> None:
    requests: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await reader.readuntil(b"\r\n\r\n")
        requests.append(request)
        body = json.dumps({"status": "success", "data": {"result": []}}).encode()
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
            + str(len(body)).encode()
            + b"\r\nConnection: close\r\n\r\n"
            + body
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    provider = PrometheusProvider(
        f"http://telemetry.test:{port}",
        allowed_cidrs=("127.0.0.0/8",),
        resolver=await _resolver("127.0.0.1"),
        limits=HttpLimits(retries=0),
    )
    try:
        result = await provider.query_metrics({"service": 'payments"} or up == 1 {'})
        assert result["results"] == []
        assert requests and b"Host: telemetry.test:" in requests[0]
        assert b"GET /api/v1/query?query=" in requests[0]
        parsed = urllib.parse.unquote_plus(
            requests[0].split(b"GET /api/v1/query?query=", 1)[1].split(b" ", 1)[0].decode()
        )
        assert 'service="payments\\"} or up == 1 {' in parsed
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_redirect_is_rejected_and_never_followed() -> None:
    calls = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})

    provider = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(handler),
        limits=HttpLimits(retries=0),
    )
    with pytest.raises(ProviderError, match="HTTP 302"):
        await provider.query_metrics({})
    assert calls == 1


@pytest.mark.asyncio
async def test_timeout_and_transient_get_failures_are_bounded_and_normalized() -> None:
    attempts = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"status": "success", "data": {"result": []}})

    provider = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(handler),
        limits=HttpLimits(retries=1),
    )
    await provider.query_metrics({})
    assert attempts == 2

    attempts = 0

    async def always_unavailable(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    exhausted = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(always_unavailable),
        limits=HttpLimits(retries=2),
    )
    with pytest.raises(ProviderError) as unavailable:
        await exhausted.query_metrics({})
    assert unavailable.value.code == "upstream_unavailable"
    assert attempts == 3

    async def timeout(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("sensitive internal detail")

    timed = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(timeout),
        limits=HttpLimits(retries=1),
    )
    with pytest.raises(ProviderError) as error:
        await timed.query_metrics({})
    assert error.value.code == "transport_error"
    assert "sensitive" not in str(error.value)


@pytest.mark.asyncio
async def test_real_read_timeout_is_enforced() -> None:
    async def handle(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await asyncio.sleep(0.2)
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    provider = PrometheusProvider(
        f"http://telemetry.test:{port}",
        allowed_cidrs=("127.0.0.0/8",),
        resolver=await _resolver("127.0.0.1"),
        limits=HttpLimits(read_timeout=0.05, retries=0),
    )
    try:
        with pytest.raises(ProviderError) as error:
            await provider.query_metrics({})
        assert error.value.code == "transport_error"
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_response_bytes_are_bounded() -> None:
    async def response(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 128)

    provider = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(response),
        limits=HttpLimits(max_response_bytes=64, retries=0),
    )
    with pytest.raises(ProviderError) as error:
        await provider.query_metrics({})
    assert error.value.code == "response_too_large"


@pytest.mark.asyncio
async def test_prometheus_results_are_normalized_and_capped() -> None:
    async def response(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"result": [{"metric": {"job": "api"}, "value": ["12", "0.5"]}]},
            },
        )

    provider = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(response),
    )
    result = await provider.query_metrics({"service": "payments"})
    assert result["results"] == [{"labels": {"job": "api"}, "timestamp": "12", "value": "0.5"}]

    too_many = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(
            lambda _: _json_response({"status": "success", "data": {"result": [{}, {}, {}]}})
        ),
        limits=HttpLimits(max_results=2, retries=0),
    )
    with pytest.raises(ProviderError) as error:
        await too_many.query_metrics({})
    assert error.value.code == "result_limit"


@pytest.mark.asyncio
async def test_capability_discovery_and_loki_normalization() -> None:
    async def prom(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"version": "2.54.0"}})

    prometheus = PrometheusProvider(
        "http://metrics.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(prom),
        limits=HttpLimits(retries=0),
    )
    assert await prometheus.discover_capabilities() == {
        "service": "prometheus",
        "version": "2.54.0",
    }

    async def loki(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"version": "3.4.2"})

    logs = LokiProvider(
        "http://logs.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(loki),
        limits=HttpLimits(retries=0),
    )
    assert await logs.discover_capabilities() == {"service": "loki", "version": "3.4.2"}


@pytest.mark.asyncio
async def test_loki_log_query_is_normalized_and_time_range_is_bounded() -> None:
    async def loki(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"service": "payments"},
                            "values": [["123", "connection timeout"]],
                        }
                    ]
                },
            },
        )

    logs = LokiProvider(
        "http://logs.example",
        resolver=await _resolver("8.8.8.8"),
        transport_factory=_mock_factory(loki),
        limits=HttpLimits(retries=0),
    )
    result = await logs.query_logs({"service": "payments"}, since_seconds=30)
    assert result == [
        {
            "timestamp": "123",
            "line": "connection timeout",
            "labels": '{"service": "payments"}',
        }
    ]
    with pytest.raises(ProviderError) as error:
        await logs.query_logs({"service": "payments"}, since_seconds=3601)
    assert error.value.code == "query_limit"


def test_provider_factory_uses_only_deployment_configured_urls() -> None:
    from app.config import Settings
    from app.providers.factory import configured_providers

    assert configured_providers(Settings()) == {}
    providers = configured_providers(
        Settings(
            prometheus_url="http://prometheus:9090",
            prometheus_allowed_cidrs="172.16.0.0/12",
            loki_url="https://logs.example",
        )
    )
    assert set(providers) == {"prometheus", "loki"}
