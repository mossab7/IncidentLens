"""HTTP contract tests for the deterministic local instrumented workload."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import threading
import time
from pathlib import Path
from types import ModuleType

import httpx
import pytest


def load_workload(monkeypatch: pytest.MonkeyPatch, state_path: Path) -> ModuleType:
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]))
    monkeypatch.setenv("DEMO_INTERNAL_TOKEN", "test-only-demo-internal-token-1234567890")
    monkeypatch.setenv("DEMO_RUN_ID", "b" * 32)
    monkeypatch.setenv("DEMO_STATE_PATH", str(state_path))
    monkeypatch.setenv("LOKI_PUSH_URL", "http://127.0.0.1:9/loki/api/v1/push")
    path = Path(__file__).parents[1] / "demo/workload.py"
    spec = importlib.util.spec_from_file_location("incidentlens_demo_workload_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.anyio
async def test_workload_activation_is_idempotent_and_serializes_concurrent_seeds(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    module = load_workload(monkeypatch, tmp_path / "workload-state.json")
    published: list[tuple[str, str, str]] = []

    def fake_push(service: str, scenario_id: str, message: str) -> None:
        time.sleep(0.03)
        published.append((service, scenario_id, message))

    module.push_log = fake_push
    from http.server import ThreadingHTTPServer

    http_server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=http_server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{http_server.server_port}"
    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=3) as client:

            async def activate() -> int:
                response = await client.post(
                    "/activate",
                    headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                    json={"scenario_id": "checkout-5xx"},
                )
                return response.status_code

            statuses = await asyncio.gather(*(activate() for _ in range(8)))
            metrics = await client.get("/metrics")
            unauthorized = await client.post("/reset", json={})
            reset = await client.post(
                "/reset",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                json={},
            )
            metrics_after_reset = await client.get("/metrics")
    finally:
        http_server.shutdown()
        http_server.server_close()
        thread.join(timeout=2)

    assert statuses == [202] * 8
    assert len(published) == 1
    assert metrics.status_code == 200
    assert 'http_requests_total{service="checkout-api",scenario="checkout-5xx"} 1' in metrics.text
    assert unauthorized.status_code == 401
    assert reset.status_code == 200
    assert "http_requests_total{" not in metrics_after_reset.text


@pytest.mark.anyio
async def test_workload_rejects_bad_requests_and_recovers_from_loki_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    module = load_workload(monkeypatch, tmp_path / "workload-state.json")

    def unavailable(_service: str, _scenario_id: str, _message: str) -> None:
        raise RuntimeError("local Loki is unavailable")

    module.push_log = unavailable
    from http.server import ThreadingHTTPServer

    http_server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=http_server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{http_server.server_port}"
    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=3) as client:
            malformed = await client.post(
                "/activate",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                content=b"{",
            )
            unknown = await client.post(
                "/activate",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                json={"scenario_id": "not-in-catalog"},
            )
            unavailable_response = await client.post(
                "/activate",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                json={"scenario_id": "checkout-5xx"},
            )
            metrics = await client.get("/metrics")
    finally:
        http_server.shutdown()
        http_server.server_close()
        thread.join(timeout=2)

    assert malformed.status_code == 400
    assert unknown.status_code == 404
    assert unavailable_response.status_code == 503
    assert "http_requests_total{" not in metrics.text
    assert module.PUBLISHED == set()
    assert module.ACTIVE == {}


@pytest.mark.anyio
async def test_loki_acceptance_before_state_write_failure_can_repeat_on_retry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    module = load_workload(monkeypatch, tmp_path / "workload-state.json")
    published: list[tuple[str, str, str]] = []
    module.push_log = lambda service, scenario_id, message: published.append(
        (service, scenario_id, message)
    )
    persist = module.persist_published
    fail_once = True

    def fail_local_state_write_once(entries: set[tuple[str, str, int, str]]) -> None:
        nonlocal fail_once
        if fail_once:
            fail_once = False
            raise OSError("injected local state persistence failure")
        persist(entries)

    module.persist_published = fail_local_state_write_once
    from http.server import ThreadingHTTPServer

    http_server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=http_server.serve_forever, daemon=True)
    thread.start()
    try:
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{http_server.server_port}", timeout=3
        ) as client:
            headers = {"X-Demo-Token": "test-only-demo-internal-token-1234567890"}
            failed = await client.post(
                "/activate", headers=headers, json={"scenario_id": "checkout-5xx"}
            )
            retry = await client.post(
                "/activate", headers=headers, json={"scenario_id": "checkout-5xx"}
            )
    finally:
        http_server.shutdown()
        http_server.server_close()
        thread.join(timeout=2)

    assert failed.status_code == 503
    assert retry.status_code == 202
    assert len(published) == 2
    assert module.seed_identity(module.SCENARIOS["checkout-5xx"]) in module.PUBLISHED


@pytest.mark.anyio
async def test_duplicate_seed_after_workload_restart_emits_one_log_until_reset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    state_path = tmp_path / "persistent" / "state.json"
    published: list[tuple[str, str, str]] = []

    def push(service: str, scenario_id: str, message: str) -> None:
        published.append((service, scenario_id, message))

    from http.server import ThreadingHTTPServer

    async def activate(module: ModuleType, *, reset: bool = False) -> tuple[int, str]:
        server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{server.server_port}", timeout=3
            ) as client:
                if reset:
                    response = await client.post(
                        "/reset",
                        headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                        json={},
                    )
                else:
                    response = await client.post(
                        "/activate",
                        headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                        json={"scenario_id": "checkout-5xx"},
                    )
                return response.status_code, response.text
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    first_process = load_workload(monkeypatch, state_path)
    first_process.push_log = push
    assert (await activate(first_process))[0] == 202
    assert state_path.exists()

    restarted_process = load_workload(monkeypatch, state_path)
    restarted_process.push_log = push
    assert len(restarted_process.PUBLISHED) == 1
    assert next(iter(restarted_process.PUBLISHED))[:3] == (
        "b" * 32,
        "checkout-5xx",
        1,
    )
    assert (await activate(restarted_process))[0] == 202
    assert len(published) == 1

    assert (await activate(restarted_process, reset=True))[0] == 200
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "schema_version": 2,
        "published": [],
    }
    assert restarted_process.PUBLISHED == set()
    assert (await activate(restarted_process))[0] == 202
    assert len(published) == 2


@pytest.mark.anyio
async def test_changed_seed_version_and_inputs_republish_under_same_run_id(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    state_path = tmp_path / "versioned-state.json"
    published: list[str] = []
    module = load_workload(monkeypatch, state_path)
    module.push_log = lambda _service, _scenario_id, message: published.append(message)

    from http.server import ThreadingHTTPServer

    server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{server.server_port}") as client:
            headers = {"X-Demo-Token": "test-only-demo-internal-token-1234567890"}
            first = await client.post(
                "/activate", headers=headers, json={"scenario_id": "checkout-5xx"}
            )
            assert first.status_code == 202
            scenario = module.SCENARIOS["checkout-5xx"]
            scenario["seed"]["version"] += 1
            scenario["inputs"]["log_line"] = "changed seed version log line"
            scenario["seed"]["emits_log"] = "changed seed version log line"
            changed = await client.post(
                "/activate", headers=headers, json={"scenario_id": "checkout-5xx"}
            )
            assert changed.status_code == 202
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["schema_version"] == 2
    assert len(state["published"]) == 2
    assert {record["seed_version"] for record in state["published"]} == {1, 2}
    assert len({record["seed_digest"] for record in state["published"]}) == 2
    assert len(published) == 2


@pytest.mark.anyio
async def test_schema_v1_state_migrates_and_reseeds_once_for_current_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    state_path = tmp_path / "legacy" / "state.json"
    state_path.parent.mkdir()
    state_path.write_text(
        json.dumps({"schema_version": 1, "published": ["b" * 32 + ":checkout-5xx"]}),
        encoding="utf-8",
    )
    module = load_workload(monkeypatch, state_path)
    migrated = json.loads(state_path.read_text(encoding="utf-8"))
    assert migrated["schema_version"] == 2
    assert migrated["published"] == [
        {
            "run_id": "b" * 32,
            "scenario_id": "checkout-5xx",
            "seed_version": 0,
            "seed_digest": "legacy",
        }
    ]
    published: list[str] = []
    module.push_log = lambda _service, _scenario_id, message: published.append(message)

    from http.server import ThreadingHTTPServer

    server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{server.server_port}") as client:
            response = await client.post(
                "/activate",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                json={"scenario_id": "checkout-5xx"},
            )
            assert response.status_code == 202
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    after_seed = json.loads(state_path.read_text(encoding="utf-8"))
    assert len(after_seed["published"]) == 2
    assert {record["seed_version"] for record in after_seed["published"]} == {0, 1}
    assert len(published) == 1

    restarted_process = load_workload(monkeypatch, state_path)
    restarted_process.push_log = lambda _service, _scenario_id, message: published.append(message)
    assert len(restarted_process.PUBLISHED) == 2
    assert restarted_process.seed_identity(restarted_process.SCENARIOS["checkout-5xx"]) in (
        restarted_process.PUBLISHED
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), restarted_process.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{server.server_port}") as client:
            response = await client.post(
                "/activate",
                headers={"X-Demo-Token": "test-only-demo-internal-token-1234567890"},
                json={"scenario_id": "checkout-5xx"},
            )
            assert response.status_code == 202
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert len(published) == 1


@pytest.mark.parametrize("schema_version", [1, 2])
def test_exact_integer_schema_versions_are_supported(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    schema_version: int,
) -> None:
    state_path = tmp_path / f"schema-v{schema_version}.json"
    entries: list[object] = ["b" * 32 + ":checkout-5xx"] if schema_version == 1 else []
    original = json.dumps({"schema_version": schema_version, "published": entries})
    state_path.write_text(original, encoding="utf-8")

    module = load_workload(monkeypatch, state_path)

    if schema_version == 1:
        assert module.PUBLISHED == {("b" * 32, "checkout-5xx", 0, "legacy")}
        assert json.loads(state_path.read_text(encoding="utf-8")) == {
            "schema_version": 2,
            "published": [
                {
                    "run_id": "b" * 32,
                    "scenario_id": "checkout-5xx",
                    "seed_version": 0,
                    "seed_digest": "legacy",
                }
            ],
        }
    else:
        assert module.PUBLISHED == set()
        assert state_path.read_text(encoding="utf-8") == original


@pytest.mark.parametrize("schema_version", [True, False, 1.0, 2.0])
def test_non_integer_schema_versions_fail_closed_without_rewriting_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    schema_version: bool | float,
) -> None:
    state_path = tmp_path / "malformed-version.json"
    original = json.dumps({"schema_version": schema_version, "published": []})
    state_path.write_text(original, encoding="utf-8")

    with pytest.raises(RuntimeError, match="unsupported format"):
        load_workload(monkeypatch, state_path)

    assert state_path.read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    "state",
    [
        {"published": []},
        {"schema_version": None, "published": []},
    ],
    ids=["missing", "null"],
)
def test_missing_or_null_schema_version_fails_closed_without_rewriting_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    state: dict[str, object],
) -> None:
    state_path = tmp_path / "missing-version.json"
    original = json.dumps(state)
    state_path.write_text(original, encoding="utf-8")

    with pytest.raises(RuntimeError, match="unsupported format"):
        load_workload(monkeypatch, state_path)

    assert state_path.read_text(encoding="utf-8") == original


def test_unknown_or_malformed_persisted_seed_state_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    state_path = tmp_path / "bad-state.json"
    unknown_version = json.dumps({"schema_version": 99, "published": []})
    state_path.write_text(unknown_version, encoding="utf-8")
    with pytest.raises(RuntimeError, match="unsupported format"):
        load_workload(monkeypatch, state_path)
    assert state_path.read_text(encoding="utf-8") == unknown_version

    state_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "published": [
                    {
                        "run_id": "b" * 32,
                        "scenario_id": "checkout-5xx",
                        "seed_version": 1,
                        "seed_digest": "bad",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="invalid seed record"):
        load_workload(monkeypatch, state_path)
