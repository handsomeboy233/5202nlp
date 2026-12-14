"""Tool registry with JSON schemas, runtime validation and structured errors."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from nlp_agents.sandbox import DockerSandbox, SandboxError
from nlp_agents.strict_json import parse_json
from nlp_agents.workspace import Workspace, WorkspaceError


class ToolCallError(ValueError):
    """A malformed or unsupported tool call that should become an observation."""

    def __init__(self, message: str, code: str = "invalid_tool_call"):
        super().__init__(message)
        self.code = code


def _object_schema(properties: dict, required: list[str]) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def text_counts(text: str) -> dict[str, int]:
    """Report raw whitespace fields and those containing English letters or digits."""
    fields = text.split()
    return {
        "whitespace_fields": len(fields),
        "fields_with_letters_or_digits": sum(bool(re.search(r"[A-Za-z0-9]", f)) for f in fields),
    }


def _count_words(workspace: Workspace | None, args: dict) -> dict:
    return {"word_count": len(args["text"].split())}


def _require_workspace(workspace: Workspace | None) -> Workspace:
    if workspace is None:
        raise ToolCallError(
            "No workspace is configured for file tools", code="workspace_unavailable"
        )
    return workspace


def _read_text(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).read_text(args["path"])


def _write_text(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).write_text(args["path"], args["content"])


def _update_text(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).update_text(args["path"], args["content"])


def _delete_file(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).delete_file(args["path"])


def _list_files(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).list_files()


def _read_python(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).read_python(args["path"])


def _write_python(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).write_python(
        args["path"], args["content"], args.get("expected_sha256")
    )


def _append_python(workspace: Workspace | None, args: dict) -> dict:
    return _require_workspace(workspace).append_python(
        args["path"], args["content"], args["expected_sha256"]
    )


def _execute_python(sandbox: DockerSandbox | None, args: dict) -> dict:
    if sandbox is None:
        raise ToolCallError(
            "No Docker sandbox is configured for code execution",
            code="sandbox_unavailable",
        )
    return sandbox.run(args["code"])


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict
    handler: Callable[[Workspace | None, dict], dict]

    def definition(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


_PATH = {
    "type": "string",
    "description": "Relative path to an .md or .txt file inside this agent workspace.",
}
_CONTENT = {"type": "string", "description": "Full UTF-8 text content."}
_PYTHON_PATH = {
    "type": "string",
    "description": "Relative path to a .py file inside this agent workspace; no hidden paths.",
}
_PYTHON_CONTENT = {
    "type": "string",
    "description": "One UTF-8 Python source chunk, at most 4096 bytes (about 40 lines).",
}
_EXPECTED_SHA256 = {
    "type": "string",
    "description": "SHA-256 hex digest returned by the previous read/write/append.",
}
_CODE = {
    "type": "string",
    "description": (
        "Complete Python source passed to the sandbox through stdin. "
        "The sandbox workspace is /workspace."
    ),
}

TOOL_SPECS = (
    ToolSpec(
        name="count_words",
        description="Count whitespace-separated words in a text.",
        parameters=_object_schema(
            {"text": {"type": "string", "description": "Text to count."}}, ["text"]
        ),
        handler=_count_words,
    ),
    ToolSpec(
        name="read_text",
        description="Read an .md or .txt file from this agent workspace.",
        parameters=_object_schema({"path": _PATH}, ["path"]),
        handler=_read_text,
    ),
    ToolSpec(
        name="write_text",
        description="Create or overwrite an .md or .txt file in this agent workspace.",
        parameters=_object_schema({"path": _PATH, "content": _CONTENT}, ["path", "content"]),
        handler=_write_text,
    ),
    ToolSpec(
        name="update_text",
        description="Replace the contents of an existing .md or .txt file.",
        parameters=_object_schema({"path": _PATH, "content": _CONTENT}, ["path", "content"]),
        handler=_update_text,
    ),
    ToolSpec(
        name="delete_file",
        description="Delete an existing .md or .txt file from this agent workspace.",
        parameters=_object_schema({"path": _PATH}, ["path"]),
        handler=_delete_file,
    ),
    ToolSpec(
        name="list_files",
        description="List .md and .txt files in this agent workspace.",
        parameters=_object_schema({}, []),
        handler=_list_files,
    ),
    ToolSpec(
        name="read_python",
        description=(
            "Read a .py source file from this agent workspace; returns bounded UTF-8 "
            "content with its SHA-256."
        ),
        parameters=_object_schema({"path": _PYTHON_PATH}, ["path"]),
        handler=_read_python,
    ),
    ToolSpec(
        name="write_python",
        description=(
            "Create a .py source file with one chunk of at most 4096 bytes. "
            "Overwriting requires expected_sha256 to match the existing file."
        ),
        parameters=_object_schema(
            {
                "path": _PYTHON_PATH,
                "content": _PYTHON_CONTENT,
                "expected_sha256": _EXPECTED_SHA256,
            },
            ["path", "content"],
        ),
        handler=_write_python,
    ),
    ToolSpec(
        name="append_python",
        description=(
            "Append one source chunk of at most 4096 bytes to an existing .py file. "
            "expected_sha256 must match the exact current file."
        ),
        parameters=_object_schema(
            {
                "path": _PYTHON_PATH,
                "content": _PYTHON_CONTENT,
                "expected_sha256": _EXPECTED_SHA256,
            },
            ["path", "content", "expected_sha256"],
        ),
        handler=_append_python,
    ),
)
TOOL_REGISTRY = {spec.name: spec for spec in TOOL_SPECS}
SANDBOX_TOOL_NAME = "execute_python"


def sandbox_tool_spec(sandbox: DockerSandbox) -> ToolSpec:
    """Build the execution tool around one explicitly supplied sandbox."""

    def handler(_workspace: Workspace | None, args: dict) -> dict:
        return _execute_python(sandbox, args)

    return ToolSpec(
        name=SANDBOX_TOOL_NAME,
        description=(
            "Execute Python code in this agent's isolated Docker sandbox. "
            "The private workspace is mounted at /workspace; there is no network."
        ),
        parameters=_object_schema({"code": _CODE}, ["code"]),
        handler=handler,
    )


def tool_specs(sandbox: DockerSandbox | None = None) -> tuple[ToolSpec, ...]:
    """Return the default file tools, plus execution only for an explicit sandbox."""
    if sandbox is None:
        return TOOL_SPECS
    return (*TOOL_SPECS, sandbox_tool_spec(sandbox))


def tool_registry(sandbox: DockerSandbox | None = None) -> dict[str, ToolSpec]:
    if sandbox is None:
        return TOOL_REGISTRY
    return {spec.name: spec for spec in tool_specs(sandbox)}


def tool_definitions(sandbox: DockerSandbox | None = None) -> list[dict]:
    """Return provider-facing tool definitions for the selected registry."""
    return [spec.definition() for spec in tool_specs(sandbox)]


def _validate_arguments(schema: dict, args: object) -> dict:
    if not isinstance(args, dict):
        raise ToolCallError("Tool arguments must be a JSON object", code="invalid_arguments")

    properties = schema.get("properties", {})
    required = schema.get("required", [])
    extra = sorted(set(args) - set(properties))
    if extra:
        raise ToolCallError(f"Unexpected argument(s): {', '.join(extra)}", code="invalid_arguments")
    missing = [name for name in required if name not in args]
    if missing:
        raise ToolCallError(f"Missing argument(s): {', '.join(missing)}", code="invalid_arguments")
    for name, value in args.items():
        expected = properties[name].get("type")
        if expected == "string" and not isinstance(value, str):
            raise ToolCallError(f"Argument {name!r} must be a string", code="invalid_arguments")
    return args


def execute_tool(
    call: dict,
    workspace: Workspace | None = None,
    sandbox: DockerSandbox | None = None,
    *,
    include_word_count: bool = False,
    include_review_counts: bool = False,
) -> dict:
    """Execute a tool call and always return a structured tool observation.

    Unknown tools, malformed JSON, schema violations and workspace rejections
    become ``{"error": ..., "code": ...}`` observations instead of exceptions.
    """
    call_id = call.get("id") if isinstance(call, dict) else None
    if not isinstance(call_id, str) or not call_id:
        call_id = "unknown"

    try:
        if not isinstance(call, dict):
            raise ToolCallError("Tool call must be an object", code="invalid_tool_call")
        function = call.get("function")
        if not isinstance(function, dict):
            raise ToolCallError("Tool call is missing a function object")
        name = function.get("name")
        if not isinstance(name, str) or not name:
            raise ToolCallError("Tool call is missing a function name")
        spec = tool_registry(sandbox).get(name)
        if spec is None:
            raise ToolCallError(f"Unknown tool: {name}", code="unknown_tool")

        raw_arguments = function.get("arguments", "{}")
        if not isinstance(raw_arguments, str):
            raise ToolCallError("Tool arguments must be a JSON string", code="invalid_arguments")
        try:
            arguments = parse_json(raw_arguments)
        except json.JSONDecodeError as exc:
            raise ToolCallError(
                f"Invalid JSON arguments at column {exc.colno}", code="invalid_arguments"
            ) from exc
        except UnicodeEncodeError as exc:
            raise ToolCallError("Invalid Unicode content", code="invalid_content") from exc
        except ValueError as exc:
            raise ToolCallError("Invalid JSON arguments", code="invalid_arguments") from exc
        _validate_arguments(spec.parameters, arguments)
        result = spec.handler(workspace, arguments)
        if not isinstance(result, dict):
            raise ToolCallError("Tool returned a non-object result", code="tool_error")
        if include_word_count and name in {"read_text", "write_text", "update_text"}:
            text = result["content"] if name == "read_text" else arguments["content"]
            if include_review_counts:
                counts = text_counts(text)
                result["word_count"] = counts["whitespace_fields"]
                result["fields_with_letters_or_digits"] = counts["fields_with_letters_or_digits"]
            else:
                result["word_count"] = len(text.split())
    except WorkspaceError as exc:
        result = {"error": str(exc), "code": exc.code}
    except SandboxError as exc:
        result = {"error": str(exc), "code": exc.code}
    except ToolCallError as exc:
        result = {"error": str(exc), "code": exc.code}
    except (OSError, TypeError, ValueError, UnicodeError) as exc:
        result = {"error": str(exc), "code": "tool_error"}

    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }
