"""CLI entry point for the offline demo, file demo and DeepSeek adapter."""

import argparse
import json
import sys
import time

from nlp_agents.file_demo import run_file_demo
from nlp_agents.graph import build_graph
from nlp_agents.providers import DeepSeekProvider, DemoProvider, ProviderError
from nlp_agents.workspace import Workspace, WorkspaceError


def _failure(args: argparse.Namespace, start: float, exc: Exception, exit_code: int) -> int:
    payload = {
        "provider": args.provider,
        "agent_id": args.agent_id,
        "workspace_root": str(args.workspace),
        "status": "error",
        "error": str(exc),
        "error_type": type(exc).__name__,
        "elapsed_seconds": time.perf_counter() - start,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LangGraph NLP agent platform")
    parser.add_argument(
        "--provider",
        choices=["demo", "file-demo", "deepseek"],
        default="demo",
        help="demo: offline model fixture; file-demo: offline file tools; deepseek: HTTP API",
    )
    parser.add_argument("--task", help="User task (required for demo and deepseek)")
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

    start = time.perf_counter()
    try:
        workspace = Workspace(args.workspace, args.agent_id)
        if args.provider == "file-demo":
            demo = run_file_demo(workspace)
            payload = {
                "provider": "file-demo",
                "agent_id": workspace.agent_id,
                "workspace_root": str(workspace.root),
                "status": "ok" if demo["verified"] else "failed",
                "elapsed_seconds": time.perf_counter() - start,
                "model_calls": 0,
                **demo,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0 if demo["verified"] else 1

        provider = DemoProvider() if args.provider == "demo" else DeepSeekProvider()
        result = build_graph(provider, workspace=workspace).invoke(
            {
                "messages": [
                    {"role": "system", "content": "Use count_words when asked to count words."},
                    {"role": "user", "content": args.task},
                ],
                "model_calls": 0,
            }
        )
        payload = {
            "provider": args.provider,
            "agent_id": workspace.agent_id,
            "workspace_root": str(workspace.root),
            "status": "ok",
            "elapsed_seconds": time.perf_counter() - start,
            "model_calls": result["model_calls"],
            "messages": result["messages"],
        }
    except ProviderError as exc:
        return _failure(args, start, exc, exit_code=2)
    except (WorkspaceError, ValueError, RuntimeError, KeyError, OSError, UnicodeError) as exc:
        return _failure(args, start, exc, exit_code=1)

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
