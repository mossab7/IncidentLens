"""Structural and behavioral contract checks for the seven demo scenarios."""

from __future__ import annotations

import copy
import importlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
MANIFEST_PATH = ROOT / "demo/scenarios.json"

manifest_module = importlib.import_module("demo_manifest")
ManifestError = manifest_module.ManifestError
load_manifest = manifest_module.load_manifest
validate_manifest = manifest_module.validate_manifest


def test_manifest_has_seven_unique_complete_scenario_contracts() -> None:
    manifest = load_manifest(MANIFEST_PATH)
    scenarios = manifest["scenarios"]

    assert len(scenarios) == 7
    assert len({scenario["id"] for scenario in scenarios}) == 7
    assert all(scenario["seed"]["scenario_id"] == scenario["id"] for scenario in scenarios)
    assert all(scenario["seed"]["version"] >= 1 for scenario in scenarios)
    assert all(
        scenario["expected_logs"]["contains"] == scenario["inputs"]["log_line"]
        for scenario in scenarios
    )
    assert all(
        scenario["expected_investigation"]["finding_status"] == "inconclusive"
        for scenario in scenarios
    )
    assert all(
        scenario["seed"]["expected_event"]["incident_created"] is True
        and scenario["seed"]["expected_event"]["status_code"] == 202
        for scenario in scenarios
    )
    assert all(
        scenario["reset"]["authorization"] == "configured demo workspace owner bearer token"
        and scenario["reset"]["idempotent"] is True
        for scenario in scenarios
    )
    assert manifest["seed_semantics"]["activation_endpoint"] == "/activate"
    assert manifest["reset_semantics"]["api_endpoint"] == "/api/v1/demo/reset"

    run_id = "a" * manifest_module.DEMO_RUN_ID_LENGTH
    fingerprints = [
        scenario["expected_alert"]["fingerprint_template"].format(
            run_id=run_id, scenario_id=scenario["id"]
        )
        for scenario in scenarios
    ]
    assert len(set(fingerprints)) == 7
    assert all(len(fingerprint) <= 64 for fingerprint in fingerprints)


