import json
import re
from typing import Any

from app.providers.http import ProviderError, SafeHttpProvider

_LABEL = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


class PrometheusProvider(SafeHttpProvider):
    name = "prometheus.query"
    service_path = "api/v1"

    def __init__(self, base_url: str, **options: Any) -> None:
        super().__init__(base_url, **options)

    @staticmethod
    def _selector(labels: dict[str, str]) -> str:
        if len(labels) > 16:
            raise ProviderError("query_limit", "At most 16 metric labels may be queried")
        selectors: list[str] = []
        for key, value in sorted(labels.items()):
            if not _LABEL.fullmatch(key) or len(value) > 128:
                raise ProviderError("invalid_query", "Metric label selector is invalid")
            selectors.append(f"{key}={json.dumps(value, ensure_ascii=True)}")
        return "http_requests_total{" + ",".join(selectors) + "}"

    async def query_metrics(self, labels: dict[str, str]) -> dict[str, Any]:
        expression = f"sum(rate({self._selector(labels)}[5m]))"
        payload = await self._get_json("query", {"query": expression})
        if payload.get("status") != "success":
            raise ProviderError("query_failed", "Prometheus did not complete the query")
        data = payload.get("data")
        results = data.get("result") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ProviderError("invalid_response", "Prometheus returned an invalid result set")
        if len(results) > self.limits.max_results:
            raise ProviderError("result_limit", "Prometheus returned too many results")
        normalized: list[dict[str, Any]] = []
        for result in results:
            if not isinstance(result, dict):
                raise ProviderError("invalid_response", "Prometheus returned an invalid sample")
            metric = result.get("metric")
            value = result.get("value")
            if not isinstance(metric, dict) or not isinstance(value, list) or len(value) != 2:
                raise ProviderError("invalid_response", "Prometheus returned an invalid sample")
            normalized.append(
                {
                    "labels": {str(key): str(item) for key, item in metric.items()},
                    "timestamp": str(value[0]),
                    "value": str(value[1]),
                }
            )
        return {"source": "prometheus", "query": expression, "results": normalized}

    async def discover_capabilities(self) -> dict[str, str]:
        payload = await self._get_json("status/buildinfo", {})
        version = (
            payload.get("data", {}).get("version")
            if isinstance(payload.get("data"), dict)
            else None
        )
        if not isinstance(version, str):
            raise ProviderError("invalid_response", "Prometheus capability response is invalid")
        return {"service": "prometheus", "version": version}
