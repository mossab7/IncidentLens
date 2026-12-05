"""Real Docker Compose interpolation regressions for local/demo deployments."""

from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def test_demo_telemetry_outage_stops_and_checks_providers_before_e2e() -> None:
    script = (ROOT / "scripts/demo.sh").read_text(encoding="utf-8")
    stop = "run_compose --profile demo stop prometheus loki"
    check = "run_compose --profile demo ps --status running --services prometheus loki"
    outage_spec = "E2E_SPEC_FILE=/app/frontend/e2e/demo-outage.spec.ts"

    assert stop in script
    assert check in script
    assert (
        'die "Telemetry outage setup failed; providers are still running: $running_telemetry"'
        in script
    )
    assert script.index(stop) < script.index(check) < script.index(outage_spec)


def test_compose_wait_timeout_values_are_positive_integer_seconds() -> None:
    script = (ROOT / "scripts/demo.sh").read_text(encoding="utf-8")
    values = re.findall(r"--wait-timeout(?:=|\s+)([^\s]+)", script)

    assert values
    assert all(value.isdecimal() and int(value) > 0 for value in values)


def _compose_config(
    project: str,
    env_file: Path,
    compose_files: list[Path],
    *,
    profiles: tuple[str, ...] = (),
) -> dict[str, object]:
    command = ["docker", "compose", "-p", project, "--env-file", str(env_file)]
    for compose_file in compose_files:
        command.extend(("-f", str(compose_file)))
    for profile in profiles:
        command.extend(("--profile", profile))
    command.extend(("config", "--format", "json"))
    environment = os.environ.copy()
    for name in (
        "INCIDENTLENS_DB_PORT",
        "INCIDENTLENS_API_PORT",
        "INCIDENTLENS_FRONTEND_PORT",
        "VITE_API_BASE_URL",
        "SECURITY_MODE",
        "WORKSPACE_TOKENS",
        "WORKSPACE_ROLE_TOKENS",
        "DEV_WORKSPACE_TOKENS",
        "DEV_WORKSPACE_ROLE_TOKENS",
        "WEBHOOK_WORKSPACE_TOKENS",
        "DEMO_PROVIDER_CIDRS",
        "DEMO_DECISION_ENDPOINT_URL",
        "DEMO_DECISION_PROVIDER_MODE",
        "DEMO_DECISION_MODEL",
        "DEMO_INTERNAL_TOKEN",
        "DEMO_RUN_ID",
        "DEMO_WORKSPACE_SLUG",
        "DEMO_FRONTEND_ORIGIN",
        "DEMO_WORKSPACE_TOKEN",
        "DEMO_ALERTMANAGER_TOKEN",
        "INCIDENTLENS_E2E_ARTIFACTS_DIR",
        "INCIDENTLENS_HOST_UID",
        "INCIDENTLENS_HOST_GID",
    ):
        environment.pop(name, None)
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert isinstance(parsed, dict)
    return parsed


