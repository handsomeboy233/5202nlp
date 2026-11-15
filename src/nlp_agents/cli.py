"""CLI entry point for offline demos, replay fixtures and explicit live adapters."""

import argparse
import json
import sys
import time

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LangGraph NLP agent platform")
    parser.add_argument(
        "--provider",
        choices=["demo", "file-demo", "replay", "deepseek", "school"],
        default="demo",
        help=(
            "demo/file-demo/replay: offline fixtures; deepseek/school: network transports "
            "requiring --allow-live"
        ),
    )
    parser.add_argument("--task", help="User task (required except for file-demo)")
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
    args = parser.parse_args(argv)
    if args.provider != "file-demo" and not args.task:
        parser.error("--task is required unless --provider file-demo is used")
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

        result = build_graph(
            provider,
            max_model_calls=args.max_model_calls,
            workspace=workspace,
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
