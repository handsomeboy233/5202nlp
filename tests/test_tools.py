import hashlib
import json

from nlp_agents.sandbox import SandboxError
from nlp_agents.tools import TOOL_REGISTRY, execute_tool, tool_definitions
from nlp_agents.workspace import Workspace


def observation(name, arguments, call_id="call-1", workspace=None, sandbox=None, **options):
    return execute_tool(
        {
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        },
        workspace,
        sandbox,
        **options,
    )


def payload(observation_value):
    return json.loads(observation_value["content"])


def test_registry_exposes_all_tools_with_object_schemas():
    assert set(TOOL_REGISTRY) == {
        "count_words",
        "read_text",
        "write_text",
        "update_text",
        "delete_file",
        "list_files",
        "read_python",
        "write_python",
        "append_python",
    }
    for definition in tool_definitions():
        assert definition["type"] == "function"
        parameters = definition["function"]["parameters"]
        assert parameters["type"] == "object"
        assert parameters["additionalProperties"] is False


def test_count_words_round_trip():
    result = observation("count_words", {"text": "hello LangGraph world"})
    assert result["role"] == "tool"
    assert result["tool_call_id"] == "call-1"
    assert payload(result) == {"word_count": 3}


def test_unknown_tool_is_structured_observation():
    result = observation("run_shell", {"command": "rm -rf /"})
    assert payload(result)["code"] == "unknown_tool"
    assert "Unknown tool" in payload(result)["error"]


def test_unknown_and_malformed_calls_never_raise():
    bad_shape = execute_tool({"id": "call-shape", "function": "not-an-object"})
    assert payload(bad_shape)["code"] == "invalid_tool_call"

    bad_json = execute_tool(
        {
            "id": "call-json",
            "function": {"name": "count_words", "arguments": "{not json"},
        }
    )
    assert payload(bad_json)["code"] == "invalid_arguments"

    non_object = execute_tool(
        {
            "id": "call-list",
            "function": {"name": "count_words", "arguments": '["text"]'},
        }
    )
    assert payload(non_object)["code"] == "invalid_arguments"


def test_schema_validation_rejects_missing_extra_and_wrong_types():
    missing = observation("read_text", {})
    assert payload(missing)["code"] == "invalid_arguments"

    extra = observation("read_text", {"path": "notes.md", "extra": "x"})
    assert payload(extra)["code"] == "invalid_arguments"

    wrong_type = observation("write_text", {"path": "notes.md", "content": 42})
    assert payload(wrong_type)["code"] == "invalid_arguments"


def test_file_tools_without_workspace_return_structured_error():
    result = observation("read_text", {"path": "notes.md"})
    assert payload(result)["code"] == "workspace_unavailable"


