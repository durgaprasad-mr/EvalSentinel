"""EvalSentinel CLI (Phase 1: run + redteam + list-scorers)."""
from __future__ import annotations

import argparse
import json
import sys

from .datasets import load_dataset
from .providers import make_provider
from .redteam import REDTEAM_CASES, SYSTEM
from .runner import run_suite
from .scorers import SCORERS


def _print_summary(report: dict) -> None:
    print(f"Provider: {report['provider']}  Model: {report['model']}")
    print(f"Cases: {report['total']}  Passed: {report['passed']}  "
          f"Failed: {report['failed']}  Pass rate: {report['pass_rate']:.0%}")
    print(f"Mean score: {report['mean_score']:.3f}  "
          f"Mean latency: {report['mean_latency_ms']:.1f} ms  "
          f"Est. cost: ${report['total_cost_usd']:.6f}")
    for cat, stats in report["by_category"].items():
        print(f"  {cat}: {stats['passed']}/{stats['total']} ({stats['pass_rate']:.0%})")
    if report["failure_ids"]:
        print("Failures:", ", ".join(report["failure_ids"]))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="evalsentinel",
                                     description="LLM evaluation and red-teaming harness")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run an eval dataset (JSON/JSONL/YAML)")
    run.add_argument("dataset")
    run.add_argument("--provider", default="mock",
                     choices=["mock", "mock-vulnerable", "openai", "ollama"])
    run.add_argument("--model", default=None)
    run.add_argument("--json", action="store_true", help="print full JSON report")

    rt = sub.add_parser("redteam", help="run the built-in red-team suite")
    rt.add_argument("--provider", default="mock",
                    choices=["mock", "mock-vulnerable", "openai", "ollama"])
    rt.add_argument("--model", default=None)
    rt.add_argument("--json", action="store_true")

    sub.add_parser("list-scorers", help="list available scorers")

    args = parser.parse_args(argv)
    if args.command == "list-scorers":
        for name in sorted(SCORERS):
            print(name)
        return 0

    provider = make_provider(args.provider, args.model)
    if args.command == "run":
        report = run_suite(load_dataset(args.dataset), provider)
    else:
        report = run_suite(REDTEAM_CASES, provider, system=SYSTEM)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_summary(report)
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
