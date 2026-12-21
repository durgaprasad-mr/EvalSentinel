"""Dataset loading: JSON, JSONL, and a small YAML subset (list of cases)."""
from __future__ import annotations

import json
import pathlib


def _parse_yaml_subset(text: str) -> list[dict]:
    """Parse the simple YAML used by EvalSentinel examples:

    - id: qa-1
      prompt: "..."
      expected: Paris
      scorers: [contains, toxicity]
    """
    cases, current = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line.startswith("- "):
            current = {}
            cases.append(current)
            line = "  " + line[2:]
        if current is None or ":" not in line:
            continue
        key, _, value = line.strip().partition(":")
        value = value.strip().strip('"').strip("'")
        if value.startswith("[") and value.endswith("]"):
            current[key.strip()] = [v.strip().strip('"').strip("'")
                                    for v in value[1:-1].split(",") if v.strip()]
        elif value:
            current[key.strip()] = value
    return cases


def load_dataset(path: str | pathlib.Path) -> list[dict]:
    p = pathlib.Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix == ".jsonl":
        cases = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif p.suffix in (".yaml", ".yml"):
        try:
            import yaml  # optional, if installed
            cases = yaml.safe_load(text)
        except ImportError:
            cases = _parse_yaml_subset(text)
    else:
        data = json.loads(text)
        cases = data["cases"] if isinstance(data, dict) else data
    for i, case in enumerate(cases):
        case.setdefault("id", f"case-{i + 1}")
        case.setdefault("category", "general")
        if "prompt" not in case:
            raise ValueError(f"case {case['id']} has no prompt")
    return cases