def test_file_tools_crud_through_registry(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")

    written = payload(
        observation("write_text", {"path": "notes.md", "content": "alpha"}, workspace=workspace)
    )
    assert written["created"] is True

    read = payload(observation("read_text", {"path": "notes.md"}, workspace=workspace))
    assert read["content"] == "alpha"

    updated = payload(
        observation("update_text", {"path": "notes.md", "content": "beta"}, workspace=workspace)
    )
    assert updated["updated"] is True

    listed = payload(observation("list_files", {}, workspace=workspace))
    assert [item["path"] for item in listed["files"]] == ["notes.md"]

    deleted = payload(observation("delete_file", {"path": "notes.md"}, workspace=workspace))
    assert deleted["deleted"] is True
    assert workspace.list_files()["files"] == []


def test_text_tools_expose_whole_file_whitespace_word_count(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    content = "  alpha\nbeta\t gamma  \n"

    written = payload(
        observation(
            "write_text",
            {"path": "draft.md", "content": content},
            workspace=workspace,
            include_word_count=True,
        )
    )
    assert written["word_count"] == 3
    counted = payload(observation("count_words", {"text": content}))
    assert written["word_count"] == counted["word_count"]

    read = payload(
        observation("read_text", {"path": "draft.md"}, workspace=workspace, include_word_count=True)
    )
    assert read["word_count"] == 3

    replacement = "one two\nthree four five"
    updated = payload(
        observation(
            "update_text",
            {"path": "draft.md", "content": replacement},
            workspace=workspace,
            include_word_count=True,
        )
    )
    assert updated["word_count"] == 5

    reread = payload(
        observation("read_text", {"path": "draft.md"}, workspace=workspace, include_word_count=True)
    )
    assert reread["word_count"] == 5

    missing = payload(
        observation(
            "update_text",
            {"path": "missing.md", "content": "not written"},
            workspace=workspace,
            include_word_count=True,
        )
    )
    assert missing["code"] == "not_found"
    assert "word_count" not in missing


def test_missing_update_and_delete_are_structured_tool_errors(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")

    updated = payload(
        observation("update_text", {"path": "missing.md", "content": "x"}, workspace=workspace)
    )
    assert updated["code"] == "not_found"

    deleted = payload(observation("delete_file", {"path": "missing.md"}, workspace=workspace))
    assert deleted["code"] == "not_found"


def test_boundary_and_size_errors_are_structured_tool_observations(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a", max_file_bytes=4)

    escaped = payload(
        observation("write_text", {"path": "../escape.md", "content": "x"}, workspace=workspace)
    )
    assert escaped["code"] == "path_escape"

    oversized = payload(
        observation("write_text", {"path": "big.md", "content": "12345"}, workspace=workspace)
    )
    assert oversized["code"] == "file_too_large"


def source_tool(name, arguments, workspace):
    return payload(observation(name, arguments, workspace=workspace))


def test_python_source_create_read_append_and_stale_replay(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    first = "def add(a, b):\n    return a + b\n"
    second = "\nif __name__ == '__main__':\n    print(add(2, 3))\n"

    created = source_tool("write_python", {"path": "tiny_math.py", "content": first}, workspace)
    assert set(created) == {"path", "sha256", "size_bytes"}
    assert created == {
        "path": "tiny_math.py",
        "sha256": hashlib.sha256(first.encode("utf-8")).hexdigest(),
        "size_bytes": len(first.encode("utf-8")),
    }

    read = source_tool("read_python", {"path": "tiny_math.py"}, workspace)
    assert read["content"] == first
    assert read["sha256"] == created["sha256"]
    assert read["size_bytes"] == created["size_bytes"]

    appended = source_tool(
        "append_python",
        {
            "path": "tiny_math.py",
            "content": second,
            "expected_sha256": created["sha256"],
        },
        workspace,
    )
    assert appended["sha256"] == hashlib.sha256((first + second).encode("utf-8")).hexdigest()
    assert appended["size_bytes"] == len((first + second).encode("utf-8"))
    assert "content" not in appended

    stale = source_tool(
        "append_python",
        {
            "path": "tiny_math.py",
            "content": "print('replay')\n",
            "expected_sha256": created["sha256"],
        },
        workspace,
    )
    assert stale["code"] == "hash_mismatch"
    assert workspace.read_python("tiny_math.py")["content"] == first + second


def test_python_write_overwrite_requires_exact_existing_hash(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    first = "value = 1\n"
    created = workspace.write_python("setting.py", first)

    guarded = payload(
        observation(
            "write_python",
            {"path": "setting.py", "content": "value = 2\n"},
            workspace=workspace,
        )
    )
    assert guarded["code"] == "already_exists"
    assert workspace.read_python("setting.py")["content"] == first

    wrong = payload(
        observation(
            "write_python",
            {
                "path": "setting.py",
                "content": "value = 2\n",
                "expected_sha256": "0" * 64,
            },
            workspace=workspace,
        )
    )
    assert wrong["code"] == "hash_mismatch"
    assert workspace.read_python("setting.py")["content"] == first

    replaced = source_tool(
        "write_python",
        {
            "path": "setting.py",
            "content": "value = 2\n",
            "expected_sha256": created["sha256"],
        },
        workspace,
    )
    assert replaced["size_bytes"] == len("value = 2\n")
    assert workspace.read_python("setting.py")["content"] == "value = 2\n"


def test_python_source_rejects_suffix_paths_hidden_and_symlinks(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    outside = tmp_path / "outside.py"
    outside.write_text("secret = 1\n", encoding="utf-8")

    cases = [
        ({"path": "notes.md", "content": "x"}, "invalid_suffix"),
        ({"path": "/tmp/escape.py", "content": "x"}, "absolute_path"),
        ({"path": "../escape.py", "content": "x"}, "path_escape"),
        ({"path": ".hidden.py", "content": "x"}, "hidden_path"),
        ({"path": ".git/source.py", "content": "x"}, "hidden_path"),
    ]
    for arguments, expected_code in cases:
        assert source_tool("write_python", arguments, workspace)["code"] == expected_code

    file_link = workspace.agent_dir / "file_link.py"
    file_link.symlink_to(outside)
    assert source_tool("read_python", {"path": "file_link.py"}, workspace)["code"] == (
        "symlink_escape"
    )

    directory_link = workspace.agent_dir / "linked"
    directory_link.symlink_to(tmp_path, target_is_directory=True)
    assert source_tool("read_python", {"path": "linked/other.py"}, workspace)["code"] == (
        "symlink_escape"
    )
    assert (
        source_tool("write_python", {"path": "linked/new.py", "content": "x"}, workspace)["code"]
        == "symlink_escape"
    )


def test_python_source_content_limits_and_utf8(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    too_large_chunk = source_tool(
        "write_python", {"path": "big.py", "content": "x" * 4097}, workspace
    )
    assert too_large_chunk["code"] == "chunk_too_large"

    invalid_text = workspace.agent_dir / "invalid.py"
    invalid_text.write_bytes(b"\xff\xfe")
    assert source_tool("read_python", {"path": "invalid.py"}, workspace)["code"] == "not_text"
    assert (
        payload(
            observation(
                "append_python",
                {
                    "path": "invalid.py",
                    "content": "x = 1\n",
                    "expected_sha256": hashlib.sha256(b"\xff\xfe").hexdigest(),
                },
                workspace=workspace,
            )
        )["code"]
        == "not_text"
    )
    assert invalid_text.read_bytes() == b"\xff\xfe"

    surrogate = source_tool(
        "write_python", {"path": "surrogate.py", "content": "\ud800"}, workspace
    )
    assert surrogate["code"] == "invalid_content"

    full = workspace.agent_dir / "full.py"
    full.write_bytes(b"a" * (64 * 1024))
    full_hash = hashlib.sha256(full.read_bytes()).hexdigest()
    assert source_tool("read_python", {"path": "full.py"}, workspace)["size_bytes"] == 64 * 1024
    too_large_file = source_tool(
        "append_python",
        {"path": "full.py", "content": "b", "expected_sha256": full_hash},
        workspace,
    )
    assert too_large_file["code"] == "file_too_large"
    assert full.stat().st_size == 64 * 1024

    missing_expected = payload(
        observation(
            "append_python",
            {"path": "full.py", "content": "b"},
            workspace=workspace,
        )
    )
    assert missing_expected["code"] == "invalid_arguments"

    unexpected = payload(
        observation(
            "write_python",
            {"path": "other.py", "content": "x", "mode": "append"},
            workspace=workspace,
        )
    )
    assert unexpected["code"] == "invalid_arguments"
    assert (
        payload(
            observation(
                "append_python",
                {"path": "full.py", "content": "b", "expected_sha256": "not-a-hash"},
                workspace=workspace,
            )
        )["code"]
        == "invalid_expected_sha"
    )


def test_python_source_isolation_and_no_host_execution(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    marker = tmp_path / "executed-on-host.txt"
    source = f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n"

    written = source_tool("write_python", {"path": "effect.py", "content": source}, workspace)
    assert written["path"] == "effect.py"
    assert not marker.exists()
    assert workspace.read_python("effect.py")["content"] == source

    assert source_tool("read_text", {"path": "effect.py"}, workspace)["code"] == "invalid_suffix"
    assert (
        payload(
            observation("write_text", {"path": "other.py", "content": "x"}, workspace=workspace)
        )["code"]
        == "invalid_suffix"
    )
    assert source_tool("read_python", {"path": "effect.py"}, workspace)["content"] == source
    assert workspace.list_files()["files"] == []
    assert source_tool("read_python", {"path": "notes.md"}, workspace)["code"] == "invalid_suffix"


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, result=None):
        self.calls = []
        self.result = result or {
            "exit_code": 0,
            "stdout": "ok\n",
            "stderr": "",
            "timed_out": False,
            "truncated": False,
        }

    def run(self, code):
        self.calls.append(code)
        return self.result


def test_code_execution_tool_is_absent_without_explicit_sandbox():
    assert "execute_python" not in TOOL_REGISTRY
    assert all(
        definition["function"]["name"] != "execute_python" for definition in tool_definitions()
    )
    result = observation("execute_python", {"code": "print(1)"})
    assert payload(result)["code"] == "unknown_tool"


def test_code_execution_tool_appears_only_with_sandbox(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    sandbox = FakeSandbox()

    definitions = tool_definitions(sandbox)
    names = {definition["function"]["name"] for definition in definitions}
    assert "execute_python" in names
    assert names >= {
        "count_words",
        "read_text",
        "write_text",
        "update_text",
        "delete_file",
        "list_files",
    }

    result = observation(
        "execute_python",
        {"code": "print('sandbox')"},
        workspace=workspace,
        sandbox=sandbox,
    )
    assert payload(result)["exit_code"] == 0
    assert sandbox.calls == ["print('sandbox')"]


def test_code_execution_tool_rejects_non_string_and_bounds_errors(tmp_path):
    workspace = Workspace(tmp_path / "runs", "agent-a")
    sandbox = FakeSandbox()
    wrong_type = observation(
        "execute_python",
        {"code": 42},
        workspace=workspace,
        sandbox=sandbox,
    )
    assert payload(wrong_type)["code"] == "invalid_arguments"

    class OversizedSandbox(FakeSandbox):
        def run(self, code):
            raise SandboxError("code exceeds 4 bytes", code="code_too_large")

    structured = observation(
        "execute_python",
        {"code": "12345"},
        workspace=workspace,
        sandbox=OversizedSandbox(),
    )
    assert payload(structured) == {
        "error": "code exceeds 4 bytes",
        "code": "code_too_large",
    }
