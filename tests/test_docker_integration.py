"""Opt-in real-Docker tests. They never pull images and are skipped by default."""

import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from nlp_agents.sandbox import DEFAULT_DOCKER_IMAGE, DockerSandbox
from nlp_agents.workspace import Workspace

IMAGE = os.environ.get("NLP_DOCKER_IMAGE", DEFAULT_DOCKER_IMAGE)
RUN_REAL_DOCKER = os.environ.get("NLP_DOCKER_TESTS") == "1"
REPO_ROOT = Path(__file__).resolve().parents[1]
DOCKER_TMP_ROOT = REPO_ROOT / "runs" / "docker-integration"


def _image_cached() -> bool:
    try:
        completed = subprocess.run(
            ["docker", "image", "inspect", IMAGE],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


_DOCKER_READY = RUN_REAL_DOCKER and _image_cached()
_SKIP_REASON = (
    f"real Docker tests are opt-in: set NLP_DOCKER_TESTS=1 and run "
    f"'docker pull {IMAGE}' (no image is pulled by pytest)"
)

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not _DOCKER_READY, reason=_SKIP_REASON),
]


@pytest.fixture
def repo_tmp():
    """Temporary directory under gitignored runs/ so the Docker daemon can bind it."""
    DOCKER_TMP_ROOT.mkdir(parents=True, exist_ok=True)
    path = DOCKER_TMP_ROOT / uuid.uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        resolved = path.resolve()
        if resolved.is_relative_to(DOCKER_TMP_ROOT.resolve()):
            shutil.rmtree(resolved, ignore_errors=True)


def make_workspace(repo_tmp, agent_id):
    return Workspace(repo_tmp / "runs", agent_id)


def test_real_container_executes_python_from_stdin(repo_tmp):
    workspace = make_workspace(repo_tmp, "docker-agent")
    sandbox = DockerSandbox(workspace, image=IMAGE, timeout=20)
    result = sandbox.run("print('hello from docker sandbox')")

    assert result["exit_code"] == 0, result["stderr"]
    assert result["timed_out"] is False
    assert result["ok"] is True
    assert "hello from docker sandbox" in result["stdout"]
    assert result["truncated"] is False
    assert result["duration_seconds"] >= 0


def test_real_container_has_no_network(repo_tmp):
    workspace = make_workspace(repo_tmp, "network-agent")
    sandbox = DockerSandbox(workspace, image=IMAGE, timeout=20)
    code = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('1.1.1.1', 80), timeout=2)\n"
        "    print('NETWORK_REACHABLE')\n"
        "except OSError:\n"
        "    print('NETWORK_BLOCKED')\n"
    )
    result = sandbox.run(code)
    assert result["exit_code"] == 0, result["stderr"]
    assert result["stdout"].strip() == "NETWORK_BLOCKED"


def test_real_container_root_is_read_only_and_tmp_is_writable(repo_tmp):
    workspace = make_workspace(repo_tmp, "readonly-agent")
    sandbox = DockerSandbox(workspace, image=IMAGE, timeout=20)
    code = (
        "from pathlib import Path\n"
        "try:\n"
        "    Path('/etc/nlp-sandbox-probe').write_text('x')\n"
        "    print('ROOT_WRITABLE')\n"
        "except OSError:\n"
        "    print('ROOT_READONLY')\n"
        "Path('/tmp/probe.txt').write_text('ok')\n"
        "print('TMP_WRITABLE')\n"
    )
    result = sandbox.run(code)
    assert result["exit_code"] == 0, result["stderr"]
    assert "ROOT_READONLY" in result["stdout"]
    assert "TMP_WRITABLE" in result["stdout"]


def test_real_two_agent_workspaces_are_separate(repo_tmp):
    coordinator = make_workspace(repo_tmp, "coordinator")
    coder = make_workspace(repo_tmp, "coder")
    coordinator.write_text("secret.md", "coordinator secret")
    coder.write_text("private.txt", "coder private")
    sandbox = DockerSandbox(coder, image=IMAGE, timeout=20)
    code = (
        "from pathlib import Path\n"
        "print(sorted(item.name for item in Path('/workspace').iterdir()))\n"
        "try:\n"
        "    Path('/workspace/../coordinator/secret.md').read_text()\n"
        "    print('COORDINATOR_LEAK')\n"
        "except OSError:\n"
        "    print('ISOLATED')\n"
        "Path('result.txt').write_text('created inside coder workspace')\n"
    )
    result = sandbox.run(code)

    assert result["exit_code"] == 0, result["stderr"]
    assert "ISOLATED" in result["stdout"]
    assert "COORDINATOR_LEAK" not in result["stdout"]
    assert "private.txt" in result["stdout"]
    assert "secret.md" not in result["stdout"]
    assert coder.read_text("result.txt")["content"] == "created inside coder workspace"
    assert coordinator.read_text("secret.md")["content"] == "coordinator secret"


def test_real_timeout_is_cleaned_up(repo_tmp):
    workspace = make_workspace(repo_tmp, "timeout-agent")
    sandbox = DockerSandbox(workspace, image=IMAGE, timeout=1)
    result = sandbox.run("while True:\n    pass\n")

    assert result["timed_out"] is True
    assert result["code"] == "timeout"
    assert result["cleanup_performed"] is True
    assert result["cleanup_ok"] is True
    inspect = subprocess.run(
        ["docker", "inspect", result["container_name"]],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert inspect.returncode != 0
