from app.config import Settings
from app.providers.contracts import LogsProvider, TelemetryProvider
from app.providers.loki import LokiProvider
from app.providers.prometheus import PrometheusProvider


def configured_providers(
    settings: Settings,
) -> dict[str, TelemetryProvider | LogsProvider]:
    """Build only explicitly configured deployment-owned provider capabilities."""
    providers: dict[str, TelemetryProvider | LogsProvider] = {}
    if settings.prometheus_url:
        providers["prometheus"] = PrometheusProvider(
            settings.prometheus_url,
            allowed_cidrs=settings.cidr_list(settings.prometheus_allowed_cidrs),
        )
    if settings.loki_url:
        providers["loki"] = LokiProvider(
            settings.loki_url,
            allowed_cidrs=settings.cidr_list(settings.loki_allowed_cidrs),
        )
    return providers


def configured_prometheus(settings: Settings) -> PrometheusProvider | None:
    if not settings.prometheus_url:
        return None
    return PrometheusProvider(
        settings.prometheus_url,
        allowed_cidrs=settings.cidr_list(settings.prometheus_allowed_cidrs),
    )


def configured_loki(settings: Settings) -> LokiProvider | None:
    if not settings.loki_url:
        return None
    return LokiProvider(
        settings.loki_url,
        allowed_cidrs=settings.cidr_list(settings.loki_allowed_cidrs),
    )
