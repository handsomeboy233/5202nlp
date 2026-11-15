"""CLI entry point for offline demos, replay fixtures and explicit live adapters."""

import argparse
import json
import sys
import time

from nlp_agents.collaboration import DEFAULT_TASK as DEFAULT_COLLAB_TASK
from nlp_agents.collaboration import run_two_agent_demo
from nlp_agents.file_demo import run_file_demo
from nlp_agents.graph import build_graph
from nlp_agents.providers import (
    CallBudget,
    DeepSeekProvider,
    DemoProvider,
    ProviderError,
    ReplayProvider,
    SchoolProvider,
)
from nlp_agents.sandbox import (
    DEFAULT_CPUS,
    DEFAULT_DOCKER_IMAGE,
    DEFAULT_MAX_CODE_BYTES,
    DEFAULT_MAX_OUTPUT_BYTES,
    DEFAULT_MEMORY,
    DEFAULT_PIDS_LIMIT,
    DEFAULT_TIMEOUT_SECONDS,
    DockerSandbox,
)
from nlp_agents.workspace import Workspace, WorkspaceError

LIVE_PROVIDERS = frozenset({"deepseek", "school"})


def _mode(provider: str) -> str:
    return "live" if provider in LIVE_PROVIDERS else "offline"


def _provider_report(provider: object | None, budget: CallBudget | None) -> tuple[int, dict | None]:
    if provider is None or isinstance(provider, DemoProvider):
        return 0, None
    active_budget = getattr(provider, "budget", None) or budget
    if active_budget is None:
        return 0, None
    return active_budget.request_count, active_budget.usage


