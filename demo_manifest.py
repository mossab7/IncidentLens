"""Load and validate the versioned seven-scenario local demo contract."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCENARIO_COUNT = 7
SCENARIO_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DEMO_RUN_ID_LENGTH = 32
FINGERPRINT_PREFIX = "demo-"
FINGERPRINT_SEPARATOR = "-"
FINGERPRINT_TEMPLATE = f"{FINGERPRINT_PREFIX}{{run_id}}{FINGERPRINT_SEPARATOR}{{scenario_id}}"
MAX_SCENARIO_ID_CHARS = (
    64 - len(FINGERPRINT_PREFIX) - DEMO_RUN_ID_LENGTH - len(FINGERPRINT_SEPARATOR)
)
MAX_MANIFEST_STRING_CHARS = 512
MAX_MANIFEST_BYTES = 256 * 1024
MAX_RESET_ITEMS = 16
MAX_RESET_ITEM_CHARS = 160
SEVERITIES = {"info", "warning", "critical"}
EVIDENCE_TOOLS = ["query_metrics", "query_logs", "search_knowledge"]


class ManifestError(ValueError):
    """Raised when the scenario manifest is malformed or incomplete."""


def _object(value: object, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ManifestError(f"{where} must be an object")
    return value


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_MANIFEST_STRING_CHARS:
        raise ManifestError(f"{where} must be a non-empty string of at most 512 characters")
    return value


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:
    if key not in mapping:
        raise ManifestError(f"{where}.{key} is required")
    return mapping[key]


def validate_manifest(value: object) -> dict[str, Any]:
    manifest = _object(value, "manifest")
    schema_version = manifest.get("schema_version")
    if type(schema_version) is not int or schema_version != 1:
        raise ManifestError("manifest.schema_version must be integer 1")
    if manifest.get("decision_mode") != "deterministic":
        raise ManifestError("manifest.decision_mode must be deterministic")

    seed = _object(_require(manifest, "seed_semantics", "manifest"), "seed_semantics")
    for field in (
        "activation_endpoint",
        "idempotency_key",
        "published_state",
        "repeat_behavior",
        "version_change_behavior",
        "legacy_state_migration",
    ):
        _string(_require(seed, field, "seed_semantics"), f"seed_semantics.{field}")
    if seed["activation_endpoint"] != "/activate":
        raise ManifestError("seed_semantics.activation_endpoint must be /activate")

    reset = _object(_require(manifest, "reset_semantics", "manifest"), "reset_semantics")
    for field in (
        "api_endpoint",
        "workload_endpoint",
        "loki_cleanup",
        "scope",
        "retry_behavior",
        "foreign_workspace_behavior",
    ):
        _string(_require(reset, field, "reset_semantics"), f"reset_semantics.{field}")
    if reset["api_endpoint"] != "/api/v1/demo/reset" or reset["workload_endpoint"] != "/reset":
        raise ManifestError("reset_semantics endpoints do not match the demo implementation")

    scenarios = _require(manifest, "scenarios", "manifest")
    if not isinstance(scenarios, list) or len(scenarios) != SCENARIO_COUNT:
        raise ManifestError(f"manifest.scenarios must contain exactly {SCENARIO_COUNT} entries")

    seen: set[str] = set()
    for index, raw in enumerate(scenarios):
        where = f"scenarios[{index}]"
        scenario = _object(raw, where)
        scenario_id = _string(_require(scenario, "id", where), f"{where}.id")
        if len(scenario_id) > MAX_SCENARIO_ID_CHARS or not SCENARIO_ID.fullmatch(scenario_id):
            raise ManifestError(f"{where}.id is invalid")
        if scenario_id in seen:
            raise ManifestError(f"duplicate scenario id: {scenario_id}")
        seen.add(scenario_id)
        title = _string(_require(scenario, "title", where), f"{where}.title")
        service = _string(_require(scenario, "service", where), f"{where}.service")
        if len(title) > 240:
            raise ManifestError(f"{where}.title exceeds the incident title limit")
        if len(service) > 80 or not SCENARIO_ID.fullmatch(service):
            raise ManifestError(f"{where}.service is invalid")
        severity = _string(_require(scenario, "severity", where), f"{where}.severity")
        if severity not in SEVERITIES:
            raise ManifestError(f"{where}.severity is invalid")

        inputs = _object(_require(scenario, "inputs", where), f"{where}.inputs")
        initial = _require(inputs, "counter_initial_increment", f"{where}.inputs")
        rate = _require(inputs, "counter_increment_per_second", f"{where}.inputs")
        if not isinstance(initial, int) or isinstance(initial, bool) or initial < 1:
            raise ManifestError(f"{where}.inputs.counter_initial_increment must be positive")
        if not isinstance(rate, int) or isinstance(rate, bool) or rate < 1:
            raise ManifestError(f"{where}.inputs.counter_increment_per_second must be positive")
        log_line = _string(
            _require(inputs, "log_line", f"{where}.inputs"), f"{where}.inputs.log_line"
        )

        seed_contract = _object(_require(scenario, "seed", where), f"{where}.seed")
        seed_version = _require(seed_contract, "version", f"{where}.seed")
        if not isinstance(seed_version, int) or isinstance(seed_version, bool) or seed_version < 1:
            raise ManifestError(f"{where}.seed.version must be a positive integer")
        if _require(seed_contract, "run_id_source", f"{where}.seed") != "DEMO_RUN_ID":
            raise ManifestError(f"{where}.seed.run_id_source is unsupported")
        if _require(seed_contract, "scenario_id", f"{where}.seed") != scenario_id:
            raise ManifestError(f"{where}.seed.scenario_id must match id")
        if _require(seed_contract, "initial_counter_increment", f"{where}.seed") != initial:
            raise ManifestError(f"{where}.seed.initial_counter_increment must match inputs")
        if _require(seed_contract, "counter_increment_per_second", f"{where}.seed") != rate:
            raise ManifestError(f"{where}.seed.counter_increment_per_second must match inputs")
        if _require(seed_contract, "emits_log", f"{where}.seed") != log_line:
            raise ManifestError(f"{where}.seed.emits_log must match inputs.log_line")
        _string(
            _require(seed_contract, "repeat_delivery", f"{where}.seed"),
            f"{where}.seed.repeat_delivery",
        )
        expected_event = _object(
            _require(seed_contract, "expected_event", f"{where}.seed"),
            f"{where}.seed.expected_event",
        )
        if expected_event != {
            "type": "alertmanager_firing_delivery",
            "status_code": 202,
            "incident_created": True,
            "deduplicated": False,
            "fingerprint_template": FINGERPRINT_TEMPLATE,
        }:
            raise ManifestError(f"{where}.seed.expected_event is invalid")

        reset_contract = _object(_require(scenario, "reset", where), f"{where}.reset")
        if _require(reset_contract, "workspace_slug", f"{where}.reset") != "demo":
            raise ManifestError(f"{where}.reset.workspace_slug must be demo")
        if (
            _require(reset_contract, "authorization", f"{where}.reset")
            != "configured demo workspace owner bearer token"
        ):
            raise ManifestError(f"{where}.reset.authorization is invalid")
        if _require(reset_contract, "confirmation", f"{where}.reset") != "RESET_DEMO_WORKSPACE":
            raise ManifestError(f"{where}.reset.confirmation is invalid")
        cleared = _require(reset_contract, "data_cleared", f"{where}.reset")
        if not isinstance(cleared, list) or not cleared:
            raise ManifestError(f"{where}.reset.data_cleared must be a non-empty string list")
        if len(cleared) > MAX_RESET_ITEMS:
            raise ManifestError(
                f"{where}.reset.data_cleared may contain at most {MAX_RESET_ITEMS} items"
            )
        for item_index, item in enumerate(cleared):
            item = _string(item, f"{where}.reset.data_cleared[{item_index}]")
            if len(item) > MAX_RESET_ITEM_CHARS:
                raise ManifestError(
                    f"{where}.reset.data_cleared[{item_index}] exceeds "
                    f"{MAX_RESET_ITEM_CHARS} characters"
                )
        _string(_require(reset_contract, "preserves", f"{where}.reset"), f"{where}.reset.preserves")
        if _require(reset_contract, "idempotent", f"{where}.reset") is not True:
            raise ManifestError(f"{where}.reset.idempotent must be true")

        metrics = _object(
            _require(scenario, "expected_metrics", where), f"{where}.expected_metrics"
        )
        if _require(metrics, "name", f"{where}.expected_metrics") != "http_requests_total":
            raise ManifestError(f"{where}.expected_metrics.name is unsupported")
        metric_labels = _object(
            _require(metrics, "labels", f"{where}.expected_metrics"),
            f"{where}.expected_metrics.labels",
        )
        if metric_labels != {"service": service, "scenario": scenario_id}:
            raise ManifestError(f"{where}.expected_metrics.labels must match service and id")
        threshold = _require(metrics, "rate_greater_than", f"{where}.expected_metrics")
        if not isinstance(threshold, int | float) or isinstance(threshold, bool) or threshold < 0:
            raise ManifestError(f"{where}.expected_metrics.rate_greater_than must be non-negative")

        logs = _object(_require(scenario, "expected_logs", where), f"{where}.expected_logs")
        log_labels = _object(
            _require(logs, "labels", f"{where}.expected_logs"), f"{where}.expected_logs.labels"
        )
        if log_labels != {"service": service, "scenario": scenario_id, "level": "error"}:
            raise ManifestError(f"{where}.expected_logs.labels must match the workload stream")
        if _require(logs, "contains", f"{where}.expected_logs") != log_line:
            raise ManifestError(f"{where}.expected_logs.contains must match inputs.log_line")

        alert = _object(_require(scenario, "expected_alert", where), f"{where}.expected_alert")
        if _require(alert, "status", f"{where}.expected_alert") != "firing":
            raise ManifestError(f"{where}.expected_alert.status must be firing")
        alert_labels = _object(
            _require(alert, "labels", f"{where}.expected_alert"),
            f"{where}.expected_alert.labels",
        )
        if alert_labels != {
            "alertname": title,
            "severity": severity,
            "service": service,
            "scenario": scenario_id,
        }:
            raise ManifestError(f"{where}.expected_alert.labels do not match scenario inputs")
        if (
            _require(alert, "fingerprint_template", f"{where}.expected_alert")
            != FINGERPRINT_TEMPLATE
        ):
            raise ManifestError(f"{where}.expected_alert.fingerprint_template is unsupported")
        first_delivery = _object(
            _require(alert, "first_delivery", f"{where}.expected_alert"),
            f"{where}.expected_alert.first_delivery",
        )
        if first_delivery != {"deduplicated": False, "resolved": False}:
            raise ManifestError(f"{where}.expected_alert.first_delivery is invalid")
        duplicate_delivery = _object(
            _require(alert, "duplicate_delivery", f"{where}.expected_alert"),
            f"{where}.expected_alert.duplicate_delivery",
        )
        if duplicate_delivery != {
            "deduplicated": True,
            "resolved": False,
            "same_incident": True,
        }:
            raise ManifestError(f"{where}.expected_alert.duplicate_delivery is invalid")

        expected_incident = _object(
            _require(scenario, "expected_incident", where), f"{where}.expected_incident"
        )
        if expected_incident != {
            "status": "open",
            "title": title,
            "severity": severity,
            "labels": alert_labels,
        }:
            raise ManifestError(
                f"{where}.expected_incident must match the persisted alert incident"
            )

        investigation = _object(
            _require(scenario, "expected_investigation", where),
            f"{where}.expected_investigation",
        )
        if (
            _require(investigation, "terminal_status", f"{where}.expected_investigation")
            != "completed"
        ):
            raise ManifestError(f"{where}.expected_investigation.terminal_status must be completed")
        if (
            _require(investigation, "finding_status", f"{where}.expected_investigation")
            != "inconclusive"
        ):
            raise ManifestError(
                f"{where}.expected_investigation.finding_status must be inconclusive"
            )
        if _require(investigation, "tool_calls", f"{where}.expected_investigation") != 3:
            raise ManifestError(f"{where}.expected_investigation.tool_calls must be 3")
        if (
            _require(investigation, "evidence_tools", f"{where}.expected_investigation")
            != EVIDENCE_TOOLS
        ):
            raise ManifestError(f"{where}.expected_investigation.evidence_tools are invalid")
        if (
            _require(investigation, "metrics_available", f"{where}.expected_investigation")
            is not True
        ):
            raise ManifestError(f"{where}.expected_investigation.metrics_available must be true")
        min_series = _require(
            investigation, "minimum_metric_series", f"{where}.expected_investigation"
        )
        if not isinstance(min_series, int) or isinstance(min_series, bool) or min_series < 1:
            raise ManifestError(
                f"{where}.expected_investigation.minimum_metric_series must be positive"
            )
        if _require(investigation, "logs_available", f"{where}.expected_investigation") is not True:
            raise ManifestError(f"{where}.expected_investigation.logs_available must be true")
        if _require(investigation, "log_contains", f"{where}.expected_investigation") != log_line:
            raise ManifestError(
                f"{where}.expected_investigation.log_contains must match inputs.log_line"
            )
        if (
            _require(investigation, "root_cause_confirmed", f"{where}.expected_investigation")
            is not False
        ):
            raise ManifestError(
                f"{where}.expected_investigation.root_cause_confirmed must be false"
            )
        _string(
            _require(investigation, "limit", f"{where}.expected_investigation"),
            f"{where}.expected_investigation.limit",
        )

    return manifest


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as source:
            payload = source.read(MAX_MANIFEST_BYTES + 1)
    except OSError as exc:
        raise ManifestError("scenario manifest could not be read") from exc
    if len(payload) > MAX_MANIFEST_BYTES:
        raise ManifestError(f"scenario manifest exceeds {MAX_MANIFEST_BYTES} bytes")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ManifestError("scenario manifest could not be read") from exc
    return validate_manifest(data)
