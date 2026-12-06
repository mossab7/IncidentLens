import json
import re
import time
from typing import Any

from app.providers.http import ProviderError, SafeHttpProvider

_LABEL = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


class LokiProvider(SafeHttpProvider):
    name = "loki.query"
    service_path = "loki/api/v1"

    def __init__(self, base_url: str, **options: Any) -> None:
        super().__init__(base_url, **options)

    @staticmethod
    def _selector(labels: dict[str, str]) -> str:
        if not labels or len(labels) > 16:
            raise ProviderError("invalid_query", "Loki requires 1 to 16 stream labels")
        selectors: list[str] = []
        for key, value in sorted(labels.items()):
            if not _LABEL.fullmatch(key) or len(value) > 128:
                raise ProviderError("invalid_query", "Loki label selector is invalid")
            selectors.append(f"{key}={json.dumps(value, ensure_ascii=True)}")
        return "{" + ",".join(selectors) + "}"

    async def query_logs(
        self, labels: dict[str, str], *, since_seconds: int = 300
    ) -> list[dict[str, str]]:
        if not 1 <= since_seconds <= 3600:
            raise ProviderError("query_limit", "Log time range must be between 1 and 3600 seconds")
        end = time.time_ns()
        payload = await self._get_json(
            "query_range",
            {
                "query": self._selector(labels),
                "start": str(end - since_seconds * 1_000_000_000),
                "end": str(end),
                "limit": self.limits.max_results,
                "direction": "backward",
            },
        )
        if payload.get("status") != "success":
            raise ProviderError("query_failed", "Loki did not complete the query")
        data = payload.get("data")
        streams = data.get("result") if isinstance(data, dict) else None
        if not isinstance(streams, list):
            raise ProviderError("invalid_response", "Loki returned an invalid result set")
        entries: list[dict[str, str]] = []
        for stream in streams:
            if not isinstance(stream, dict) or not isinstance(stream.get("values"), list):
                raise ProviderError("invalid_response", "Loki returned an invalid stream")
            labels_found = stream.get("stream", {})
            if not isinstance(labels_found, dict):
                raise ProviderError("invalid_response", "Loki returned invalid stream labels")
            for value in stream["values"]:
                if not isinstance(value, list) or len(value) != 2:
                    raise ProviderError("invalid_response", "Loki returned an invalid log entry")
                entries.append(
                    {
                        "timestamp": str(value[0]),
                        "line": str(value[1])[:4096],
                        "labels": json.dumps(labels_found, sort_keys=True),
                    }
                )
                if len(entries) > self.limits.max_results:
                    raise ProviderError("result_limit", "Loki returned too many log entries")
        return entries

    async def discover_capabilities(self) -> dict[str, str]:
        payload = await self._get_json("status/buildinfo", {})
        version = payload.get("version")
        if not isinstance(version, str):
            # Loki versions are exposed by `/loki/api/v1/status/buildinfo` under version.
            raise ProviderError("invalid_response", "Loki capability response is invalid")
        return {"service": "loki", "version": version}