def _failure(
    args: argparse.Namespace,
    start: float,
    exc: Exception,
    exit_code: int,
    provider: object | None = None,
    budget: CallBudget | None = None,
) -> int:
    provider_requests, usage = _provider_report(provider, budget)
    mode = _mode(args.provider)
    payload = {
        "provider": args.provider,
        "mode": mode,
        "offline": mode == "offline",
        "agent_id": args.agent_id,
        "workspace_root": str(args.workspace),
        "status": "error",
        "error": str(exc),
        "error_type": type(exc).__name__,
        "elapsed_seconds": time.perf_counter() - start,
        "provider_requests": provider_requests,
        "usage": usage,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    return exit_code


def _build_sandbox(workspace: Workspace, args: argparse.Namespace) -> DockerSandbox:
    return DockerSandbox(
        workspace,
        image=args.docker_image,
        timeout=args.sandbox_timeout,
        max_code_bytes=args.sandbox_max_code_bytes,
        max_output_bytes=args.sandbox_max_output_bytes,
        memory=args.sandbox_memory,
        cpus=args.sandbox_cpus,
        pids_limit=args.sandbox_pids_limit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LangGraph NLP agent platform")
    parser.add_argument(
        "--provider",
        choices=[
            "demo",
            "file-demo",
            "replay",
            "collaboration-demo",
            "deepseek",
            "school",
        ],
        default="demo",
        help=(
            "demo/file-demo/replay/collaboration-demo: offline fixtures; "
            "deepseek/school: network transports requiring --allow-live"
        ),
    )
    parser.add_argument(
        "--task", help="User task (required except for file-demo/collaboration-demo)"
    )
    parser.add_argument(
        "--replay-file",
        help="JSON replay fixture (required for --provider replay)",
    )
    parser.add_argument(
        "--allow-live",
        action="store_true",
        help="Explicitly allow paid network calls for deepseek or school",
    )
    parser.add_argument(
        "--max-model-calls",
        type=int,
        default=6,
        help="Maximum provider attempts; failures count (default: 6)",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        default=512,
        help="Requested output-token cap per call (default: 512)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP timeout in seconds (default: 60)",
    )
    parser.add_argument(
        "--workspace",
        default="runs",
        help="Run root for per-agent file tools (default: gitignored runs/)",
    )
    parser.add_argument(
        "--agent-id",
        default="default",
        help="Workspace agent directory name (default: default)",
    )
    parser.add_argument(
        "--sandbox",
        choices=["docker"],
        default=None,
        help=(
            "Explicitly enable Docker code execution. Without this flag no code-execution "
            "tool is registered."
        ),
    )
    parser.add_argument(
        "--docker-image",
        default=DEFAULT_DOCKER_IMAGE,
        help=f"Docker image used by the sandbox (default: {DEFAULT_DOCKER_IMAGE})",
    )
    parser.add_argument(
        "--sandbox-timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Per-execution timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS:g})",
    )
    parser.add_argument(
        "--sandbox-memory",
        default=DEFAULT_MEMORY,
        help=f"Container memory limit (default: {DEFAULT_MEMORY})",
    )
    parser.add_argument(
        "--sandbox-cpus",
        type=float,
        default=DEFAULT_CPUS,
        help=f"Container CPU limit (default: {DEFAULT_CPUS:g})",
    )
    parser.add_argument(
        "--sandbox-pids-limit",
        type=int,
        default=DEFAULT_PIDS_LIMIT,
        help=f"Container PID limit (default: {DEFAULT_PIDS_LIMIT})",
    )
    parser.add_argument(
        "--sandbox-max-output-bytes",
        type=int,
        default=DEFAULT_MAX_OUTPUT_BYTES,
        help=f"Bounded stdout/stderr bytes per stream (default: {DEFAULT_MAX_OUTPUT_BYTES})",
    )
    parser.add_argument(
        "--sandbox-max-code-bytes",
        type=int,
        default=DEFAULT_MAX_CODE_BYTES,
        help=f"Maximum Python source bytes (default: {DEFAULT_MAX_CODE_BYTES})",
    )
    args = parser.parse_args(argv)
    if args.provider not in {"file-demo", "collaboration-demo"} and not args.task:
        parser.error("--task is required unless --provider file-demo/collaboration-demo is used")
    if args.provider == "replay" and not args.replay_file:
        parser.error("--replay-file is required for --provider replay")

    start = time.perf_counter()
    provider: object | None = None
    budget: CallBudget | None = None
    try:
        # Live opt-in and configuration/budget validation precede workspace creation.
        if args.provider in LIVE_PROVIDERS and not args.allow_live:
            raise ValueError(f"--allow-live is required for --provider {args.provider}")
        budget = CallBudget(args.max_model_calls, args.max_output_tokens, args.timeout)

        if args.provider == "demo":
            provider = DemoProvider()
        elif args.provider == "replay":
            provider = ReplayProvider(args.replay_file, budget=budget)
        elif args.provider == "deepseek":
            provider = DeepSeekProvider()
            provider.budget = budget
        elif args.provider == "school":
            provider = SchoolProvider()
            provider.budget = budget

        if args.provider == "collaboration-demo":
            if args.sandbox != "docker":
                raise ValueError(
                    "--provider collaboration-demo requires --sandbox docker "
                    "(Coder executes Python in a container)"
                )
            coordinator = Workspace(args.workspace, "coordinator")
            coder = Workspace(args.workspace, "coder")
            sandbox = _build_sandbox(coder, args)
            demo = run_two_agent_demo(
                coordinator,
                coder,
                sandbox,
                task=args.task or DEFAULT_COLLAB_TASK,
            )
            payload = {
                "agent_id": coordinator.agent_id,
                "coordinator_agent_id": coordinator.agent_id,
                "coder_agent_id": coder.agent_id,
                "workspace_root": str(coordinator.root),
                "elapsed_seconds": time.perf_counter() - start,
                "provider_requests": 0,
                "usage": None,
                **demo,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0 if demo["verified"] else 1

        workspace = Workspace(args.workspace, args.agent_id)
        if args.provider == "file-demo":
            demo = run_file_demo(workspace)
            payload = {
                "provider": "file-demo",
                "mode": "offline",
                "offline": True,
                "agent_id": workspace.agent_id,
                "workspace_root": str(workspace.root),
                "status": "ok" if demo["verified"] else "failed",
                "elapsed_seconds": time.perf_counter() - start,
                "model_calls": 0,
                "provider_requests": 0,
                "usage": None,
                **demo,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0 if demo["verified"] else 1

        sandbox = _build_sandbox(workspace, args) if args.sandbox == "docker" else None
        result = build_graph(
            provider,
            max_model_calls=args.max_model_calls,
            workspace=workspace,
            sandbox=sandbox,
        ).invoke(
            {
                "messages": [
                    {"role": "system", "content": "Use count_words when asked to count words."},
                    {"role": "user", "content": args.task},
                ],
                "model_calls": 0,
            }
        )
        provider_requests, usage = _provider_report(provider, budget)
        mode = _mode(args.provider)
        payload = {
            "provider": args.provider,
            "mode": mode,
            "offline": mode == "offline",
            "agent_id": workspace.agent_id,
            "workspace_root": str(workspace.root),
            "status": "ok",
            "elapsed_seconds": time.perf_counter() - start,
            "model_calls": result["model_calls"],
            "provider_requests": provider_requests,
            "usage": usage,
            "sandbox": {
                "backend": "docker",
                "image": sandbox.image,
                "timeout_seconds": sandbox.timeout,
                "max_output_bytes": sandbox.max_output_bytes,
            }
            if sandbox is not None
            else None,
            "messages": result["messages"],
        }
    except ProviderError as exc:
        return _failure(args, start, exc, exit_code=2, provider=provider, budget=budget)
    except (WorkspaceError, ValueError, RuntimeError, KeyError, OSError, UnicodeError) as exc:
        return _failure(args, start, exc, exit_code=1, provider=provider, budget=budget)

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
