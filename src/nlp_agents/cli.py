"""Minimal CLI: uv run nlp-agents --provider demo --task 'hello world'."""

import argparse
import json
import sys
import time

from nlp_agents.graph import build_graph
from nlp_agents.providers import DeepSeekProvider, DemoProvider


def main():
    parser = argparse.ArgumentParser(description="LangGraph foundation smoke run")
    parser.add_argument("--provider", choices=["demo", "deepseek"], default="demo")
    parser.add_argument("--task", required=True)
    args = parser.parse_args()
    start = time.perf_counter()
    try:
        provider = DemoProvider() if args.provider == "demo" else DeepSeekProvider()
        result = build_graph(provider).invoke(
            {
                "messages": [
                    {"role": "system", "content": "Use count_words when asked to count words."},
                    {"role": "user", "content": args.task},
                ],
                "model_calls": 0,
            }
        )
    except (ValueError, RuntimeError, KeyError) as exc:
        print(f"Run failed: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "provider": args.provider,
                "elapsed_seconds": time.perf_counter() - start,
                "model_calls": result["model_calls"],
                "messages": result["messages"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0
