import json

from nlp_agents.sandbox import SandboxError
from nlp_agents.tools import TOOL_REGISTRY, execute_tool, tool_definitions
from nlp_agents.workspace import Workspace


def observation(name, arguments, call_id="call-1", workspace=None, sandbox=None):
    return execute_tool(
        {
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        },
        workspace,
        sandbox,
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
