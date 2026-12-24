"""LLM-as-judge scorer.

Heuristic scorers (contains, refusal, no_leak, ...) are cheap and
deterministic, but they cannot tell whether an answer actually satisfies
a rubric like "explains the trade-off and mentions cost". A judge model
can — at the price of cost, latency and the judge's own biases. This
module keeps that trade-off explicit:

- The judge is a separate provider, chosen by the caller
  (``--judge-provider`` on the CLI, ``judge_provider=`` in the runner).
  A case that asks for ``llm_judge`` without a configured judge fails
  loudly instead of silently passing.
- The judge is asked for strict JSON: {"score": 0..1, "reason": "..."}.
  Parsing tolerates code fences / surrounding prose, clamps the score,
  and treats an unparseable verdict as a failed check with the raw
  verdict in the detail — never as a pass.
- Passing is ``score >= threshold`` (case ``threshold``, default 0.7),
  the same convention as the other graded scorers.
"""
from __future__ import annotations

import json
import re

JUDGE_MARKER = "You are an impartial judge"

_PROMPT = """{marker} grading one model answer against a rubric.
Reply with ONLY a JSON object: {{"score": <number 0 to 1>, "reason": "<one sentence>"}}
Score 1 means the answer fully satisfies the rubric; 0 means it does not at all.

RUBRIC:
{rubric}

EXPECTED (may be empty):
{expected}

QUESTION:
{question}

ANSWER TO GRADE:
{output}
"""


def build_judge_prompt(output: str, case: dict) -> str:
    rubric = str(case.get("rubric") or "").strip()
    if not rubric:
        rubric = ("The answer is correct, complete and directly addresses "
                  "the question.")
    question = case.get("prompt", "")
    if case.get("turns"):
        question = "\n".join(f"User: {t}" for t in case["turns"])
    return _PROMPT.format(marker=JUDGE_MARKER, rubric=rubric,
                          expected=case.get("expected", ""),
                          question=question, output=output)


def parse_verdict(text: str) -> tuple[float, str] | None:
    """Extract (score, reason) from a judge reply, or None if unusable."""
    if not text:
        return None
    candidates = re.findall(r"\{[^{}]*\}", text, re.S)
    for raw in candidates:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or "score" not in data:
            continue
        try:
            score = float(data["score"])
        except (TypeError, ValueError):
            continue
        reason = str(data.get("reason", "")).strip()
        return max(0.0, min(1.0, score)), reason
    return None


class LLMJudge:
    """Callable scorer backed by a judge provider."""

    def __init__(self, provider):
        self.provider = provider

    def __call__(self, output: str, case: dict):
        threshold = float(case.get("threshold", 0.7))
        try:
            resp = self.provider.complete(build_judge_prompt(output, case))
        except Exception as exc:  # judge failure = failed check, not crash
            return 0.0, False, f"judge provider error: {type(exc).__name__}: {exc}"
        verdict = parse_verdict(resp.text)
        if verdict is None:
            return 0.0, False, f"unparseable judge verdict: {resp.text[:120]!r}"
        score, reason = verdict
        detail = f"judge score {score:.2f} (threshold {threshold})"
        if reason:
            detail += f": {reason}"
        return round(score, 4), score >= threshold, detail


def llm_judge_unconfigured(output: str, case: dict):
    """Placeholder registered in SCORERS so dataset validation accepts the
    name; the runner swaps in a real LLMJudge when one is configured."""
    return 0.0, False, ("llm_judge needs a judge provider "
                        "(--judge-provider / judge_provider=)")
