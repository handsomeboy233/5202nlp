"""``nlp-team`` command line interface for the persisted four-role runtime.

The existing ``nlp-agents`` command is intentionally unchanged. Live provider
configuration is only constructed for commands that can send a model request,
and every such process must pass ``--allow-live`` explicitly.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from nlp_agents import review_rules
from nlp_agents.experience import ExperienceError
from nlp_agents.providers import DeepSeekProvider, ProviderError, SchoolProvider
from nlp_agents.scenario import ScenarioError, inspect_scenario, list_scenarios
from nlp_agents.strict_json import parse_json
from nlp_agents.team import (
    DEFAULT_GIT_MAX_FILE_BYTES,
    DEFAULT_GIT_MAX_FILES,
    DEFAULT_GIT_MAX_TOTAL_BYTES,
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_HISTORY_MESSAGES,
    DEFAULT_MAX_HOPS,
    DEFAULT_MAX_OUTPUT_TOKENS,
    DEFAULT_MAX_REQUESTS,
    DEFAULT_MAX_STEPS,
    DEFAULT_MAX_TOOL_CALLS,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_WEB_DNS_MODE,
    DEFAULT_WEB_MAX_BYTES,
    DEFAULT_WEB_MAX_REQUESTS,
    DEFAULT_WEB_MAX_RESULTS,
    DEFAULT_WEB_TIMEOUT_SECONDS,
    WEB_DNS_MODES,
    ScriptedTeamProvider,
    TeamError,
    TeamRuntime,
)

LIVE_PROVIDERS = frozenset({"school", "deepseek"})
PROVIDERS = ("school", "deepseek", "scripted")


class NeutralScriptedProvider:
    """Offline placeholder when no response script is supplied; not a model."""

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        return {
            "role": "assistant",
            "content": (
                "Scripted provider has no response script configured; no task work "
                "was performed and no completion is claimed."
            ),
        }


def _load_script(path: str | Path | None) -> dict[str, list[dict]]:
    if path is None:
        return {}
    try:
        raw = Path(path).expanduser().read_text(encoding="utf-8")
    except OSError as exc:
        raise TeamError("Script file could not be read", "script_unavailable") from exc
    try:
        data = parse_json(raw)
    except ValueError as exc:
        raise TeamError("Script file is not valid JSON", "invalid_script") from exc
    if not isinstance(data, dict):
        raise TeamError("Script file must be an object", "invalid_script")
    agents = data.get("agents", data)
    if not isinstance(agents, dict):
        raise TeamError("Script agents must be an object", "invalid_script")
    for agent_id, responses in agents.items():
        if not isinstance(agent_id, str) or not isinstance(responses, list):
            raise TeamError("Each scripted agent needs a response list", "invalid_script")
    return agents


def make_provider_factory(
    provider_name: str, script_file: str | Path | None, *, settings: dict[str, str] | None = None
):
    if provider_name not in PROVIDERS:
        raise TeamError(f"Unknown provider: {provider_name}", "unknown_provider")
    scripts = _load_script(script_file) if provider_name == "scripted" else {}

    def factory(agent_id: str, provider_state: dict, budget: Any):
        if provider_name == "school":
            return SchoolProvider(budget=budget, settings=settings)
        if provider_name == "deepseek":
            return DeepSeekProvider(budget=budget, settings=settings)
        responses = scripts.get(agent_id)
        if responses is None:
            return NeutralScriptedProvider()
        return ScriptedTeamProvider(agent_id, responses, provider_state)

    return factory


def _print_json(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _error(exc: Exception) -> int:
    if isinstance(exc, (TeamError, ScenarioError, ExperienceError)):
        message = str(exc)
        code = getattr(exc, "code", None)
        status = 1
    elif isinstance(exc, ProviderError):
        message = str(exc)
        code = getattr(exc, "code", None)
        status = 2
    else:
        # Do not echo arbitrary exception text (possible headers/body).
        message = f"{type(exc).__name__}"
        code = None
        status = 1
    print(
        json.dumps(
            {
                "status": "error",
                "error_type": type(exc).__name__,
                "code": code,
                "error": message,
            },
            ensure_ascii=False,
        ),
        file=sys.stderr,
    )
    return status


def _load_runtime(args: argparse.Namespace, *, needs_provider: bool) -> TeamRuntime:
    runtime = TeamRuntime.load(
        args.session,
        provider_factory=None,
        allow_live=bool(getattr(args, "allow_live", False)),
        allow_web=bool(getattr(args, "allow_web", False)),
        allow_git=bool(getattr(args, "allow_git", False)),
    )
    if needs_provider:
        if runtime.state["provider"]["live"] and not args.allow_live:
            raise TeamError(
                "--allow-live is required for a live team provider invocation",
                "live_not_allowed",
            )
        script_file = getattr(args, "script_file", None) or runtime.state["provider"].get(
            "script_file"
        )
        saved = runtime.state["provider"]
        if saved["live"] and saved.get("model"):
            key = "SCHOOL_MODEL" if saved["name"] == "school" else "DEEPSEEK_MODEL"
            if os.environ.get(key) != saved["model"]:
                raise TeamError(
                    "Model changed. Restore the original model or start a new session.",
                    "provider_mismatch",
                )
        settings = None
        if saved["name"] == "school":
            # Preflight and use the same immutable selection before reserving a turn.
            settings = {k: v for k, v in os.environ.items() if k.startswith("SCHOOL_")}
            try:
                checked = SchoolProvider(settings=settings)
            except ValueError as exc:
                raise TeamError(
                    "Check the school gateway, model and credentials.", "provider_not_configured"
                ) from exc
            if saved.get("gateway_sha256", checked.gateway_sha256) != checked.gateway_sha256:
                raise TeamError(
                    "Gateway changed. Restore it or start a new session.", "provider_mismatch"
                )
        runtime.provider_factory = make_provider_factory(
            saved["name"], script_file, settings=settings
        )
    return runtime


def _load_review_rules(filename: str | None) -> dict:
    if filename is None:
        return {}
    try:
        with Path(filename).expanduser().open("rb") as source:
            raw = source.read(review_rules.MAX_RULE_BYTES + 1)
        if len(raw) <= review_rules.MAX_RULE_BYTES:
            rules = parse_json(raw.decode("utf-8"))
            if isinstance(rules, dict) and rules:
                return rules
    except (ValueError, OSError):
        pass
    raise TeamError("Expected a nonempty UTF-8 rules object up to 8 KiB", "invalid_review_rules")


def _init(args: argparse.Namespace) -> int:
    runtime = TeamRuntime.create(
        args.session,
        args.scenario_dir,
        args.scenario,
        provider_name=args.provider,
        allow_live=args.allow_live,
        require_execution_approval=(
            True
            if args.require_execution_approval is None and args.provider in LIVE_PROVIDERS
            else args.require_execution_approval
        ),
        max_requests=args.max_requests,
        max_steps=args.max_steps,
        max_output_tokens=args.max_output_tokens,
        timeout=args.timeout,
        max_history_messages=args.max_history_messages,
        max_tool_calls=args.max_tool_calls,
        max_hops=args.max_hops,
        reviewers=args.reviewer,
        review_rules=_load_review_rules(args.review_rules),
        max_depth=args.max_depth,
        script_file=args.script_file,
        allow_web=args.allow_web,
        web_max_requests=args.web_max_requests,
        web_max_results=args.web_max_results,
        web_max_bytes=args.web_max_bytes,
        web_timeout=args.web_timeout,
        web_dns_mode=args.web_dns_mode,
        allow_git=args.allow_git,
        git_remote_url=args.git_remote_url,
        git_branch=args.git_branch,
        git_max_file_bytes=args.git_max_file_bytes,
        git_max_files=args.git_max_files,
        git_max_total_bytes=args.git_max_total_bytes,
        allow_html_tasks=args.allow_html_task,
        force=args.force,
    )
    _print_json(runtime.summary())
    return 0


def _start_task(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    _print_json(runtime.start_task(str(args.task)))
    return 0


def _queue_review(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    _print_json(runtime.queue_review(args.task_id))
    return 0


def _step(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=True)
    result = runtime.step()
    _print_json({"outcome": result, "summary": runtime.summary()})
    return 1 if result["status"] in {"failed", "budget_exhausted"} else 0


def _run(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=True)
    result = runtime.run(args.max_steps)
    _print_json(result)
    return 1 if result["status"] in {"failed", "budget_exhausted"} else 0


def _reply(args: argparse.Namespace) -> int:
    if args.approve and args.reject:
        raise TeamError("--approve and --reject are mutually exclusive", "invalid_reply")
    runtime = _load_runtime(args, needs_provider=False)
    result = runtime.reply(
        args.request_id,
        args.text or "",
        approve=True if args.approve else None,
        reject=True if args.reject else None,
    )
    _print_json(result)
    return 0


def _message(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    _print_json(runtime.send_human_message(args.text, args.recipient))
    return 0


def _status(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    _print_json(runtime.summary())
    return 0


def _accept_or_reject(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    if args.command == "reject-task":
        result = runtime.reject_task(str(args.task_id), args.reason)
    else:
        result = runtime.accept_task(str(args.task_id), args.evidence)
    _print_json(result)
    return 0


def _retry_task(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    _print_json(
        runtime.retry_task(
            str(args.task_id),
            args.reason,
            max_output_tokens=args.max_output_tokens,
        )
    )
    return 0


def _subtasks(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    if args.action == "list":
        result = {"subtasks": runtime.list_subtasks(args.task_id)}
    else:
        result = runtime.review_subtask(args.delegation_id, args.verdict, args.evidence)
    _print_json(result)
    return 0


def _memory(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    if args.action == "list":
        result = runtime.list_memories(args.agent_id, args.status)
    elif args.action == "validate":
        result = runtime.validate_memory(args.agent_id, args.memory_id, args.evidence)
    elif args.action == "revoke":
        result = runtime.revoke_memory(args.agent_id, args.memory_id, args.reason)
    else:
        from nlp_agents.memory_transfer import reuse_validated_memory

        source = TeamRuntime.load(args.source_session, provider_factory=None)
        result = {"imported": reuse_validated_memory(source, runtime, agent_id=args.agent_id)}
    _print_json(result)
    return 0


def _export(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    output = args.output
    if output is None:
        output = runtime.session_path.with_suffix(".md")
    text = runtime.export_markdown(output)
    _print_json(
        {
            "status": "ok",
            "output": str(Path(output).expanduser()),
            "bytes": len(text.encode("utf-8")),
        }
    )
    return 0


def _render_slides(args: argparse.Namespace) -> int:
    runtime = _load_runtime(args, needs_provider=False)
    result = runtime.export_slides(
        args.agent_id,
        str(args.task_id),
        args.source,
        args.output,
        args.title,
    )
    _print_json(result)
    return 0


def _scenarios(args: argparse.Namespace) -> int:
    if args.action == "list":
        _print_json({"scenarios": list_scenarios(args.scenario_dir)})
    else:
        _print_json(inspect_scenario(args.scenario_dir, args.scenario))
    return 0


def _add_common(parser: argparse.ArgumentParser, *, allow_live: bool = False) -> None:
    parser.add_argument("--session", required=True, help="Team session JSON path or directory")
    if allow_live:
        parser.add_argument(
            "--allow-live",
            action="store_true",
            help="Explicitly allow this process to construct/use a live provider",
        )


def _add_service_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--allow-web",
        action="store_true",
        help="Explicitly enable the web service for this process even if init left it off",
    )
    parser.add_argument(
        "--allow-git",
        action="store_true",
        help="Explicitly enable the Git service for this process even if init left it off",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nlp-team",
        description="Persisted four-role team runtime loaded from external task Markdown",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scenarios = sub.add_parser("scenarios", help="List or inspect external scenario folders")
    scenarios_sub = scenarios.add_subparsers(dest="action", required=True)
    sc_list = scenarios_sub.add_parser("list", help="List stable scenario ids")
    sc_list.add_argument("--scenario-dir", required=True)
    sc_list.set_defaults(handler=_scenarios)
    sc_inspect = scenarios_sub.add_parser("inspect", help="Show exact roles/prompts/tasks")
    sc_inspect.add_argument("--scenario-dir", required=True)
    sc_inspect.add_argument("--scenario", required=True)
    sc_inspect.set_defaults(handler=_scenarios)

    init = sub.add_parser("init", help="Create a session from an external scenario")
    init.add_argument("--scenario-dir", required=True)
    init.add_argument("--scenario", required=True)
    _add_common(init, allow_live=True)
    init.add_argument("--provider", choices=PROVIDERS, default="scripted")
    init.add_argument("--script-file", default=None)
    init.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS)
    init.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    init.add_argument("--max-output-tokens", type=int, default=DEFAULT_MAX_OUTPUT_TOKENS)
    init.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    init.add_argument("--max-history-messages", type=int, default=DEFAULT_MAX_HISTORY_MESSAGES)
    init.add_argument("--max-tool-calls", type=int, default=DEFAULT_MAX_TOOL_CALLS)
    init.add_argument(
        "--reviewer", action="append", default=[], metavar="ROLE_ID",
        help="Require this peer to approve selected text files before delivery. Repeat per role.",
    )
    init.add_argument(
        "--review-rules", metavar="JSON_FILE",
        help="Per-task file names, word ranges and required phrases. Use with --reviewer.",
    )
    init.add_argument("--max-hops", type=int, default=DEFAULT_MAX_HOPS)
    init.add_argument("--max-depth", type=int, default=DEFAULT_MAX_DEPTH)
    init.add_argument(
        "--allow-web",
        action="store_true",
        help="Enable the bounded public WebResearch service (default: off)",
    )
    init.add_argument("--web-max-requests", type=int, default=DEFAULT_WEB_MAX_REQUESTS)
    init.add_argument("--web-max-results", type=int, default=DEFAULT_WEB_MAX_RESULTS)
    init.add_argument("--web-max-bytes", type=int, default=DEFAULT_WEB_MAX_BYTES)
    init.add_argument("--web-timeout", type=float, default=DEFAULT_WEB_TIMEOUT_SECONDS)
    init.add_argument(
        "--web-dns-mode",
        choices=WEB_DNS_MODES,
        default=DEFAULT_WEB_DNS_MODE,
        help="Destination DNS validation: strict OS resolver or fixed public DoH",
    )
    init.add_argument(
        "--allow-git",
        action="store_true",
        help="Enable the host-controlled local Git snapshot service (default: off)",
    )
    init.add_argument(
        "--git-remote-url",
        default=None,
        help="Fixed HTTPS github.com/<owner>/<repo>.git remote (no credentials)",
    )
    init.add_argument("--git-branch", default="main", help="Fixed target branch (default: main)")
    init.add_argument("--git-max-file-bytes", type=int, default=DEFAULT_GIT_MAX_FILE_BYTES)
    init.add_argument("--git-max-files", type=int, default=DEFAULT_GIT_MAX_FILES)
    init.add_argument("--git-max-total-bytes", type=int, default=DEFAULT_GIT_MAX_TOTAL_BYTES)
    init.add_argument(
        "--allow-html-task",
        action="append",
        default=[],
        metavar="TASK_ID",
        help=(
            "Explicitly allow the task-scoped HTML slide exporter for this task id; "
            "repeat for more than one task (default: none)"
        ),
    )
    init.add_argument(
        "--require-execution-approval",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Require approval before Python execution (live default: true). "
            "Unattended team Python has a read-only workspace."
        ),
    )
    init.add_argument("--force", action="store_true", help="Replace an existing session")
    init.set_defaults(handler=_init)

    start = sub.add_parser("start-task", help="Post a task from the scenario to the same group")
    _add_common(start, allow_live=True)
    start.add_argument("--task", required=True)
    start.set_defaults(handler=_start_task)

    queue_review = sub.add_parser(
        "queue-review",
        help="After a review-budget pause, share only the configured files with the preset reviewers",
    )
    _add_common(queue_review)
    queue_review.add_argument("--task-id", required=True)
    queue_review.set_defaults(handler=_queue_review)

    step = sub.add_parser("step", help="Run one bounded model/tool step")
    _add_common(step, allow_live=True)
    _add_service_flags(step)
    step.add_argument("--script-file", default=None)
    step.set_defaults(handler=_step)

    run = sub.add_parser("run", help="Run bounded steps until wait/idle/delivery/budget")
    _add_common(run, allow_live=True)
    _add_service_flags(run)
    run.add_argument("--script-file", default=None)
    run.add_argument("--max-steps", type=int, default=None)
    run.set_defaults(handler=_run)

    reply = sub.add_parser("reply", help="Answer a persisted human request exactly once")
    _add_common(reply, allow_live=True)
    _add_service_flags(reply)
    reply.add_argument("--request-id", required=True)
    reply.add_argument("--text", default="")
    reply.add_argument("--approve", action="store_true")
    reply.add_argument("--reject", action="store_true")
    reply.set_defaults(handler=_reply)

    render = sub.add_parser(
        "render-slides",
        help="Human/admin task-scoped HTML slide render (no model request)",
    )
    _add_common(render)
    render.add_argument("--agent-id", required=True)
    render.add_argument("--task-id", required=True)
    render.add_argument("--source", required=True, help="Relative .md/.txt source in workspace")
    render.add_argument("--output", required=True, help="Relative .html output in workspace")
    render.add_argument("--title", required=True)
    render.set_defaults(handler=_render_slides)

    message = sub.add_parser("message", help="Send a human group or private message")
    _add_common(message, allow_live=True)
    message.add_argument("--recipient", default=None, help="Role id; omit for the whole group")
    message.add_argument("--text", required=True)
    message.set_defaults(handler=_message)

    status = sub.add_parser("status", help="Show persisted status, budget and usage")
    _add_common(status, allow_live=True)
    status.set_defaults(handler=_status)

    for name, text in (
        ("accept-task", "Record a human acceptance verdict"),
        ("reject-task", "Record a human rejection verdict"),
    ):
        verdict = sub.add_parser(name, help=text)
        _add_common(verdict)
        verdict.add_argument("--task-id", required=True)
        verdict.add_argument("--evidence" if name == "accept-task" else "--reason", required=True)
        verdict.set_defaults(handler=_accept_or_reject)

    retry = sub.add_parser(
        "retry-task",
        help="Explicitly requeue one failed task without resetting budget or history",
    )
    _add_common(retry, allow_live=True)
    retry.add_argument("--task-id", required=True)
    retry.add_argument("--reason", required=True, help="Why this failed task is being retried")
    retry.add_argument(
        "--max-output-tokens",
        type=int,
        default=None,
        help="Optional explicit per-request cap for the retry (positive, at most 8192)",
    )
    retry.set_defaults(handler=_retry_task)

    subtasks = sub.add_parser("subtasks", help="List or independently review delegated work")
    subtask_actions = subtasks.add_subparsers(dest="action", required=True)
    list_subtasks = subtask_actions.add_parser("list", help="List assignments, returns and reviews")
    _add_common(list_subtasks)
    list_subtasks.add_argument("--task-id", default=None)
    list_subtasks.set_defaults(handler=_subtasks)
    review_subtask = subtask_actions.add_parser(
        "review", help="Record a human verdict and evidence"
    )
    _add_common(review_subtask)
    review_subtask.add_argument("--delegation-id", required=True)
    review_subtask.add_argument("--verdict", choices=["accepted", "rejected"], required=True)
    review_subtask.add_argument("--evidence", required=True)
    review_subtask.set_defaults(handler=_subtasks)

    memory = sub.add_parser("memory", help="List, review or reuse private per-agent memory")
    memory_sub = memory.add_subparsers(dest="action", required=True)
    for action in ("list", "validate", "revoke", "reuse"):
        mem = memory_sub.add_parser(action, help=f"{action} one agent's memory records")
        _add_common(mem)
        mem.add_argument("--agent-id", required=True)
        if action in {"validate", "revoke"}:
            mem.add_argument("--memory-id", required=True)
        if action == "reuse":
            mem.add_argument("--source-session", required=True, help="Read validated lessons here")
        if action == "validate":
            mem.add_argument("--evidence", required=True)
        if action == "revoke":
            mem.add_argument("--reason", required=True)
        if action == "list":
            mem.add_argument("--status", choices=["candidate", "validated", "revoked"])
        mem.set_defaults(handler=_memory)

    export = sub.add_parser("export", help="Export dialogue, events and artifact manifest")
    _add_common(export, allow_live=True)
    export.add_argument("--output", default=None)
    export.set_defaults(handler=_export)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (TeamError, ScenarioError, ProviderError, OSError, ValueError) as exc:
        return _error(exc)


if __name__ == "__main__":
    raise SystemExit(main())
