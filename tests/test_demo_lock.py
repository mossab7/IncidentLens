"""The documented seed and reset commands serialize per demo Compose project."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path


def test_scenario_waits_for_entire_reset_sequence(tmp_path: Path) -> None:
    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    project = "incidentlens-demo-lock-test"
    (state / "current").write_text(project, encoding="utf-8")
    (state / f"{project}.env").write_text("DEMO_INTERNAL_TOKEN=test\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    events = tmp_path / "events.log"
    fake_docker = bin_dir / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env python3
import os
import sys
import time

args = sys.argv[1:]
if "run" in args:
    command = next((part.split("=", 1)[1] for part in args if part.startswith("DEMO_COMMAND=")), "")
    label = "seed" if command == "seed" else "reset"
elif "rm" in args and "loki" in args:
    label = "loki-rm"
elif "up" in args and "loki" in args:
    label = "loki-up"
else:
    raise SystemExit("unexpected fake docker invocation: " + repr(args))
with open(os.environ["DEMO_EVENTS"], "a", encoding="utf-8") as stream:
    stream.write(label + ":start\\n")
    stream.flush()
time.sleep(0.12)
with open(os.environ["DEMO_EVENTS"], "a", encoding="utf-8") as stream:
    stream.write(label + ":end\\n")
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DEMO_EVENTS"] = str(events)
    env.pop("INCIDENTLENS_DEMO_LOCK_HELD", None)

    reset = subprocess.Popen([str(repo / "scripts/demo.sh"), "reset"], env=env)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if events.exists() and "reset:start" in events.read_text(encoding="utf-8"):
            break
        time.sleep(0.01)
    else:
        reset.kill()
        raise AssertionError("reset command did not enter its locked Compose sequence")

    scenario = subprocess.Popen(
        [str(repo / "scripts/demo.sh"), "scenario", "checkout-5xx"], env=env
    )
    assert reset.wait(timeout=5) == 0
    assert scenario.wait(timeout=5) == 0

    assert events.read_text(encoding="utf-8").splitlines() == [
        "reset:start",
        "reset:end",
        "loki-rm:start",
        "loki-rm:end",
        "loki-up:start",
        "loki-up:end",
        "seed:start",
        "seed:end",
    ]


def test_concurrent_up_registers_one_project_and_refuses_the_second(
    tmp_path: Path,
) -> None:
    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    events = tmp_path / "up-events.log"
    fake_docker = bin_dir / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env python3
import json
import os
import sys
import time

args = sys.argv[1:]
if args[:2] == ["network", "inspect"]:
    project = args[2].removesuffix("_default")
    print(json.dumps([{
        "Name": project + "_default",
        "Labels": {"com.docker.compose.project": project, "com.docker.compose.network": "default"},
        "IPAM": {"Config": [{"Subnet": "172.29.0.0/16"}]},
    }]))
    raise SystemExit(0)
if args[0] != "compose":
    raise SystemExit("unexpected docker command: " + repr(args))
project = args[args.index("-p") + 1]
if "up" in args:
    with open(os.environ["DEMO_EVENTS"], "a", encoding="utf-8") as stream:
        stream.write("up:" + project + "\\n")
        stream.flush()
    time.sleep(0.3)
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DEMO_EVENTS"] = str(events)
    env.pop("INCIDENTLENS_DEMO_MANAGER_LOCK_HELD", None)

    first = subprocess.Popen([str(repo / "scripts/demo.sh"), "up"], env=env)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if events.exists() and events.read_text(encoding="utf-8").strip():
            break
        time.sleep(0.01)
    else:
        first.kill()
        raise AssertionError("first up command did not enter its Compose startup")

    second = subprocess.Popen([str(repo / "scripts/demo.sh"), "up"], env=env)
    assert first.wait(timeout=8) == 0
    assert second.wait(timeout=8) == 2

    projects = [line.split(":", 1)[1] for line in events.read_text(encoding="utf-8").splitlines()]
    assert len(projects) == 2
    assert len(set(projects)) == 1
    registered = (state / "current").read_text(encoding="utf-8").strip()
    assert registered == projects[0]
    assert (state / f"{registered}.env").is_file()


def test_up_refuses_a_previously_registered_project(tmp_path: Path) -> None:
    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    project = "incidentlens-demo-preserved"
    (state / "current").write_text(project, encoding="utf-8")
    (state / f"{project}.env").write_text("DEMO_INTERNAL_TOKEN=test\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "docker-called"
    docker = bin_dir / "docker"
    docker.write_text(
        '#!/bin/sh\nprintf called > "$DOCKER_MARKER"\n',
        encoding="utf-8",
    )
    docker.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DOCKER_MARKER"] = str(marker)

    result = subprocess.run([str(repo / "scripts/demo.sh"), "up"], env=env, check=False)
    assert result.returncode == 2
    assert not marker.exists()
    assert (state / "current").read_text(encoding="utf-8").strip() == project


def test_concurrent_down_rechecks_current_after_manager_lock(tmp_path: Path) -> None:
    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    project = "incidentlens-demo-down-test"
    (state / "current").write_text(project, encoding="utf-8")
    (state / f"{project}.env").write_text("DEMO_INTERNAL_TOKEN=test\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    events = tmp_path / "down-events.log"
    docker = bin_dir / "docker"
    docker.write_text(
        """#!/usr/bin/env python3
