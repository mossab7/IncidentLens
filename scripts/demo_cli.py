#!/usr/bin/env python3
"""Drive the isolated demo through the real workload and IncidentLens HTTP APIs."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from demo_manifest import load_manifest

API_URL = os.environ["INCIDENTLENS_API_URL"].rstrip("/")
WORKLOAD_URL = os.environ["DEMO_WORKLOAD_URL"].rstrip("/")
PROMETHEUS_URL = os.environ["DEMO_PROMETHEUS_URL"].rstrip("/")
INTERNAL_TOKEN = os.environ["DEMO_INTERNAL_TOKEN"]
RUN_ID = os.environ["DEMO_RUN_ID"]
USER_TOKEN = os.environ["DEMO_WORKSPACE_TOKEN"]
WEBHOOK_TOKEN = os.environ["DEMO_ALERTMANAGER_TOKEN"]
WORKSPACE_SLUG = os.environ["DEMO_WORKSPACE_SLUG"]
MANIFEST = load_manifest(Path(os.environ.get("DEMO_SCENARIOS_PATH", "/app/scenarios.json")))


def request_json(
    url: str,
    *,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = {"Accept": "application/json"}
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise RuntimeError("demo HTTP response exceeded the configured read limit")
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read(32_000)
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = {"detail": "demo HTTP request failed"}
        raise RuntimeError(f"demo HTTP request returned {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("demo service is unavailable") from exc


def scenarios() -> list[dict[str, Any]]:
    return MANIFEST["scenarios"]


def reset() -> None:
    # The API reset is authenticated and scoped to DEMO_WORKSPACE_SLUG. The
    # workload reset uses a separate local-only token and is not host-published.
    status, result = request_json(
        f"{API_URL}{MANIFEST['reset_semantics']['api_endpoint']}",
        method="POST",
        payload={"confirm": MANIFEST["scenarios"][0]["reset"]["confirmation"]},
        headers={"Authorization": f"Bearer {USER_TOKEN}"},
    )
    if status != 200 or result.get("workspace") != WORKSPACE_SLUG:
        raise RuntimeError("IncidentLens refused the scoped demo workspace reset")
    status, result = request_json(
        f"{WORKLOAD_URL}{MANIFEST['reset_semantics']['workload_endpoint']}",
        method="POST",
        payload={},
        headers={"X-Demo-Token": INTERNAL_TOKEN},
    )
    if status != 200 or result.get("reset") is not True:
        raise RuntimeError("demo workload reset failed after workspace reset")
    print(json.dumps({"reset": True, "workspace": WORKSPACE_SLUG}, sort_keys=True))


def wait_for_metric(metric_name: str, labels: dict[str, str], threshold: float) -> None:
    selector = ",".join(f'{key}="{value}"' for key, value in sorted(labels.items()))
    query = urllib.parse.urlencode({"query": f"sum(rate({metric_name}{{{selector}}}[1m]))"})
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        _, result = request_json(f"{PROMETHEUS_URL}/api/v1/query?{query}")
        data = result.get("data", {})
        rows = data.get("result", []) if isinstance(data, dict) else []
        sample = rows[0].get("value") if rows and isinstance(rows[0], dict) else None
        if isinstance(sample, list) and len(sample) == 2 and float(sample[1]) > threshold:
            return
        time.sleep(1)
    raise RuntimeError(
        "instrumented workload metric did not appear in Prometheus within 30 seconds"
    )


def seed(scenario: dict[str, Any]) -> None:
    scenario_id = scenario["id"]
    status, activated = request_json(
        f"{WORKLOAD_URL}/activate",
        method="POST",
        payload={"scenario_id": scenario_id},
        headers={"X-Demo-Token": INTERNAL_TOKEN},
    )
    if status != 202 or activated.get("active") is not True:
        raise RuntimeError("instrumented workload did not activate the scenario")

    metrics = scenario["expected_metrics"]
    labels = metrics["labels"]
    wait_for_metric(metrics["name"], labels, metrics["rate_greater_than"])
    expected_alert = scenario["expected_alert"]
    alert = {
        "status": expected_alert["status"],
        "fingerprint": expected_alert["fingerprint_template"].format(
            run_id=RUN_ID, scenario_id=scenario_id
        ),
        "startsAt": "2026-01-01T00:00:00Z",
        "labels": expected_alert["labels"],
        "annotations": {"summary": scenario["title"]},
    }
    status, result = request_json(
        f"{API_URL}/api/v1/webhooks/alertmanager",
        method="POST",
        payload={"alerts": [alert]},
        headers={"X-Alertmanager-Token": WEBHOOK_TOKEN},
    )
    if (
        status != 202
        or not isinstance(result, dict)
        or not isinstance(result.get("alerts"), list)
        or len(result["alerts"]) != 1
        or not isinstance(result["alerts"][0], dict)
    ):
        raise RuntimeError("Alertmanager webhook returned an invalid demo alert result")
    delivery = result["alerts"][0]
    deduplicated = delivery.get("deduplicated")
    resolved = delivery.get("resolved")
    if type(deduplicated) is not bool or type(resolved) is not bool:
        raise RuntimeError("Alertmanager webhook returned invalid delivery status")
    if not isinstance(delivery.get("incident_id"), str) or not delivery["incident_id"].strip():
        raise RuntimeError("Alertmanager webhook did not return the demo incident identity")

    observed_delivery = {"deduplicated": deduplicated, "resolved": resolved}
    expected_deliveries = (
        ("first_delivery", expected_alert["first_delivery"]),
        ("duplicate_delivery", expected_alert["duplicate_delivery"]),
    )
    matching_delivery = next(
        (
            name
            for name, expected in expected_deliveries
            if all(expected.get(key) is value for key, value in observed_delivery.items())
        ),
        None,
    )
    if matching_delivery is None:
        raise RuntimeError(
            "Alertmanager delivery result matches neither manifest first nor duplicate delivery"
        )
    if (
        matching_delivery == "duplicate_delivery"
        and expected_alert["duplicate_delivery"].get("same_incident") is not True
    ):
        raise RuntimeError("demo manifest must require duplicate delivery to reuse the incident")
    print(json.dumps({"scenario": scenario_id, "incident": delivery}, sort_keys=True))


def main() -> int:
    command = os.environ.get("DEMO_COMMAND", "list")
    entries = scenarios()
    if command == "list":
        print(json.dumps(entries, indent=2, sort_keys=True))
        return 0
    if command == "reset":
        reset()
        return 0
    if command == "seed":
        scenario_id = os.environ.get("DEMO_SCENARIO_ID", "")
        scenario = next((row for row in entries if row["id"] == scenario_id), None)
        if scenario is None:
            print("unknown demo scenario id", file=sys.stderr)
            return 2
        seed(scenario)
        return 0
    print("DEMO_COMMAND must be list, reset, or seed", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
