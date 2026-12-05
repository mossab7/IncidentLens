from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.mark.parametrize(
    ("failure", "expected_exit", "expected_message"),
    [
        ("compose_down", 42, "Compose cleanup failed"),
        ("network_inspect", 1, "CIDR inspection failed"),
    ],
)
def test_single_stack_runner_isolates_project_and_reports_owned_cleanup_failures(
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
        '  if [[ " $* " == *" up -d db embedding "* ]]; then\n'
        '    printf "%s\\n" "$COMPOSE_PROJECT_NAME" '
        '"$DEV_WORKSPACE_TOKENS" "$DEV_WORKSPACE_ROLE_TOKENS" '
        '"$E2E_SPEC_IDENTITIES" > "$PLAN_LOG"; fi\n'
        '  if [[ " $* " == *" down "* && "${DOCKER_FAIL:-}" == compose_down ]]; then exit 42; fi\n'
        "  exit 0\n"
        "fi\n"
        'if [[ "$1" == network && "$2" == inspect ]]; then\n'
        '  if [[ "${DOCKER_FAIL:-}" == network_inspect ]]; then exit 44; fi\n'
        '  printf "10.202.0.0/16\\n"\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    docker_stub.chmod(0o755)

    call_log = tmp_path / "docker-calls.log"
    plan_log = tmp_path / "workspace-plan.log"
    artifacts = tmp_path / "artifacts"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
            "DOCKER_CALL_LOG": str(call_log),
            "PLAN_LOG": str(plan_log),
            "DOCKER_FAIL": failure,
            "INCIDENTLENS_E2E_PROJECT": "single-stack-cleanup",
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
    assert "up -d db embedding" in calls
    assert "network inspect" in calls
    if failure != "network_inspect":
        assert "--abort-on-container-exit --exit-code-from e2e e2e" in calls
    assert " down --remove-orphans --volumes" in calls
    assert "network create" not in calls
    assert "network rm" not in calls
    project_name, token_pairs, role_pairs, identity_entries = plan_log.read_text(
        encoding="utf-8"
    ).splitlines()
    assert project_name.startswith("single-stack-cleanup-")
    project_suffix = project_name.removeprefix("single-stack-cleanup-")
    assert len(project_suffix.split("-")) == 2
    assert all(part.isdigit() for part in project_suffix.split("-"))
    tokens = [pair.split(":", maxsplit=1)[0] for pair in token_pairs.split(",")]
    slugs = [pair.split(":", maxsplit=1)[1] for pair in token_pairs.split(",")]
    role_entries = [pair.split(":", maxsplit=2) for pair in role_pairs.split(",")]
    identities = [entry.split("|") for entry in identity_entries.split(";")]
    assert len(tokens) == len(set(tokens)) == len(slugs) == len(set(slugs))
    assert all(len(entry) == 3 for entry in role_entries)
    role_tokens = [entry[0] for entry in role_entries]
    assert len(role_tokens) == len(set(role_tokens))
    role_identity_map = {entry[0]: (entry[1], entry[2]) for entry in role_entries}
    assert len(role_identity_map) == len(role_entries)
    assert len(identities) == len({entry[0] for entry in identities})
    assert all(len(entry) == 7 for entry in identities)
    assert len(role_entries) == len(identities) * 2
    for (
        _spec,
        owner_token,
        owner_slug,
        secondary_token,
        secondary_slug,
        viewer_token,
        responder_token,
    ) in identities:
        assert f"{owner_token}:{owner_slug}" in token_pairs
        assert f"{secondary_token}:{secondary_slug}" in token_pairs
        assert role_identity_map[viewer_token] == (owner_slug, "viewer")
        assert role_identity_map[responder_token] == (owner_slug, "responder")
        assert owner_token != secondary_token and owner_slug != secondary_slug
        assert len({owner_token, secondary_token, viewer_token, responder_token}) == 4
        assert len(owner_slug) <= 80 and len(secondary_slug) <= 80


def test_invalid_compose_assigned_cidr_fails_before_application_stack_start(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$*" >> "$DOCKER_CALL_LOG"\n'
        'if [[ "$1" == network && "$2" == inspect ]]; then printf "not-a-cidr\\n"; exit 0; fi\n'
        "exit 0\n",
        encoding="utf-8",
    )
    docker_stub.chmod(0o755)
    call_log = tmp_path / "docker-calls.log"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
            "DOCKER_CALL_LOG": str(call_log),
            "INCIDENTLENS_E2E_PROJECT": "single-stack-cidr",
            "INCIDENTLENS_E2E_ARTIFACTS_DIR": str(tmp_path / "artifacts"),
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
    assert result.returncode != 0
    assert "Invalid Compose-assigned E2E network CIDR" in result.stderr
    calls = call_log.read_text(encoding="utf-8")
    assert " up --build --abort-on-container-exit" not in calls
    assert " down --remove-orphans --volumes" in calls


def test_artifact_directory_inside_repository_is_rejected_before_docker(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        '#!/usr/bin/env bash\nprintf "called\\n" >> "$DOCKER_CALL_LOG"\nexit 99\n',
        encoding="utf-8",
    )
    docker_stub.chmod(0o755)
    rejected_path = repo / f".e2e-artifacts-{uuid4().hex}"
    if rejected_path.exists():
        pytest.fail(f"unique test sentinel path unexpectedly exists: {rejected_path}")
    rejected_path.mkdir()
    sentinel = rejected_path / "preserve.txt"
    sentinel.write_text("preserve this pre-existing artifact directory", encoding="utf-8")
    created_by_test = True
    docker_log = tmp_path / "docker-calls.log"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
            "DOCKER_CALL_LOG": str(docker_log),
            "INCIDENTLENS_E2E_PROJECT": "artifact-path",
            "INCIDENTLENS_E2E_ARTIFACTS_DIR": str(rejected_path),
        }
    )
    try:
        result = subprocess.run(
            ["bash", "scripts/run-e2e.sh"],
            cwd=repo,
            env=env,
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        assert result.returncode != 0
        assert "must be outside the repository" in result.stderr
        assert (
            sentinel.read_text(encoding="utf-8") == "preserve this pre-existing artifact directory"
        )
        assert not docker_log.exists()
    finally:
        if created_by_test and rejected_path.exists():
            shutil.rmtree(rejected_path)
