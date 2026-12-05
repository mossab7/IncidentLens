import pytest
from app.main import app
from httpx import ASGITransport, AsyncClient
from prometheus_client.parser import text_string_to_metric_families


@pytest.mark.anyio
async def test_unrecognized_http_method_uses_bounded_metric_label() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://incidentlens.test"
    ) as client:
        response = await client.request("CUSTOM-RESET", "/healthz")
        assert response.status_code == 405

        metrics = await client.get("/metrics")

    samples = [
        sample
        for family in text_string_to_metric_families(metrics.text)
        for sample in family.samples
        if sample.name == "incidentlens_api_requests_total"
    ]
    assert any(
        sample.labels == {"method": "OTHER", "route": "/healthz", "status": "405"}
        for sample in samples
    )
    assert 'method="CUSTOM-RESET"' not in metrics.text
