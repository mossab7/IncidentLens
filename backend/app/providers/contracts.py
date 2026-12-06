from typing import Any, Protocol


class TelemetryProvider(Protocol):
    """Named, bounded telemetry capability consumed by investigation tools."""

    name: str

    async def query_metrics(self, labels: dict[str, str]) -> dict[str, Any]: ...


class LogsProvider(Protocol):
    """Named, bounded log query capability."""

    name: str

    async def query_logs(
        self, labels: dict[str, str], *, since_seconds: int = 300
    ) -> list[dict[str, str]]: ...

    async def discover_capabilities(self) -> dict[str, str]: ...