import os
import sys
import time
args = sys.argv[1:]
if "down" not in args:
    raise SystemExit("unexpected fake docker command: " + repr(args))
with open(os.environ["DEMO_EVENTS"], "a", encoding="utf-8") as stream:
    stream.write("down:start\\n")
    stream.flush()
time.sleep(0.3)
with open(os.environ["DEMO_EVENTS"], "a", encoding="utf-8") as stream:
    stream.write("down:end\\n")
""",
        encoding="utf-8",
    )
    docker.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DEMO_EVENTS"] = str(events)
    env.pop("INCIDENTLENS_DEMO_MANAGER_LOCK_HELD", None)

    first = subprocess.Popen([str(repo / "scripts/demo.sh"), "down"], env=env)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if events.exists() and "down:start" in events.read_text(encoding="utf-8"):
            break
        time.sleep(0.01)
    else:
        first.kill()
        raise AssertionError("first down command did not enter Compose cleanup")

    second = subprocess.Popen([str(repo / "scripts/demo.sh"), "down"], env=env)
    assert first.wait(timeout=5) == 0
    assert second.wait(timeout=5) == 2
    assert events.read_text(encoding="utf-8").splitlines() == ["down:start", "down:end"]
    assert not (state / "current").exists()


def test_up_ignores_ambient_demo_network_and_provider_overrides(tmp_path: Path) -> None:
    import json

    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    capture = tmp_path / "compose-capture.jsonl"
    fake_docker = bin_dir / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env python3
import json
import os
import sys
args = sys.argv[1:]
if args[:2] == ["network", "inspect"]:
    project = args[2].removesuffix("_default")
    print(json.dumps([{
        "Name": project + "_default",
        "Labels": {"com.docker.compose.project": project, "com.docker.compose.network": "default"},
        "IPAM": {"Config": [{"Subnet": "172.29.0.0/16"}]},
    }]))
elif args[0] == "compose":
    env_file = args[args.index("--env-file") + 1]
    capture = os.environ["DEMO_CAPTURE"]
    record = {
        "variables": {
            key: os.environ.get(key)
            for key in (
                "DEMO_PROVIDER_CIDRS",
                "DEMO_DECISION_ENDPOINT_URL",
                "DEMO_DECISION_PROVIDER_MODE",
                "DEMO_DECISION_MODEL",
                "SECURITY_MODE",
                "INCIDENTLENS_API_PORT",
                "VITE_API_BASE_URL",
                "INCIDENTLENS_E2E_ARTIFACTS_DIR",
            )
        },
        "env_file": open(env_file, encoding="utf-8").read(),
    }
    with open(capture, "a", encoding="utf-8") as output:
        output.write(json.dumps(record) + "\\n")
else:
    raise SystemExit("unexpected fake Docker invocation: " + repr(args))
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DEMO_CAPTURE"] = str(capture)
    env["DEMO_PROVIDER_CIDRS"] = "0.0.0.0/0"
    env["DEMO_DECISION_ENDPOINT_URL"] = "https://attacker.invalid/v1"
    env["DEMO_DECISION_PROVIDER_MODE"] = "openai_compatible"
    env["DEMO_DECISION_MODEL"] = "attacker-selected-model"
    env["SECURITY_MODE"] = "production"
    env["INCIDENTLENS_API_PORT"] = "1"
    env["VITE_API_BASE_URL"] = "https://attacker.invalid"

    result = subprocess.run(
        [str(repo / "scripts/demo.sh"), "up"],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    records = [json.loads(line) for line in capture.read_text(encoding="utf-8").splitlines()]
    effective = records[-1]
    assert all(value is None for value in effective["variables"].values())
    assert "DEMO_PROVIDER_CIDRS=172.29.0.0/16" in effective["env_file"]
    assert "DEMO_DECISION_ENDPOINT_URL=" not in effective["env_file"]
    assert "DEMO_DECISION_PROVIDER_MODE=" not in effective["env_file"]


def test_test_mode_preserves_cleanup_metadata_when_compose_down_fails(tmp_path: Path) -> None:
    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_docker = bin_dir / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env python3
import json
import sys
args = sys.argv[1:]
if args[:2] == ["network", "inspect"]:
    project = args[2].removesuffix("_default")
    print(json.dumps([{
        "Name": project + "_default",
        "Labels": {"com.docker.compose.project": project, "com.docker.compose.network": "default"},
        "IPAM": {"Config": [{"Subnet": "172.29.0.0/16"}]},
    }]))
elif args[0] == "compose" and "down" in args:
    raise SystemExit(23)
elif args[0] == "compose":
    raise SystemExit(0)
else:
    raise SystemExit("unexpected fake Docker invocation: " + repr(args))
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)

    result = subprocess.run(
        [str(repo / "scripts/demo.sh"), "test"],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 23, result.stderr
    markers = list(state.glob("*.cleanup-pending"))
    assert len(markers) == 1
    marker = markers[0].read_text(encoding="utf-8")
    project = markers[0].name.removesuffix(".cleanup-pending")
    assert f"project={project}" in marker
    assert f"env_file={state / (project + '.env')}" in marker
    assert "cleanup_exit_code=23" in marker
    assert "--profile demo --profile e2e down --remove-orphans --volumes" in marker
    assert (state / f"{project}.env").is_file()
    assert (state / f"{project}-network.json").is_file()
    assert str(markers[0]) in result.stderr
    assert (state / f"{project}.cleanup.log").is_file()


def test_up_failure_retains_metadata_until_explicit_down_succeeds(tmp_path: Path) -> None:
    import json

    repo = Path(__file__).parents[1]
    state = tmp_path / "state"
    state.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "compose-calls.json"
    fake_docker = bin_dir / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env python3
import json
import os
import sys
args = sys.argv[1:]
if args[:2] == ["network", "inspect"]:
    project = args[2].removesuffix("_default")
    print(json.dumps([{
        "Name": project + "_default",
        "Labels": {"com.docker.compose.project": project, "com.docker.compose.network": "default"},
        "IPAM": {"Config": [{"Subnet": "172.29.0.0/16"}]},
    }]))
elif args[0] == "compose":
    path = os.environ["DEMO_CALLS"]
    try:
        state = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        state = {"up": 0, "down": 0, "down_commands": []}
    if "up" in args:
        state["up"] += 1
        result = 7 if state["up"] == 2 else 0
    elif "down" in args:
        state["down"] += 1
        state["down_commands"].append(args)
        result = 23 if state["down"] == 1 else 0
    else:
        raise SystemExit("unexpected Compose command: " + repr(args))
    with open(path, "w", encoding="utf-8") as output:
        json.dump(state, output)
    raise SystemExit(result)
else:
    raise SystemExit("unexpected fake Docker invocation: " + repr(args))
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["INCIDENTLENS_DEMO_STATE_DIR"] = str(state)
    env["DEMO_CALLS"] = str(calls)

    failed_up = subprocess.run(
        [str(repo / "scripts/demo.sh"), "up"],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert failed_up.returncode == 7
    assert "cleanup failed" in failed_up.stderr.lower()
    project = (state / "current").read_text(encoding="utf-8").strip()
    env_file = state / f"{project}.env"
    network_file = state / f"{project}-network.json"
    marker = state / f"{project}.cleanup-pending"
    log = state / f"{project}.cleanup.log"
    assert env_file.is_file()
    assert network_file.is_file()
    assert marker.is_file()
    assert log.is_file()
    marker_text = marker.read_text(encoding="utf-8")
    assert "cleanup_exit_code=23" in marker_text
    assert "--profile demo down --remove-orphans --volumes" in marker_text

    recovered = subprocess.run(
        [str(repo / "scripts/demo.sh"), "down"],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert recovered.returncode == 0, recovered.stderr
    assert not (state / "current").exists()
    assert not env_file.exists()
    assert not network_file.exists()
    assert not marker.exists()
    assert not log.exists()
    call_state = json.loads(calls.read_text(encoding="utf-8"))
    assert call_state["up"] == call_state["down"] == 2
    for down_command in call_state["down_commands"]:
        profile_indices = [
            index for index, argument in enumerate(down_command[:-1]) if argument == "--profile"
        ]
        assert len(profile_indices) == 1
        assert down_command[profile_indices[0] + 1] == "demo"
