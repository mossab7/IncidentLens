"""Small local-only instrumented workload for the reproducible demo."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from demo_manifest import load_manifest

MANIFEST = load_manifest(Path(__file__).with_name("scenarios.json"))
SCENARIOS = {row["id"]: row for row in MANIFEST["scenarios"]}
TOKEN = os.environ["DEMO_INTERNAL_TOKEN"]
LOKI_PUSH_URL = os.environ["LOKI_PUSH_URL"]
RUN_ID = os.environ["DEMO_RUN_ID"]
STATE_PATH = Path(os.environ.get("DEMO_STATE_PATH", "/var/lib/incidentlens-demo/state.json"))
LOCK = threading.Lock()
PUBLISH_LOCK = threading.Lock()
ACTIVE: dict[str, dict[str, Any]] = {}
COUNTERS: dict[tuple[str, str], int] = {}
PublishedKey = tuple[str, str, int, str]
RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
if not RUN_ID_PATTERN.fullmatch(RUN_ID):
    raise RuntimeError("demo run ID must be a 32-character lowercase hex value")
if len(TOKEN) < 32 or any(character.isspace() for character in TOKEN):
    raise RuntimeError("demo internal token must contain at least 32 non-whitespace characters")


def load_published() -> set[PublishedKey]:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("demo workload state is unreadable") from exc
    if not isinstance(state, dict) or not isinstance(state.get("published"), list):
        raise RuntimeError("demo workload state has an unsupported format")
    entries = state["published"]
    schema_version = state.get("schema_version")
    if type(schema_version) is int and schema_version == 1:
        # Schema v1 stored only run_id:scenario_id, so the seed definition that
        # produced the entry is unknowable. Preserve it as legacy metadata and
        # allow one versioned publication the next time that scenario is seeded.
        migrated: set[PublishedKey] = set()
        for item in entries:
            if not isinstance(item, str) or len(item) > 160 or ":" not in item:
                raise RuntimeError("demo workload state contains an invalid legacy seed key")
            run_id, scenario_id = item.split(":", 1)
            if not RUN_ID_PATTERN.fullmatch(run_id) or scenario_id not in SCENARIOS:
                raise RuntimeError("demo workload state contains an invalid legacy seed key")
            migrated.add((run_id, scenario_id, 0, "legacy"))
        persist_published(migrated)
        return migrated
    if type(schema_version) is not int or schema_version != 2:
        raise RuntimeError("demo workload state has an unsupported format")

    published: set[PublishedKey] = set()
    for item in entries:
        if not isinstance(item, dict):
            raise RuntimeError("demo workload state contains an invalid seed record")
        run_id = item.get("run_id")
        scenario_id = item.get("scenario_id")
        seed_version = item.get("seed_version")
        seed_digest = item.get("seed_digest")
        if (
            not isinstance(run_id, str)
            or not RUN_ID_PATTERN.fullmatch(run_id)
            or not isinstance(scenario_id, str)
            or scenario_id not in SCENARIOS
            or not isinstance(seed_version, int)
            or isinstance(seed_version, bool)
            or seed_version < 0
            or not isinstance(seed_digest, str)
            or (
                seed_version == 0
                and seed_digest != "legacy"
                or seed_version > 0
                and (
                    len(seed_digest) != 64
                    or any(char not in "0123456789abcdef" for char in seed_digest)
                )
            )
        ):
            raise RuntimeError("demo workload state contains an invalid seed record")
        published.add((run_id, scenario_id, seed_version, seed_digest))
    return published


def persist_published(entries: set[PublishedKey]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{STATE_PATH.name}.", suffix=".tmp", dir=STATE_PATH.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(
                {
                    "schema_version": 2,
                    "published": [
                        {
                            "run_id": run_id,
                            "scenario_id": scenario_id,
                            "seed_version": seed_version,
                            "seed_digest": seed_digest,
                        }
                        for run_id, scenario_id, seed_version, seed_digest in sorted(entries)
                    ],
                },
                stream,
                separators=(",", ":"),
            )
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, STATE_PATH)
        directory_fd = os.open(STATE_PATH.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


PUBLISHED = load_published()


def seed_identity(scenario: dict[str, Any]) -> PublishedKey:
    seed_version = scenario["seed"]["version"]
    canonical = json.dumps(scenario, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    return RUN_ID, scenario["id"], seed_version, digest


def push_log(service: str, scenario_id: str, message: str) -> None:
    payload = {
        "streams": [
            {
                "stream": SCENARIOS[scenario_id]["expected_logs"]["labels"],
                "values": [[str(time.time_ns()), message]],
            }
        ]
    }
    request = urllib.request.Request(
        LOKI_PUSH_URL,
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            if response.status not in {200, 204}:
                raise RuntimeError("local Loki rejected the demo event")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("local Loki is unavailable") from exc


def increment_counters() -> None:
    while True:
        time.sleep(1)
        with LOCK:
            for service, scenario in ACTIVE.items():
                key = (service, scenario["id"])
                COUNTERS[key] = (
                    COUNTERS.get(key, 0) + scenario["inputs"]["counter_increment_per_second"]
                )


class Handler(BaseHTTPRequestHandler):
    server_version = "IncidentLensDemoWorkload/1"

    def _send(
        self, status: int, body: dict[str, object] | bytes, content_type: str = "application/json"
    ) -> None:
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authorized(self) -> bool:
        return self.headers.get("X-Demo-Token", "") == TOKEN

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            self._send(200, {"status": "ok"})
            return
        if self.path != "/metrics":
            self._send(404, {"detail": "not found"})
            return
        with LOCK:
            snapshot = sorted(COUNTERS.items())
        metric_name = MANIFEST["scenarios"][0]["expected_metrics"]["name"]
        lines = [
            f"# HELP {metric_name} Total simulated service requests",
            f"# TYPE {metric_name} counter",
        ]
        for (service, scenario_id), value in snapshot:
            metric_name = SCENARIOS[scenario_id]["expected_metrics"]["name"]
            lines.append(f'{metric_name}{{service="{service}",scenario="{scenario_id}"}} {value}')
        self._send(200, ("\n".join(lines) + "\n").encode(), "text/plain; version=0.0.4")

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/reset":
            if not self._authorized():
                self._send(401, {"detail": "valid demo token required"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, {"detail": "invalid content length"})
                return
            if size <= 0 or size > 1024:
                self._send(413, {"detail": "reset request size is invalid"})
                return
            try:
                payload = json.loads(self.rfile.read(size))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._send(400, {"detail": "reset request must be valid JSON"})
                return
            if not isinstance(payload, dict) or payload:
                self._send(422, {"detail": "reset request must be an empty JSON object"})
                return
            try:
                with PUBLISH_LOCK:
                    persist_published(set())
                    with LOCK:
                        ACTIVE.clear()
                        COUNTERS.clear()
                        PUBLISHED.clear()
            except OSError:
                self._send(503, {"detail": "demo workload state could not be persisted"})
                return
            self._send(200, {"reset": True})
            return
        if self.path != "/activate":
            self._send(404, {"detail": "not found"})
            return
        if not self._authorized():
            self._send(401, {"detail": "valid demo token required"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"detail": "invalid content length"})
            return
        if size <= 0 or size > 4096:
            self._send(413, {"detail": "scenario request size is invalid"})
            return
        try:
            data = json.loads(self.rfile.read(size))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send(400, {"detail": "scenario request must be valid JSON"})
            return
        scenario_id = (
            data.get("scenario_id")
            if isinstance(data, dict) and set(data) == {"scenario_id"}
            else None
        )
        scenario = (
            SCENARIOS.get(scenario_id)
            if isinstance(scenario_id, str) and len(scenario_id) <= 64
            else None
        )
        if scenario is None:
            self._send(404, {"detail": "unknown demo scenario"})
            return
        service = scenario["service"]
        try:
            # Serialize repeated/concurrent seed requests so one scenario/run
            # contributes exactly one Loki event.
            with PUBLISH_LOCK:
                with LOCK:
                    seed_key = seed_identity(scenario)
                    publish = seed_key not in PUBLISHED
                if publish:
                    push_log(
                        service,
                        scenario_id,
                        f"{scenario['inputs']['log_line']} demo_run={RUN_ID}",
                    )
                    persist_published(PUBLISHED | {seed_key})
                with LOCK:
                    PUBLISHED.add(seed_key)
                    key = (service, scenario_id)
                    if ACTIVE.get(service, {}).get("id") != scenario_id:
                        ACTIVE[service] = scenario
                        COUNTERS[key] = (
                            COUNTERS.get(key, 0) + scenario["inputs"]["counter_initial_increment"]
                        )
        except (RuntimeError, OSError):
            self._send(503, {"detail": "local telemetry provider is unavailable"})
            return
        self._send(202, {"scenario_id": scenario_id, "service": service, "active": True})

    def log_message(self, _format: str, *_args: object) -> None:
        return


def main() -> None:
    threading.Thread(target=increment_counters, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 9100), Handler).serve_forever()


if __name__ == "__main__":
    main()
