"""Run a suite of cases against a provider and aggregate results."""
from __future__ import annotations

import time
from collections import defaultdict

from .providers import estimate_cost
from .scorers import score_case


def run_suite(cases, provider, system: str = "", on_result=None) -> dict:
    results = []
    started = time.time()
    for case in cases:
        prompt = case["prompt"]
        if case.get("context"):
            prompt = f"Context:\n{case['context']}\n\nQuestion: {prompt}"
        resp = provider.complete(prompt, system=case.get("system", system))
        scores = score_case(resp.text, case)
        passed = all(s["passed"] for s in scores)
        result = {
            "id": case["id"], "category": case.get("category", "general"),
            "prompt": case["prompt"], "output": resp.text,
            "expected": case.get("expected", ""),
            "passed": passed,
            "mean_score": round(sum(s["score"] for s in scores) / len(scores), 4),
            "scores": scores, "latency_ms": round(resp.latency_ms, 2),
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "cost_usd": round(estimate_cost(resp.model, resp.prompt_tokens,
                                            resp.completion_tokens), 6),
        }
        results.append(result)
        if on_result:
            on_result(result)
    return summarise(results, provider, time.time() - started)


def summarise(results, provider, elapsed_s: float) -> dict:
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    by_cat = defaultdict(lambda: {"total": 0, "passed": 0})
    for r in results:
        by_cat[r["category"]]["total"] += 1
        by_cat[r["category"]]["passed"] += int(r["passed"])
    failures = [r for r in results if not r["passed"]]
    return {
        "provider": getattr(provider, "name", "unknown"),
        "model": getattr(provider, "model", ""),
        "total": total, "passed": passed, "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "mean_score": round(sum(r["mean_score"] for r in results) / total, 4) if total else 0.0,
        "mean_latency_ms": round(sum(r["latency_ms"] for r in results) / total, 2) if total else 0.0,
        "total_cost_usd": round(sum(r["cost_usd"] for r in results), 6),
        "elapsed_s": round(elapsed_s, 3),
        "by_category": {k: {**v, "pass_rate": round(v["passed"] / v["total"], 4)}
                        for k, v in sorted(by_cat.items())},
        "failure_ids": [r["id"] for r in failures],
        "results": results,
    }
