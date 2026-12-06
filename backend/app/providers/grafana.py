from __future__ import annotations

import json
import re
from urllib.parse import urlencode, urlsplit

from app.config import Settings
from app.providers.http import HttpLimits, ProviderError, SafeHttpProvider, validate_base_url

_UID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
_LABEL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class GrafanaProvider(SafeHttpProvider):
    """Safe, deployment-configured Grafana dashboard discovery."""

    name = "grafana.search"
    service_path = "api"

    def __init__(self, settings: Settings) -> None:
        if not settings.grafana_url or not settings.grafana_public_url:
            raise ValueError("Grafana URLs are required")
        if not settings.grafana_api_key.get_secret_value():
            raise ValueError("Grafana API key is required")
        cidrs = settings.cidr_list(settings.grafana_allowed_cidrs)
        if not cidrs:
            raise ValueError("Grafana allowed CIDRs are required")
        try:
            raw_allowlist = json.loads(settings.grafana_workspace_dashboards)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Grafana dashboard allowlist is invalid") from exc
        if not isinstance(raw_allowlist, dict) or not raw_allowlist:
            raise ValueError("Grafana dashboard allowlist is required")
        allowlist: dict[str, frozenset[str]] = {}
        for slug, uids in raw_allowlist.items():
            if not isinstance(slug, str) or not _SLUG.fullmatch(slug):
                raise ValueError("Grafana workspace slug is invalid")
            if (
                not isinstance(uids, list)
                or not uids
                or any(not isinstance(uid, str) or not _UID.fullmatch(uid) for uid in uids)
            ):
                raise ValueError("Grafana dashboard UID allowlist is invalid")
            allowlist[slug] = frozenset(uids)
        labels = tuple(
            item.strip() for item in settings.grafana_variable_labels.split(",") if item.strip()
        )
        if not labels or any(not _LABEL.fullmatch(label) for label in labels):
            raise ValueError("Grafana variable label allowlist is invalid")
        self.dashboard_allowlist = allowlist
        self.variable_labels = frozenset(labels)
        self.api_key = settings.grafana_api_key.get_secret_value()
        try:
            self.public_url, _ = validate_base_url(settings.grafana_public_url)
            public_parts = urlsplit(self.public_url)
            if "//" in public_parts.path or (
                public_parts.scheme != "https"
                and public_parts.hostname not in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("Grafana public URL must use HTTPS")
        except ValueError as exc:
            raise ValueError("Grafana public URL is invalid") from exc
        super().__init__(
            settings.grafana_url,
            allowed_cidrs=cidrs,
            limits=HttpLimits(
                connect_timeout=2.0,
                read_timeout=3.0,
                write_timeout=2.0,
                pool_timeout=1.0,
                max_response_bytes=1_000_000,
                max_results=20,
                retries=1,
            ),
        )

    async def search(self, workspace_slug: str, query: str, labels: object) -> list[dict[str, str]]:
        allowed_uids = self.dashboard_allowlist.get(workspace_slug)
        if allowed_uids is None:
            return []
        if not isinstance(query, str) or len(query) > 100:
            raise ProviderError("invalid_query", "Grafana search query is invalid")
        result = await self._get_json(
            "search",
            {"type": "dash-db", "limit": 20, "page": 1, "query": query},
            headers={"Authorization": f"Bearer {self.api_key}"},
            allow_array=True,
            require_json_content_type=True,
        )
        rows = result
        if not isinstance(rows, list) or len(rows) > 20:
            raise ProviderError("invalid_response", "Grafana returned invalid dashboard data")
        variables: list[tuple[str, str]] = []
        if isinstance(labels, dict):
            for key in sorted(self.variable_labels):
                value = labels.get(key)
                if isinstance(value, str) and len(value) <= 128:
                    variables.append((f"var-{key}", value))
        dashboards: list[dict[str, str]] = []
        seen: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            uid = row.get("uid")
            if (
                not isinstance(uid, str)
                or not _UID.fullmatch(uid)
                or uid not in allowed_uids
                or uid in seen
            ):
                continue
            seen.add(uid)
            title = row.get("title")
            if not isinstance(title, str):
                title = "Dashboard"
            params = urlencode(variables)
            dashboards.append(
                {
                    "uid": uid,
                    "title": title[:240],
                    "href": f"{self.public_url}/d/{uid}" + (f"?{params}" if params else ""),
                }
            )
        return dashboards

    def dashboard_url(self, workspace_slug: str, uid: str) -> str | None:
        """Build a URL only for a fixed UID present in this workspace's allowlist."""
        allowed_uids = self.dashboard_allowlist.get(workspace_slug, frozenset())
        if not _UID.fullmatch(uid) or uid not in allowed_uids:
            return None
        return f"{self.public_url}/d/{uid}"


def configured_grafana(settings: Settings) -> GrafanaProvider | None:
    """Build only complete Grafana configuration; invalid settings fail closed."""
    try:
        return GrafanaProvider(settings)
    except (ValueError, TypeError):
        return None
