import os
import re
import sys

import pytest

from nlp_agents.sandbox import (
    DEFAULT_DOCKER_IMAGE,
    TRUNCATION_MARKER,
    DockerSandbox,
    SandboxError,
    _ProcessOutcome,
    docker_pull_command,
)
from nlp_agents.workspace import Workspace


def make_workspace(tmp_path, agent_id="agent-a"):
    return Workspace(tmp_path / "runs", agent_id)


def test_command_is_isolated_and_mounts_only_the_agent_workspace(tmp_path):
    workspace = make_workspace(tmp_path)
    other = make_workspace(tmp_path, "agent-b")
    other.write_text("other.txt", "must not be mounted")
    sandbox = DockerSandbox(workspace)

    command = sandbox.build_command("nlp-sandbox-test")

    assert command[0] == "docker"
    assert command[1] == "run"
    assert "--pull=never" in command
    assert "--rm" in command
    assert "--interactive" in command
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--security-opt") + 1] == "no-new-privileges"
    assert command[command.index("--read-only")] == "--read-only"
    assert command[command.index("--memory") + 1] == "128m"
    assert command[command.index("--memory-swap") + 1] == "128m"
    assert command[command.index("--pids-limit") + 1] == "64"
    assert command[command.index("--tmpfs") + 1].startswith("/tmp:rw,noexec,nosuid")
    assert command[command.index("--workdir") + 1] == "/workspace"
    assert command[-3:] == ["python", DEFAULT_DOCKER_IMAGE, "-"]

    user = command[command.index("--user") + 1]
    assert user != "0:0"
    assert re.fullmatch(r"\d+:\d+", user)

    mounts = [command[index + 1] for index, item in enumerate(command) if item == "--mount"]
    assert mounts == [
        f"type=bind,source={workspace.agent_dir},target=/workspace",
    ]
    joined = " ".join(command)
    assert str(other.agent_dir) not in joined
    assert "docker.sock" not in joined
    assert "print(" not in joined

    env_values = [command[index + 1] for index, item in enumerate(command) if item == "--env"]
    assert env_values == ["HOME=/tmp", "PYTHONUNBUFFERED=1"]


def test_command_never_contains_python_source(tmp_path):
    workspace = make_workspace(tmp_path)
    sandbox = DockerSandbox(workspace)
    secret_source = "print('this source must travel through stdin only')"
    command = sandbox.build_command("nlp-sandbox-source")
    assert secret_source not in command
    assert all(secret_source not in item for item in command)


@pytest.mark.parametrize(
    "image",
    ["", "-rm", "--privileged", "python 3.12", "python\n:3.12", "a" * 300],
)
def test_invalid_images_are_rejected(tmp_path, image):
    with pytest.raises(SandboxError) as excinfo:
        DockerSandbox(make_workspace(tmp_path), image=image)
    assert excinfo.value.code == "invalid_image"


def test_setup_command_is_explicit_and_never_run_implicitly(tmp_path):
    sandbox = DockerSandbox(make_workspace(tmp_path))
    assert docker_pull_command(DEFAULT_DOCKER_IMAGE) == [
        "docker",
        "pull",
        DEFAULT_DOCKER_IMAGE,
    ]
    assert sandbox.setup_command() == ["docker", "pull", DEFAULT_DOCKER_IMAGE]


def test_code_must_be_a_bounded_string(tmp_path):
    workspace = make_workspace(tmp_path)
    sandbox = DockerSandbox(workspace, max_code_bytes=4)

    with pytest.raises(SandboxError) as invalid:
        sandbox.run(42)  # type: ignore[arg-type]
    assert invalid.value.code == "invalid_code"

    with pytest.raises(SandboxError) as oversized:
        sandbox.run("12345")
    assert oversized.value.code == "code_too_large"


def test_timeout_force_removes_generated_container(tmp_path, monkeypatch):
    sandbox = DockerSandbox(make_workspace(tmp_path))
    cleaned: list[str] = []

    def fake_run_process(self, command, stdin_bytes, timeout, max_output_bytes):
        assert "--name" in command
        assert stdin_bytes == b"while True: pass"
        return _ProcessOutcome(
            exit_code=None,
            stdout="",
            stderr="",
            timed_out=True,
            stdout_truncated=False,
            stderr_truncated=False,
        )

    def fake_cleanup(self, container_name):
        cleaned.append(container_name)
        return True

    monkeypatch.setattr(DockerSandbox, "_run_process", fake_run_process)
    monkeypatch.setattr(DockerSandbox, "_cleanup_container", fake_cleanup)

    result = sandbox.run("while True: pass")

    assert result["timed_out"] is True
    assert result["code"] == "timeout"
    assert result["cleanup_performed"] is True
    assert result["cleanup_ok"] is True
    assert result["ok"] is False
    assert result["duration_seconds"] >= 0
    assert len(cleaned) == 1
    assert re.fullmatch(r"nlp-sandbox-[0-9a-f]{20}", cleaned[0])
    assert result["container_name"] == cleaned[0]