@pytest.mark.integration
def test_effective_compose_configs_bind_postgres_locally_and_gate_e2e_on_ready_api(
    tmp_path: Path,
) -> None:
    env_file = tmp_path / "compose.env"
    env_file.write_text(
        "\n".join(
            (
                "INCIDENTLENS_DB_PORT=15433",
                "INCIDENTLENS_API_PORT=18000",
                "INCIDENTLENS_FRONTEND_PORT=15173",
                "VITE_API_BASE_URL=http://127.0.0.1:18000",
                "DEMO_INTERNAL_TOKEN=compose-config-test-only-token",
                "DEMO_RUN_ID=0123456789abcdef0123456789abcdef",
                "DEMO_WORKSPACE_SLUG=demo",
                "DEMO_FRONTEND_ORIGIN=http://127.0.0.1:15173",
                "DEMO_WORKSPACE_TOKEN=compose-config-test-owner",
                "DEMO_ALERTMANAGER_TOKEN=compose-config-test-webhook",
                "DEMO_PROVIDER_CIDRS=127.0.0.1/32",
                f"INCIDENTLENS_E2E_ARTIFACTS_DIR={tmp_path / 'private-artifacts'}",
                f"INCIDENTLENS_HOST_UID={os.getuid()}",
                f"INCIDENTLENS_HOST_GID={os.getgid()}",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    project = "incidentlens-compose-contract-" + uuid.uuid4().hex[:10]

    base = _compose_config(project, env_file, [ROOT / "compose.yaml"])
    base_services = base["services"]
    assert isinstance(base_services, dict)
    database = base_services["db"]
    assert isinstance(database, dict)
    ports = database["ports"]
    assert isinstance(ports, list) and len(ports) == 1
    assert ports[0]["host_ip"] == "127.0.0.1"
    base_api = base_services["api"]
    assert isinstance(base_api, dict)
    base_api_environment = base_api["environment"]
    assert isinstance(base_api_environment, dict)
    assert "DEMO_FRONTEND_ORIGIN" not in base_api_environment

    demo = _compose_config(
        project + "-demo",
        env_file,
        [
            ROOT / "compose.yaml",
            ROOT / "compose.demo.yaml",
            ROOT / "compose.demo.e2e.yaml",
        ],
        profiles=("demo", "e2e"),
    )
    services = demo["services"]
    assert isinstance(services, dict)
    api = services["api"]
    assert isinstance(api, dict)
    api_environment = api["environment"]
    assert isinstance(api_environment, dict)
    assert api_environment["DEMO_FRONTEND_ORIGIN"] == "http://127.0.0.1:15173"
    healthcheck = api["healthcheck"]
    assert isinstance(healthcheck, dict)
    assert "/readyz" in " ".join(healthcheck["test"])

    e2e = services["e2e"]
    assert isinstance(e2e, dict)
    assert e2e["user"] == f"{os.getuid()}:{os.getgid()}"
    dependencies = e2e["depends_on"]
    assert isinstance(dependencies, dict)
    assert dependencies["api"]["condition"] == "service_healthy"
    environment = e2e["environment"]
    assert isinstance(environment, dict)
    assert environment["HOME"] == "/tmp"
    assert environment["PLAYWRIGHT_OUTPUT_DIR"] == "/artifacts/playwright"
    assert environment["PLAYWRIGHT_JSON_OUTPUT_FILE"] == "/artifacts/results.json"
    volumes = e2e["volumes"]
    assert isinstance(volumes, list)
    artifact_mounts = [
        volume
        for volume in volumes
        if isinstance(volume, dict) and volume.get("target") == "/artifacts"
    ]
    assert len(artifact_mounts) == 1
    artifact_mount = artifact_mounts[0]
    assert artifact_mount["type"] == "bind"
    assert artifact_mount["source"] == str(tmp_path / "private-artifacts")
    assert artifact_mount["target"] == "/artifacts"

    host_browser = _compose_config(
        project + "-host-browser",
        env_file,
        [
            ROOT / "compose.yaml",
            ROOT / "compose.demo.yaml",
            ROOT / "compose.demo.host-e2e.yaml",
        ],
        profiles=("demo", "e2e"),
    )
    host_services = host_browser["services"]
    assert isinstance(host_services, dict)
    frontend = host_services["frontend"]
    assert isinstance(frontend, dict)
    frontend_environment = frontend["environment"]
    assert isinstance(frontend_environment, dict)
    assert frontend_environment["VITE_API_BASE_URL"] == "http://127.0.0.1:18000"
    frontend_ports = frontend["ports"]
    assert isinstance(frontend_ports, list) and len(frontend_ports) == 1
    assert frontend_ports[0]["host_ip"] == "127.0.0.1"
    assert frontend_ports[0]["published"] == "15173"
    api = host_services["api"]
    assert isinstance(api, dict)
    api_ports = api["ports"]
    assert isinstance(api_ports, list) and len(api_ports) == 1
    assert api_ports[0]["host_ip"] == "127.0.0.1"
    assert api_ports[0]["published"] == "18000"
    browser = host_services["e2e"]
    assert isinstance(browser, dict)
    assert browser["network_mode"] == "host"
