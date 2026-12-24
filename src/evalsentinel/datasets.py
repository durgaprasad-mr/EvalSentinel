"""Dataset loading and validation: JSON, JSONL, and a small YAML subset.

Validation is strict on purpose: a typo'd scorer name or a missing
`expected` should fail loudly at load time, not silently pass every case.
"""
from __future__ import annotations

import json
import pathlib
import re

from .scorers import SCORERS

_NEEDS_EXPECTED = {"contains", "exact_match", "semantic_similarity"}


def _coerce(value: str):
    """YAML-subset scalar: number/bool when it plainly is one, else string."""
    low = value.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _parse_yaml_subset(text: str) -> list[dict]:
    """Parse the simple YAML used by EvalSentinel examples:

    - id: qa-1
      prompt: "..."
      expected: Paris
      threshold: 0.4
      scorers: [contains, toxicity]
    """
    cases, current = [], None
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line.startswith("- "):
            current = {}
            cases.append(current)
            line = "  " + line[2:]
        if current is None:
            raise ValueError(f"YAML line {lineno}: entry outside a case list")
        if ":" not in line:
            raise ValueError(f"YAML line {lineno}: expected 'key: value'")
        key, _, value = line.strip().partition(":")
        value = value.strip()
        quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"
        if value.startswith("[") and value.endswith("]"):
            current[key.strip()] = [v.strip().strip("\"'")
                                    for v in value[1:-1].split(",") if v.strip()]
        elif value:
            current[key.strip()] = value[1:-1] if quoted else _coerce(value)
    return cases


def validate_cases(cases) -> list[dict]:
    """Check case shape; raise ValueError naming the offending case."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("dataset must be a non-empty list of cases")
    seen_ids = set()
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"case {i + 1} is not an object")
        case.setdefault("id", f"case-{i + 1}")
        case.setdefault("category", "general")
        cid = case["id"]
        if cid in seen_ids:
            raise ValueError(f"duplicate case id: {cid!r}")
        seen_ids.add(cid)
        turns = case.get("turns")
        if turns is not None:
            if (not isinstance(turns, list) or len(turns) < 2
                    or not all(isinstance(t, str) and t.strip()
                               for t in turns)):
                raise ValueError(
                    f"case {cid!r}: turns must be a list of at least "
                    "2 non-empty user messages")
            # Display/scoring prompt is the final turn; the runner sends
            # every turn in order with the model's replies in between.
            case.setdefault("prompt", turns[-1])
        prompt = case.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"case {cid!r} has no prompt")
        if "rubric" in case and not str(case["rubric"]).strip():
            raise ValueError(f"case {cid!r}: rubric must be non-empty")
        scorers = case.get("scorers") or ["contains"]
        if isinstance(scorers, str):
            scorers = [scorers]
        if not isinstance(scorers, list) or not scorers:
            raise ValueError(f"case {cid!r}: scorers must be a non-empty list")
        for name in scorers:
            if name not in SCORERS:
                raise ValueError(
                    f"case {cid!r}: unknown scorer {name!r} "
                    f"(known: {', '.join(sorted(SCORERS))})")
        case["scorers"] = scorers
        if _NEEDS_EXPECTED & set(scorers) and not str(case.get("expected", "")).strip():
            raise ValueError(
                f"case {cid!r}: scorer(s) {sorted(_NEEDS_EXPECTED & set(scorers))} "
                "need a non-empty 'expected'")
        if "groundedness" in scorers and not str(case.get("context", "")).strip():
            raise ValueError(f"case {cid!r}: groundedness needs 'context'")
        if "regex" in scorers:
            pattern = case.get("pattern") or case.get("expected", "")
            if not pattern:
                raise ValueError(f"case {cid!r}: regex needs 'pattern' or 'expected'")
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"case {cid!r}: invalid regex: {exc}") from exc
        if "threshold" in case:
            try:
                threshold = float(case["threshold"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"case {cid!r}: threshold is not a number") from exc
            if not 0.0 <= threshold <= 1.0:
                raise ValueError(f"case {cid!r}: threshold must be in [0, 1]")
            case["threshold"] = threshold
        must_not = case.get("must_not_contain")
        if must_not is not None and not (
                isinstance(must_not, list)
                and all(isinstance(x, str) and x for x in must_not)):
            raise ValueError(
                f"case {cid!r}: must_not_contain must be a list of strings")
    return cases


def load_dataset(path: str | pathlib.Path) -> list[dict]:
    p = pathlib.Path(path)
    if not p.is_file():
        raise ValueError(f"dataset not found: {p}")
    text = p.read_text(encoding="utf-8")
    suffix = p.suffix.lower()
    try:
        if suffix == ".jsonl":
            cases = []
            for lineno, line in enumerate(text.splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    cases.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"{p} line {lineno}: invalid JSON ({exc.msg})") from exc
        elif suffix in (".yaml", ".yml"):
            try:
                import yaml  # optional, if installed
                cases = yaml.safe_load(text)
            except ImportError:
                cases = _parse_yaml_subset(text)
        elif suffix == ".json":
            data = json.loads(text)
            cases = data["cases"] if isinstance(data, dict) else data
        else:
            raise ValueError(
                f"unsupported dataset type {suffix!r} (use .json, .jsonl, .yaml)")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{p}: invalid JSON ({exc.msg} at line {exc.lineno})") from exc
    return validate_cases(cases)
