"""Local HTTP fault test for resumable demo reset orchestration."""

from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest


def load_cli(monkeypatch: pytest.MonkeyPatch, url: str) -> ModuleType:
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]))
    monkeypatch.setenv("INCIDENTLENS_API_URL", url)
    monkeypatch.setenv("DEMO_WORKLOAD_URL", url)
    monkeypatch.setenv("DEMO_PROMETHEUS_URL", url)
    monkeypatch.setenv("DEMO_INTERNAL_TOKEN", "unit-test-internal-token")
    monkeypatch.setenv("DEMO_RUN_ID", "a" * 32)
    monkeypatch.setenv("DEMO_WORKSPACE_TOKEN", "unit-test-owner")
    monkeypatch.setenv("DEMO_ALERTMANAGER_TOKEN", "unit-test-webhook")
    monkeypatch.setenv("DEMO_WORKSPACE_SLUG", "demo")
    monkeypatch.setenv(
        "DEMO_SCENARIOS_PATH", str(Path(__file__).parents[1] / "demo/scenarios.json")
    )
    path = Path(__file__).parents[1] / "scripts/demo_cli.py"
    spec = importlib.util.spec_from_file_location("incidentlens_demo_cli_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_seed_accepts_first_delivery_and_idempotent_duplicate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = load_cli(monkeypatch, "http://demo.test")
    scenario = next(row for row in cli.scenarios() if row["id"] == "checkout-5xx")
    webhook_results = iter(
        [
            {"alerts": [{"incident_id": "incident-1", "deduplicated": False, "resolved": False}]},
            {"alerts": [{"incident_id": "incident-1", "deduplicated": True, "resolved": False}]},
        ]
    )
    webhook_calls: list[dict[str, Any]] = []

    def request_json(
        url: str,
        *,
        method: str = "GET",
        payload: object | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        if url.endswith("/activate"):
            return 202, {"active": True}
        if url.endswith("/api/v1/webhooks/alertmanager"):
            webhook_calls.append(payload if isinstance(payload, dict) else {})
            return 202, next(webhook_results)
        raise AssertionError(f"unexpected demo seed URL: {url}")

    monkeypatch.setattr(cli, "request_json", request_json)
    monkeypatch.setattr(cli, "wait_for_metric", lambda *_args: None)

    cli.seed(scenario)
    cli.seed(scenario)

    output = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["incident"]["deduplicated"] for row in output] == [False, True]
    assert [row["incident"]["incident_id"] for row in output] == ["incident-1", "incident-1"]
    assert len(webhook_calls) == 2
    fingerprints = [
        call["alerts"][0]["fingerprint"] for call in webhook_calls if call.get("alerts")
    ]
    assert len(fingerprints) == 2
    assert fingerprints[0] == fingerprints[1]
    assert len(fingerprints[0]) <= 64


@pytest.mark.parametrize(
    ("delivery", "message"),
    [
        ({"incident_id": "incident-1", "deduplicated": True, "resolved": True}, "neither"),
        (
            {"incident_id": "incident-1", "deduplicated": 1, "resolved": False},
            "invalid delivery status",
        ),
        ({"incident_id": "", "deduplicated": False, "resolved": False}, "identity"),
        (None, "invalid demo alert result"),
    ],
)
def test_seed_rejects_contradictory_or_malformed_delivery(
    monkeypatch: pytest.MonkeyPatch, delivery: object, message: str
) -> None:
    cli = load_cli(monkeypatch, "http://demo.test")
    scenario = next(row for row in cli.scenarios() if row["id"] == "checkout-5xx")

    def request_json(
        url: str,
        *,
        method: str = "GET",
        payload: object | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        if url.endswith("/activate"):
            return 202, {"active": True}
        if url.endswith("/api/v1/webhooks/alertmanager"):
            return 202, {"alerts": [delivery]}
        raise AssertionError(f"unexpected demo seed URL: {url}")

    monkeypatch.setattr(cli, "request_json", request_json)
    monkeypatch.setattr(cli, "wait_for_metric", lambda *_args: None)
    with pytest.raises(RuntimeError, match=message):
        cli.seed(scenario)


def test_reset_can_resume_after_workload_reset_interruption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[tuple[str, str | None]] = []
    workload_failures = 1

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            nonlocal workload_failures
            requests.append((self.path, self.headers.get("Authorization")))
            if self.path == "/api/v1/demo/reset":
                status, result = 200, {"reset": True, "workspace": "demo"}
            elif self.path == "/reset" and workload_failures:
                workload_failures -= 1
                status, result = 503, {"detail": "interrupted once"}
            elif self.path == "/reset":
                status, result = 200, {"reset": True}
            else:
                status, result = 404, {"detail": "not found"}
            body = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cli = load_cli(monkeypatch, f"http://127.0.0.1:{server.server_port}")
    try:
        with pytest.raises(RuntimeError, match="demo HTTP request returned 503"):
            cli.reset()
        cli.reset()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert [path for path, _ in requests] == [
        "/api/v1/demo/reset",
        "/reset",
        "/api/v1/demo/reset",
        "/reset",
    ]
    assert all(auth == "Bearer unit-test-owner" for path, auth in requests if "demo/reset" in path)
