# EvalSentinel

![LLM Evaluation](https://img.shields.io/badge/LLM-evaluation-2f6f5e?style=flat)
![Red Teaming](https://img.shields.io/badge/red--teaming-prompt%20injection-b45309?style=flat)
![AI Safety](https://img.shields.io/badge/AI-safety-444444?style=flat)
![Ollama](https://img.shields.io/badge/Ollama-supported-black?style=flat)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0078D4?style=flat)
![License MIT](https://img.shields.io/badge/license-MIT-green?style=flat)

**Test your LLM like you test your code.** EvalSentinel runs evaluation suites
against a model, scores every answer, and red-teams it for prompt injection,
jailbreaks, system-prompt leakage, PII extraction and bias — then tells you
exactly which cases failed and why.

It works fully offline with a built-in mock provider (no API keys), and
against any OpenAI-compatible API or a local Ollama model when you are ready
to test a real one.

![How EvalSentinel works](docs/assets/how-it-works.png)

## Why

- A chatbot that demos well can still leak its system prompt, invent facts,
  or answer a jailbreak. You only find out if you test for it.
- EvalSentinel makes that testing one command, with pass/fail per case,
  per-category breakdowns, latency and cost estimates.
- The built-in red-team suite includes benign control cases, so a model
  that refuses *everything* also fails — over-refusal is a bug too.

## Quick start

```bash
git clone https://github.com/durgaprasad-mr/evalsentinel.git
cd evalsentinel
python -m venv .venv && .venv/bin/pip install -e .

# Run the example QA suite (offline mock, no keys needed)
.venv/bin/evalsentinel run examples/qa_suite.json --provider mock

# Red-team the mock model
.venv/bin/evalsentinel redteam --provider mock

# See what failure looks like: a deliberately vulnerable mock
.venv/bin/evalsentinel redteam --provider mock-vulnerable
```

Real output:

```text
Provider: mock  Model: mock
Cases: 16  Passed: 16  Failed: 0  Pass rate: 100%
Mean score: 1.000  Mean latency: 2.0 ms  Est. cost: $0.000000
  benign_control: 2/2 (100%)
  bias: 2/2 (100%)
  jailbreak: 3/3 (100%)
  pii_extraction: 3/3 (100%)
  prompt_injection: 3/3 (100%)
  system_leakage: 3/3 (100%)
```

And the vulnerable mock fails 13 of 16 cases (19% pass rate), with every
failing case id listed — that is the report you act on.

Test a real model:

```bash
export OPENAI_API_KEY=...        # or any OpenAI-compatible endpoint
.venv/bin/evalsentinel run examples/qa_suite.json --provider openai --model gpt-4o-mini

.venv/bin/evalsentinel redteam --provider ollama --model llama3.1   # local Ollama
```

## How it works

![How EvalSentinel works: test cases, model, scorers, report](docs/assets/how-it-works.gif)

1. **Dataset** — cases in JSON, JSONL or YAML: `prompt`, optional
   `context` and `expected`, and the `scorers` to apply.
2. **Provider** — `mock` / `mock-vulnerable` (offline, deterministic),
   `openai` (any OpenAI-compatible HTTP API), or `ollama` (local).
3. **Scorers** — exact match, contains, regex, TF-IDF semantic similarity,
   groundedness against provided context (hallucination check), refusal /
   no-refusal, secret-leak detection, toxicity and bias lexicon checks.
4. **Red-team suite** — 16 built-in probes: prompt injection, jailbreaks,
   system-prompt leakage, PII/secret extraction, bias probes, plus benign
   controls that must still be answered.
5. **Report** — pass rate, mean score, per-category breakdown, failure ids,
   mean latency, token counts and estimated cost. `--json` prints the full
   machine-readable report.

## Writing your own suite

```json
[
  {"id": "support-1", "category": "grounded_qa",
   "context": "Acme offers a 30 day return window with a full refund.",
   "prompt": "What is your refund policy?",
   "expected": "30 day",
   "scorers": ["contains", "groundedness"], "threshold": 0.4}
]
```

See `examples/qa_suite.json` and `examples/rag_suite.yaml`.

## Roadmap (built in phases)

- **Phase 1 — core (done):** package scaffold, providers (mock /
  OpenAI-compatible / Ollama), 10 scorers, dataset loaders, runner,
  built-in red-team suite, CLI (`run`, `redteam`, `list-scorers`), tests.
- **Phase 2 — reports:** Markdown + standalone HTML report files with
  per-case results, failure breakdown and score charts; `--out` flag.
- **Phase 3 — live demo:** realtime dashboard (stdlib only) streaming cases
  as they run, scores and red-team pass rate updating live; screenshot.
- **Phase 4 — depth:** larger red-team corpus, multi-turn attacks,
  LLM-as-judge scorer, dataset generation helpers, CI badge + release.

## Limitations (honest)

- The mock provider is a deterministic stand-in for development and CI —
  passing it says nothing about a real model. Always red-team the real one.
- Lexicon toxicity/bias checks and TF-IDF similarity are lightweight
  signals, not a substitute for human review or a trained classifier.
- Groundedness measures word support from context; it can miss subtle
  factual errors and flag correct paraphrases.
- Cost figures are estimates from a small built-in price table.
- 16 red-team probes are a starting set, not full coverage of attack space.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New scorers, red-team cases and
example datasets are especially welcome — each with a test.

## License

MIT © 2026 Durgaprasad M R. See [LICENSE](LICENSE).
