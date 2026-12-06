import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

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


def test_workspace_dashboard_url_is_allowlisted_and_uses_trusted_origin() -> None:
    provider = GrafanaProvider(_settings())

    assert (
        provider.dashboard_url("demo", "service_42")
        == "https://grafana.example/observe/d/service_42"
    )
    assert provider.dashboard_url("other", "service_42") is None
    assert provider.dashboard_url("demo", "bad/uid") is None


def test_provisioned_dashboard_uses_bounded_api_metrics_and_no_data_states() -> None:
    dashboard_path = (
        Path(__file__).parents[1]
        / "observability"
        / "grafana"
        / "dashboards"
        / "incidentlens-api.json"
    )
    dashboard = json.loads(dashboard_path.read_text())
    fixture_dashboard = Path(__file__).parent / "fixtures/grafana/dashboards/incidentlens-api.json"
    assert fixture_dashboard.read_text() == dashboard_path.read_text()
    assert dashboard["uid"] == "incidentlens_api"
    panels = {panel["title"]: panel for panel in dashboard["panels"]}
    request_expr = panels["API request rate by route"]["targets"][0]["expr"]
    latency_expr = panels["API request latency (p95)"]["targets"][0]["expr"]
    assert "incidentlens_api_requests_total" in request_expr
    assert "sum by (route)" in request_expr
    assert "incidentlens_api_request_duration_seconds_bucket" in latency_expr
    assert "histogram_quantile(0.95" in latency_expr
    assert panels["API request rate by route"]["fieldConfig"]["defaults"]["noValue"]
    api_status = panels["API scrape status"]
    api_status_defaults = api_status["fieldConfig"]["defaults"]
    assert api_status_defaults["noValue"] == "No scrape data"
    assert api_status_defaults["mappings"][0]["options"] == {
        "0": {"text": "API/provider failure"},
        "1": {"text": "API up"},
    }
    assert "datasource/provider failure" in api_status["description"]

    scrape_age = panels["Scrape data age (stale after 60s)"]
    scrape_age_defaults = scrape_age["fieldConfig"]["defaults"]
    assert scrape_age_defaults["noValue"] == "No scrape data"
    assert scrape_age_defaults["thresholds"] == {
        "mode": "absolute",
        "steps": [
            {"color": "green", "value": None},
            {"color": "yellow", "value": 30},
            {"color": "red", "value": 60},
        ],
    }
    assert "yellow at 30 seconds and red at 60 seconds or above" in scrape_age["description"]
    assert "datasource/provider failure" in scrape_age["description"]
    provider_status = panels["Prometheus provider status"]
    provider_defaults = provider_status["fieldConfig"]["defaults"]
    assert provider_defaults["noValue"] == "No provider scrape data"
    assert provider_defaults["mappings"][0]["options"] == {
        "0": {"text": "Prometheus provider failure"},
        "1": {"text": "Prometheus provider up"},
    }
    assert provider_status["targets"][0]["expr"] == 'max(up{job="prometheus"})'
    assert "datasource query errors" in provider_status["description"].casefold()
    fixture_compose = (Path(__file__).parent / "fixtures/grafana/docker-compose.yaml").read_text()
    grafana_runner = (Path(__file__).parents[1] / "scripts/test-grafana-e2e.sh").read_text()
    assert "GRAFANA_WORKSPACE_DASHBOARDS: ${GRAFANA_WORKSPACE_DASHBOARDS:?" in fixture_compose
    expected_dashboard_map = (
        "printf -v GRAFANA_WORKSPACE_DASHBOARDS "
        '\'{"%s":["payments_42","incidentlens_api"]}\' '
        '"$grafana_owner_slug"'
    )
    assert expected_dashboard_map in grafana_runner
    role_test_command = 'uv run pytest "$repo_root/tests/integration/test_role_authorization.py" -q'
    worker_start_command = "up -d --build --wait --wait-timeout 180 worker"
    assert grafana_runner.index(role_test_command) < grafana_runner.index(worker_start_command)

    dashboard_root = "path: /var/lib/grafana/dashboards"
    production_provider_path = (
        "../../../observability/grafana/provisioning/dashboards/incidentlens-provider.yaml:"
        "/etc/grafana/provisioning/dashboards/incidentlens-provider.yaml:ro"
    )
    production_dashboard_provider = (
        Path(__file__).parents[1]
        / "observability/grafana/provisioning/dashboards/incidentlens-provider.yaml"
    ).read_text()
    assert production_provider_path in fixture_compose
    assert dashboard_root in production_dashboard_provider
    fixture_datasource = (
        Path(__file__).parent / "fixtures/grafana/provisioning/datasources/prometheus.yaml"
    )
    production_datasource = (
        Path(__file__).parents[1] / "observability/grafana/provisioning/datasources/prometheus.yaml"
    )
    assert fixture_datasource.read_text() == production_datasource.read_text()
    prometheus_config = (Path(__file__).parent / "fixtures/grafana/prometheus.yml").read_text()
    assert "job_name: incidentlens-api" in prometheus_config
    assert "job_name: prometheus" in prometheus_config
    assert "targets: [prometheus:9090]" in prometheus_config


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
