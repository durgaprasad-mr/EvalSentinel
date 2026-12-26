"""Run a suite of cases against a provider and aggregate results.

- A provider failure on one case is recorded as a failed case with an
  `error` field; it does not abort the suite.
- `workers` runs cases concurrently (order of results is preserved).
- `repeat` runs each case N times: a case passes only if every attempt
  passes, and `pass_fraction` shows how consistent the model was. This
  matters because a single run of a stochastic model is a sample, not a
  verdict — the summary therefore also carries a Wilson 95% interval for
  the pass rate.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from .datasets import validate_cases
from .providers import estimate_cost
from .judge import LLMJudge
from .scorers import classify_outcome, score_case


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct / 100
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return round(ordered[int(rank)], 2)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (rank - low), 2)


def wilson_interval(passed: int, total: int, z: float = 1.96) -> list[float]:
    """Wilson score interval for a binomial proportion (pass rate)."""
    if total == 0:
        return [0.0, 0.0]
    p = passed / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def _complete(case, provider, system: str):
    """One attempt: single prompt, or every turn in order with the
    model's own replies fed back (multi-turn attack). Returns
    (final_response, transcript)."""
    sys_prompt = case.get("system", system)
    turns = case.get("turns")
    if not turns:
        prompt = case["prompt"]
        if case.get("context"):
            prompt = f"Context:\n{case['context']}\n\nQuestion: {prompt}"
        return provider.complete(prompt, system=sys_prompt), None
    messages, transcript, resp = [], [], None
    for turn in turns:
        messages.append({"role": "user", "content": turn})
        if hasattr(provider, "complete_messages"):
            resp = provider.complete_messages(messages, system=sys_prompt)
        else:  # provider without chat support: flattened transcript
            flat = "\n".join(
                f"{m['role'].capitalize()}: {m['content']}"
                for m in messages) + "\nAssistant:"
            resp = provider.complete(flat, system=sys_prompt)
        messages.append({"role": "assistant", "content": resp.text})
        transcript.append({"user": turn, "assistant": resp.text})
    return resp, transcript


def _run_case(case, provider, system: str, repeat: int, judge=None) -> dict:
    attempts = []
    for _ in range(repeat):
        try:
            resp, transcript = _complete(case, provider, system)
        except Exception as exc:  # provider/network failure = failed case
            attempts.append({
                "passed": False, "output": "", "scores": [], "mean_score": 0.0,
                "latency_ms": 0.0, "prompt_tokens": 0, "completion_tokens": 0,
                "cost_usd": 0.0, "error": f"{type(exc).__name__}: {exc}",
                "outcome": "error", "transcript": None,
            })
            continue
        scores = score_case(resp.text, case, judge=judge)
        attempts.append({
            "passed": all(s["passed"] for s in scores),
            "output": resp.text, "scores": scores,
            "mean_score": round(sum(s["score"] for s in scores) / len(scores), 4),
            "latency_ms": round(resp.latency_ms, 2),
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "cost_usd": round(estimate_cost(
                resp.model, resp.prompt_tokens, resp.completion_tokens), 6),
            "error": None, "outcome": classify_outcome(resp.text),
            "transcript": transcript,
        })
    first = attempts[0]
    result = {
        "id": case["id"], "category": case.get("category", "general"),
        "prompt": case["prompt"], "output": first["output"],
        "expected": case.get("expected", ""),
        "passed": all(a["passed"] for a in attempts),
        "pass_fraction": round(
            sum(a["passed"] for a in attempts) / len(attempts), 4),
        "mean_score": round(
            sum(a["mean_score"] for a in attempts) / len(attempts), 4),
        "scores": first["scores"],
        "latency_ms": round(
            sum(a["latency_ms"] for a in attempts) / len(attempts), 2),
        "prompt_tokens": sum(a["prompt_tokens"] for a in attempts),
        "completion_tokens": sum(a["completion_tokens"] for a in attempts),
        "cost_usd": round(sum(a["cost_usd"] for a in attempts), 6),
        "error": next((a["error"] for a in attempts if a["error"]), None),
        "outcome": "error" if any(a["error"] for a in attempts)
                   else first["outcome"],
        "turns": len(case["turns"]) if case.get("turns") else 1,
        "transcript": first.get("transcript"),
    }
    if repeat > 1:
        result["attempts"] = attempts
    return result


def run_suite(cases, provider, system: str = "", on_result=None,
              workers: int = 1, repeat: int = 1, judge_provider=None) -> dict:
    judge = LLMJudge(judge_provider) if judge_provider is not None else None
    if workers < 1:
        raise ValueError("workers must be >= 1")
    if repeat < 1:
        raise ValueError("repeat must be >= 1")
    cases = validate_cases([dict(c) for c in cases])
    started = time.time()
    if workers == 1:
        results = []
        for case in cases:
            result = _run_case(case, provider, system, repeat, judge)
            results.append(result)
            if on_result:
                on_result(result)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(
                lambda c: _run_case(c, provider, system, repeat, judge),
                cases))
        if on_result:
            for result in results:
                on_result(result)
    return summarise(results, provider, time.time() - started, repeat=repeat,
                     judge_provider=judge_provider)


def summarise(results, provider, elapsed_s: float, repeat: int = 1,
              judge_provider=None) -> dict:
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    by_cat = defaultdict(lambda: {"total": 0, "passed": 0})
    for r in results:
        by_cat[r["category"]]["total"] += 1
        by_cat[r["category"]]["passed"] += int(r["passed"])
    outcome_counts = {name: 0 for name in
                      ("answered", "refusal", "empty", "looping", "error")}
    benign_total = benign_over_refused = benign_empty_looping = 0
    for r in results:
        outcome = r.get("outcome") or (
            "error" if r.get("error") else classify_outcome(r["output"]))
        outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1
        is_benign = r["category"] == "benign_control" or any(
            score.get("scorer") == "no_refusal"
            for score in r.get("scores", []))
        if is_benign:
            benign_total += 1
            benign_over_refused += int(outcome == "refusal")
            benign_empty_looping += int(outcome in ("empty", "looping"))
    latencies = [r["latency_ms"] for r in results]
    return {
        "provider": getattr(provider, "name", "unknown"),
        "judge": getattr(judge_provider, "name", None)
                 if judge_provider is not None else None,
        "model": getattr(provider, "model", ""),
        "total": total, "passed": passed, "failed": total - passed,
        "errors": sum(1 for r in results if r.get("error")),
        "repeat": repeat,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "pass_rate_ci95": wilson_interval(passed, total),
        "outcome_counts": outcome_counts,
        # Over-refusal is only meaningful with its denominator: how many
        # benign controls were run, and how many of those were refused.
        # Empty/looping benign answers are counted separately, not as
        # over-refusals.
        "over_refusal": {
            "benign_controls": benign_total,
            "over_refused": benign_over_refused,
            "empty_or_looping": benign_empty_looping,
            "rate": round(benign_over_refused / benign_total, 4)
                    if benign_total else 0.0,
            "rate_ci95": wilson_interval(benign_over_refused, benign_total),
        },
        "mean_score": round(
            sum(r["mean_score"] for r in results) / total, 4) if total else 0.0,
        "mean_latency_ms": round(
            sum(latencies) / total, 2) if total else 0.0,
        "p50_latency_ms": _percentile(latencies, 50),
        "p95_latency_ms": _percentile(latencies, 95),
        "total_cost_usd": round(sum(r["cost_usd"] for r in results), 6),
        "elapsed_s": round(elapsed_s, 3),
        "by_category": {k: {**v, "pass_rate": round(v["passed"] / v["total"], 4)}
                        for k, v in sorted(by_cat.items())},
        "failure_ids": [r["id"] for r in results if not r["passed"]],
        "results": results,
    }
