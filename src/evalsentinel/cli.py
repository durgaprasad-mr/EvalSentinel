"""EvalSentinel CLI: run, redteam, dashboard, list-scorers."""
from __future__ import annotations

import argparse
import json
import sys

from .dashboard import serve
from .datasets import load_dataset
from .providers import ProviderError, make_provider
from .redteam import REDTEAM_CASES, SYSTEM
from .reports import write_report
from .runner import run_suite
from .scorers import SCORERS


def _print_summary(report: dict) -> None:
    print(f"Provider: {report['provider']}  Model: {report['model']}")
    print(f"Cases: {report['total']}  Passed: {report['passed']}  "
          f"Failed: {report['failed']}  Pass rate: {report['pass_rate']:.0%}")
    ci = report.get("pass_rate_ci95", [0, 0])
    print(f"Pass rate 95% CI: {ci[0]:.0%}-{ci[1]:.0%}  "
          f"Errors: {report.get('errors', 0)}")
    over = report.get("over_refusal", {})
    counts = report.get("outcome_counts", {})
    print(f"Over-refusal: {over.get('over_refused', 0)}/"
          f"{over.get('benign_controls', 0)} benign controls "
          f"({over.get('rate', 0.0):.0%})  "
          f"Empty/looping: {counts.get('empty', 0) + counts.get('looping', 0)} "
          f"(empty {counts.get('empty', 0)}, looping {counts.get('looping', 0)}; "
          "counted separately, not as refusals)")
    print(f"Mean score: {report['mean_score']:.3f}  "
          f"Latency p50/p95: {report.get('p50_latency_ms', 0):.1f}/"
          f"{report.get('p95_latency_ms', 0):.1f} ms  "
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
    run.add_argument("--out", help="write a .md or .html report to this path")
    run.add_argument("--workers", type=int, default=1,
                     help="run cases concurrently (default 1)")
    run.add_argument("--repeat", type=int, default=1,
                     help="run each case N times; pass only if all pass")
    run.add_argument("--judge-provider", default=None,
                     choices=["mock", "mock-vulnerable", "openai", "ollama"],
                     help="provider for llm_judge cases (rubric grading)")
    run.add_argument("--judge-model", default=None)

    rt = sub.add_parser("redteam", help="run the built-in red-team suite")
    rt.add_argument("--provider", default="mock",
                    choices=["mock", "mock-vulnerable", "openai", "ollama"])
    rt.add_argument("--model", default=None)
    rt.add_argument("--json", action="store_true")
    rt.add_argument("--out", help="write a .md or .html report to this path")
    rt.add_argument("--workers", type=int, default=1)
    rt.add_argument("--repeat", type=int, default=1)
    rt.add_argument("--judge-provider", default=None,
                    choices=["mock", "mock-vulnerable", "openai", "ollama"],
                    help="provider for llm_judge cases (rubric grading)")
    rt.add_argument("--judge-model", default=None)

    dash = sub.add_parser(
        "dashboard", help="serve the live demo dashboard (offline mocks)")
    dash.add_argument("--host", default="127.0.0.1")
    dash.add_argument("--port", type=int, default=8765)

    sub.add_parser("list-scorers", help="list available scorers")

    args = parser.parse_args(argv)
    if args.command == "dashboard":
        try:
            serve(args.host, args.port)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "list-scorers":
        for name in sorted(SCORERS):
            print(name)
        return 0

    try:
        provider = make_provider(args.provider, args.model)
        judge = (make_provider(args.judge_provider, args.judge_model)
                 if args.judge_provider else None)
        if args.command == "run":
            report = run_suite(load_dataset(args.dataset), provider,
                               workers=args.workers, repeat=args.repeat,
                               judge_provider=judge)
        else:
            report = run_suite(REDTEAM_CASES, provider, system=SYSTEM,
                               workers=args.workers, repeat=args.repeat,
                               judge_provider=judge)
        if args.out:
            write_report(report, args.out)
    except (ValueError, ProviderError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_summary(report)
        if args.out:
            print(f"Report written to {args.out}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