def test_cleanup_uses_docker_rm_without_a_shell(tmp_path, monkeypatch):
    sandbox = DockerSandbox(make_workspace(tmp_path))
    recorded = {}

    class Completed:
        returncode = 0
        stdout = "container"
        stderr = ""

    def fake_subprocess_run(command, **kwargs):
        recorded["command"] = command
        recorded["kwargs"] = kwargs
        return Completed()

    monkeypatch.setattr("nlp_agents.sandbox.subprocess.run", fake_subprocess_run)

    assert sandbox._cleanup_container("nlp-sandbox-abc") is True
    assert recorded["command"] == ["docker", "rm", "--force", "nlp-sandbox-abc"]
    assert recorded["kwargs"]["shell"] is False
    assert recorded["kwargs"]["capture_output"] is True


def test_missing_cached_image_is_actionable(tmp_path, monkeypatch):
    sandbox = DockerSandbox(make_workspace(tmp_path))

    monkeypatch.setattr(
        DockerSandbox,
        "_run_process",
        lambda self, command, stdin, timeout, limit: _ProcessOutcome(
            exit_code=125,
            stdout="",
            stderr="Unable to find image 'python:3.12-slim' locally",
            timed_out=False,
            stdout_truncated=False,
            stderr_truncated=False,
        ),
    )

    result = sandbox.run("print('hello')")

    assert result["code"] == "image_unavailable"
    assert result["exit_code"] == 125
    assert result["ok"] is False
    assert f"docker pull {DEFAULT_DOCKER_IMAGE}" in result["error"]
    assert result["stdout"] == ""


def test_docker_cli_missing_is_a_structured_sandbox_error(tmp_path, monkeypatch):
    sandbox = DockerSandbox(make_workspace(tmp_path))

    def missing(*args, **kwargs):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(DockerSandbox, "_run_process", missing)

    with pytest.raises(SandboxError) as excinfo:
        sandbox.run("print('hello')")
    assert excinfo.value.code == "docker_unavailable"
    assert "install Docker" in str(excinfo.value)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_replaced_agent_directory_symlink_is_rejected_before_docker(tmp_path, monkeypatch):
    workspace = make_workspace(tmp_path)
    sandbox = DockerSandbox(workspace)
    outside = tmp_path / "outside"
    outside.mkdir()
    original = workspace.agent_dir.with_name("agent-a-original")
    workspace.agent_dir.rename(original)
    os.symlink(outside, workspace.agent_dir, target_is_directory=True)

    called = False

    def fail_process(self, *args, **kwargs):
        nonlocal called
        called = True
        pytest.fail("Docker must not run after a mount escape is detected")

    monkeypatch.setattr(DockerSandbox, "_run_process", fail_process)

    with pytest.raises(SandboxError) as excinfo:
        sandbox.run("print('hello')")
    assert excinfo.value.code == "path_escape"
    assert called is False


def test_streaming_output_is_bounded_with_safe_markers(tmp_path):
    sandbox = DockerSandbox(make_workspace(tmp_path), max_output_bytes=100)
    script = "import sys\nsys.stdout.write('o' * 10000)\nsys.stderr.write('e' * 10000)\n"
    outcome = sandbox._run_process(
        [sys.executable, "-c", script],
        b"",
        10,
        100,
    )

    assert outcome.exit_code == 0
    assert outcome.stdout_truncated is True
    assert outcome.stderr_truncated is True
    assert outcome.stdout.endswith(TRUNCATION_MARKER)
    assert outcome.stderr.endswith(TRUNCATION_MARKER)
    assert len(outcome.stdout) <= 100 + len(TRUNCATION_MARKER)
    assert len(outcome.stderr) <= 100 + len(TRUNCATION_MARKER)


def test_streaming_process_timeout_is_reported(tmp_path):
    sandbox = DockerSandbox(make_workspace(tmp_path))
    outcome = sandbox._run_process(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        b"",
        0.2,
        100,
    )
    assert outcome.timed_out is True
    assert outcome.exit_code is not None
