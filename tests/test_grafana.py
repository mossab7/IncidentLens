import asyncio
import json
from collections.abc import Awaitable, Callable

import httpx
import pytest
from app.config import Settings
from app.providers.grafana import GrafanaProvider, configured_grafana
from app.providers.http import ProviderError


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "grafana_url": "http://grafana.internal:3000",
        "grafana_public_url": "https://grafana.example/observe",
        "grafana_allowed_cidrs": "172.20.0.0/16",
        "grafana_api_key": "super-secret-token",
        "grafana_workspace_dashboards": json.dumps({"demo": ["service_42"]}),
        "grafana_variable_labels": "service,team",
    }
    values.update(overrides)
    return Settings(**values)


def _mock_factory(
    handler: Callable[[httpx.Request], Awaitable[httpx.Response]],
) -> Callable[..., httpx.AsyncBaseTransport]:
    return lambda _pins, _verify, _max: httpx.MockTransport(handler)


async def _grafana_resolver(_host: str, _port: int) -> tuple[str, ...]:
    return ("172.20.0.10",)


def test_grafana_configuration_fails_closed() -> None:
    assert configured_grafana(Settings()) is None
    assert configured_grafana(_settings(grafana_allowed_cidrs="")) is None
    assert configured_grafana(_settings(grafana_public_url="http://untrusted.example")) is None
    assert configured_grafana(_settings(grafana_workspace_dashboards="{bad json")) is None
    assert configured_grafana(_settings(grafana_variable_labels="bad-label")) is None
    assert configured_grafana(_settings(grafana_api_key="")) is None


@pytest.mark.asyncio
async def test_dashboard_search_uses_fixed_target_and_only_allowlisted_uids_and_labels() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "uid": "service_42",
                    "title": "Service dashboard",
                    "url": "http://attacker.invalid/steal",
                    "slug": "evil",
                },
                {"uid": "not-allowed", "title": "Private"},
                {"uid": "bad/uid", "title": "Invalid"},
            ],
        )

    provider = GrafanaProvider(_settings())
    provider._resolver = _grafana_resolver
    provider._transport_factory = _mock_factory(handler)
    dashboards = await provider.search(
        "demo", "payments & api", {"service": "payments / api", "team": "ops", "secret": "hide"}
    )
    assert len(requests) == 1
    request = requests[0]
    assert request.url.path == "/api/search"
    assert request.url.params["type"] == "dash-db"
    assert request.url.params["limit"] == "20"
    assert request.url.params["page"] == "1"
    assert request.url.params["query"] == "payments & api"
    assert request.headers["Authorization"] == "Bearer super-secret-token"
    assert dashboards == [
        {
            "uid": "service_42",
            "title": "Service dashboard",
            "href": "https://grafana.example/observe/d/service_42?var-service=payments+%2F+api&var-team=ops",
        }
    ]
    assert "attacker.invalid" not in str(dashboards)
    assert "secret" not in str(dashboards)
    assert "super-secret-token" not in str(dashboards)


@pytest.mark.asyncio
async def test_grafana_query_and_dns_are_bounded() -> None:
    provider = GrafanaProvider(_settings())
    provider._resolver = _grafana_resolver
    provider._transport_factory = _mock_factory(lambda _: httpx.Response(200, json=[]))
    for query in ("x" * 101,):
        with pytest.raises(ProviderError) as error:
            await provider.search("demo", query, {})
        assert error.value.code == "invalid_query"
    provider._resolver = lambda _host, _port: _mixed_private_dns()
    with pytest.raises(ProviderError) as error:
        await provider.search("demo", "valid", {})
    assert error.value.code == "address_denied"


@pytest.mark.asyncio
async def test_grafana_result_count_is_bounded() -> None:
    async def too_many(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[{"uid": f"uid_{index}", "title": "Dashboard"} for index in range(21)],
        )

    provider = GrafanaProvider(_settings())
    provider._resolver = _grafana_resolver
    provider._transport_factory = _mock_factory(too_many)
    with pytest.raises(ProviderError) as error:
        await provider.search("demo", "query", {})
    assert error.value.code == "invalid_response"


@pytest.mark.asyncio
async def test_grafana_rejects_non_json_content_type() -> None:
    async def non_json(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"[]", headers={"Content-Type": "text/plain"})

    provider = GrafanaProvider(_settings())
    provider._resolver = _grafana_resolver
    provider._transport_factory = _mock_factory(non_json)
    with pytest.raises(ProviderError) as error:
        await provider.search("demo", "query", {})
    assert error.value.code == "invalid_response"


async def _mixed_private_dns() -> tuple[str, ...]:
    return ("172.20.0.10", "169.254.169.254")


@pytest.mark.asyncio
async def test_grafana_redirect_is_not_followed_and_key_is_not_in_error() -> None:
    calls = 0

    async def redirect(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data"})

    provider = GrafanaProvider(_settings())
    provider._resolver = _grafana_resolver
    provider._transport_factory = _mock_factory(redirect)
    with pytest.raises(ProviderError) as error:
        await provider.search("demo", "valid", {})
    assert error.value.code == "upstream_error"
    assert "super-secret-token" not in str(error.value)
    assert calls == 1


@pytest.mark.asyncio
async def test_real_http_grafana_search_over_dns_pinned_transport() -> None:
    requests: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await reader.readuntil(b"\r\n\r\n")
        requests.append(request)
        body = json.dumps([{"uid": "service_42", "title": "Payments"}]).encode()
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
    provider = GrafanaProvider(
        _settings(grafana_url=f"http://grafana.test:{port}", grafana_allowed_cidrs="127.0.0.0/8")
    )
    provider._resolver = _grafana_resolver_localhost
    try:
        result = await provider.search("demo", "payment health", {"service": "payments"})
        assert (
            result[0]["href"] == "https://grafana.example/observe/d/service_42?var-service=payments"
        )
        assert requests and b"Host: grafana.test:" in requests[0]
        assert b"GET /api/search?" in requests[0]
        assert b"Authorization: Bearer super-secret-token" in requests[0]
    finally:
        server.close()
        await server.wait_closed()


async def _grafana_resolver_localhost(_host: str, _port: int) -> tuple[str, ...]:
    return ("127.0.0.1",)