def test_manifest_scenario_id_fingerprint_boundary() -> None:
    assert manifest_module.MAX_SCENARIO_ID_CHARS == 26

    def set_scenario_id(manifest: dict[str, Any], scenario_id: str) -> None:
        scenario = manifest["scenarios"][0]
        scenario["id"] = scenario_id
        scenario["seed"]["scenario_id"] = scenario_id
        scenario["expected_metrics"]["labels"]["scenario"] = scenario_id
        scenario["expected_logs"]["labels"]["scenario"] = scenario_id
        scenario["expected_alert"]["labels"]["scenario"] = scenario_id
        scenario["expected_incident"]["labels"]["scenario"] = scenario_id

    boundary = copy.deepcopy(load_manifest(MANIFEST_PATH))
    boundary_id = "a" * manifest_module.MAX_SCENARIO_ID_CHARS
    set_scenario_id(boundary, boundary_id)
    validate_manifest(boundary)
    boundary_fingerprint = manifest_module.FINGERPRINT_TEMPLATE.format(
        run_id="b" * manifest_module.DEMO_RUN_ID_LENGTH,
        scenario_id=boundary_id,
    )
    assert len(boundary_fingerprint) == 64

    over_boundary = copy.deepcopy(load_manifest(MANIFEST_PATH))
    set_scenario_id(over_boundary, boundary_id + "a")
    with pytest.raises(ManifestError, match="id is invalid"):
        validate_manifest(over_boundary)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data["scenarios"].pop(), "exactly 7"),
        (
            lambda data: data.update(schema_version=99),
            "schema_version must be integer 1",
        ),
        (
            lambda data: data.update(schema_version=True),
            "schema_version must be integer 1",
        ),
        (
            lambda data: data["scenarios"][1].update(id=data["scenarios"][0]["id"]),
            "duplicate scenario id",
        ),
        (
            lambda data: data["scenarios"][0].update(id="a" * 65),
            "id is invalid",
        ),
        (
            lambda data: data["scenarios"][0].update(service='checkout"api'),
            "service is invalid",
        ),
        (
            lambda data: data["scenarios"][0]["inputs"].update(log_line="x" * 513),
            "at most 512 characters",
        ),
        (lambda data: data["scenarios"][0].pop("expected_alert"), "expected_alert is required"),
        (
            lambda data: data["scenarios"][0]["seed"].update(version=True),
            "version must be a positive integer",
        ),
        (
            lambda data: data["scenarios"][0]["seed"].pop("expected_event"),
            "expected_event is required",
        ),
        (
            lambda data: data["scenarios"][0]["expected_logs"].pop("contains"),
            "contains is required",
        ),
        (
            lambda data: data["scenarios"][0]["inputs"].update(counter_increment_per_second="fast"),
            "must be positive",
        ),
        (
            lambda data: data["scenarios"][0]["reset"].update(
                data_cleared=["bounded item"] * (manifest_module.MAX_RESET_ITEMS + 1)
            ),
            "may contain at most 16 items",
        ),
        (
            lambda data: data["scenarios"][0]["reset"].update(data_cleared=["x" * 161]),
            "exceeds 160 characters",
        ),
        (
            lambda data: data["scenarios"][0]["expected_incident"].update(status="resolved"),
            "expected_incident must match",
        ),
        (lambda data: data["scenarios"][0]["reset"].pop("preserves"), "preserves is required"),
        (
            lambda data: data["scenarios"][0]["reset"].update(authorization="any workspace"),
            "authorization is invalid",
        ),
    ],
)
def test_manifest_rejects_malformed_or_missing_contract_fields(
    mutate: Callable[[dict[str, Any]], object],
    message: str,
) -> None:
    manifest = copy.deepcopy(load_manifest(MANIFEST_PATH))
    mutate(manifest)

    with pytest.raises(ManifestError, match=message):
        validate_manifest(manifest)


def test_both_demo_images_copy_manifest_validator_and_scenario_data() -> None:
    compose = (ROOT / "compose.demo.yaml").read_text(encoding="utf-8")
    workload_dockerfile = (ROOT / "demo/Dockerfile").read_text(encoding="utf-8")
    seeder_dockerfile = (ROOT / "demo/seed.Dockerfile").read_text(encoding="utf-8")

    assert "context: ." in compose
    assert "dockerfile: demo/Dockerfile" in compose
    assert "dockerfile: demo/seed.Dockerfile" in compose
    assert "demo_manifest.py" in workload_dockerfile
    assert "demo/scenarios.json" in workload_dockerfile
    assert "demo_manifest.py" in seeder_dockerfile
    assert "demo/scenarios.json" in seeder_dockerfile


def test_demo_outage_clients_use_fingerprints_within_database_limit() -> None:
    telemetry_outage = (ROOT / "frontend/e2e/demo-outage.spec.ts").read_text(encoding="utf-8")
    model_outage = (ROOT / "frontend/e2e/demo-model-outage.spec.ts").read_text(encoding="utf-8")
    assert "demo-${runId}-provider-outage" in telemetry_outage
    assert "demo-${runId}-decision-provider-outage" in model_outage

    run_id = "a" * manifest_module.DEMO_RUN_ID_LENGTH
    outage_fingerprints = [
        f"demo-{run_id}-provider-outage",
        f"demo-{run_id}-decision-provider-outage",
    ]
    assert all(len(fingerprint) <= 64 for fingerprint in outage_fingerprints)


def test_manifest_reader_rejects_files_over_the_byte_limit(tmp_path: Path) -> None:
    path = tmp_path / "oversized.json"
    path.write_bytes(b" " * (manifest_module.MAX_MANIFEST_BYTES + 1))

    with pytest.raises(ManifestError, match="exceeds 262144 bytes"):
        load_manifest(path)
