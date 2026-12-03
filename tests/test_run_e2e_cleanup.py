from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("failure", "expected_exit", "expected_message"),
    [
        ("compose_down", 42, "Compose cleanup failed"),
        ("network_rm", 43, "Owned network cleanup failed"),
    ],
)
def test_e2e_runner_fails_when_owned_cleanup_fails(
    tmp_path: Path,
    failure: str,
    expected_exit: int,
    expected_message: str,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        'printf "%s\\n" "$*" >> "$DOCKER_CALL_LOG"\n'
        'if [[ "$1" == compose ]]; then\n'
        '  if [[ " $* " == *" down "* && "${DOCKER_FAIL:-}" == compose_down ]]; then exit 42; fi\n'
        "  exit 0\n"
        "fi\n"
        'if [[ "$1" == network && "$2" == rm && "${DOCKER_FAIL:-}" == network_rm ]]; then\n'
        "  exit 43\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    docker_stub.chmod(0o755)

    call_log = tmp_path / "docker-calls.log"
    artifacts = tmp_path / "artifacts"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
            "DOCKER_CALL_LOG": str(call_log),
            "DOCKER_FAIL": failure,
            "INCIDENTLENS_E2E_PROJECT": "cleanup-regression",
            "INCIDENTLENS_E2E_NETWORK": "cleanup-regression-network",
            "INCIDENTLENS_E2E_SUBNET": "10.29.201.0/24",
            "INCIDENTLENS_E2E_ARTIFACTS_DIR": str(artifacts),
        }
    )

    result = subprocess.run(
        ["bash", "scripts/run-e2e.sh"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )

    assert result.returncode == expected_exit
    assert expected_message in result.stderr
    calls = call_log.read_text(encoding="utf-8")
    assert "compose" in calls and "down" in calls
    assert "network rm cleanup-regression-network-" in calls
