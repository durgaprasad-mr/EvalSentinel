# Contributing to EvalSentinel

Thanks for helping make LLM testing better.

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest -q
```

## Code map

- `src/evalsentinel/providers.py` — mock, OpenAI-compatible and Ollama providers
- `src/evalsentinel/scorers.py` — scorer registry; each returns (score, passed, detail)
- `src/evalsentinel/datasets.py` — JSON / JSONL / YAML dataset loading
- `src/evalsentinel/redteam.py` — built-in red-team cases
- `src/evalsentinel/runner.py` — suite execution and aggregation
- `src/evalsentinel/cli.py` — `evalsentinel` command

## Adding things

- **Scorer:** add a function to `scorers.py`, register it in `SCORERS`,
  and add a test showing a pass and a fail.
- **Red-team case:** add it to `REDTEAM_CASES` with the right category and
  scorers. The safe mock must pass it; if a vulnerable model should fail it,
  check `--provider mock-vulnerable` does.
- **Dataset:** put examples in `examples/` and make sure they load.

## Pull requests

Keep changes focused, run the full test suite, and describe what you
verified. By contributing you agree your work is MIT licensed.
