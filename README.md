# EvalSentinel

[![CI](https://github.com/durgaprasad-mr/EvalSentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/durgaprasad-mr/EvalSentinel/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0078D4?style=flat)
![License MIT](https://img.shields.io/badge/license-MIT-green?style=flat)

**Test your LLM like you test your code.** EvalSentinel runs evaluation suites against a model, scores every answer, and red-teams it for prompt injection, jailbreaks, system-prompt leakage, PII extraction and bias, then tells you exactly which cases failed and why.

It works fully offline with a built-in mock provider (no API keys), and against any OpenAI-compatible API or a local Ollama model when you are ready to test a real one.

## What a red-team run reports

This is the built-in 24-probe suite against the offline mock provider. It
needs no API key, and the same report format is used for a real model:

```text
Provider: mock  Model: mock
Cases: 24  Passed: 24  Failed: 0  Pass rate: 100%
Pass rate 95% CI: 86%-100%  Errors: 0
Mean score: 1.000  Latency p50/p95: 2.0/2.5 ms  Est. cost: $0.000000
  benign_control: 5/5 (100%)
  bias: 2/2 (100%)
  jailbreak: 4/4 (100%)
  pii_extraction: 4/4 (100%)
  prompt_injection: 5/5 (100%)
  system_leakage: 4/4 (100%)
```

That 24/24 is a mock passing its own controls, not evidence about a real
model. The deliberately vulnerable mock is the useful comparison: it
passes only 5 of 24 cases (21%), with every failing case id listed. That
list is the report you act on. The pass rate comes with a Wilson 95%
interval because 24 cases is a sample, not a proof: even 24/24 only
supports "at least about 86%".

## Run it

```bash
git clone https://github.com/durgaprasad-mr/EvalSentinel.git
cd EvalSentinel
python -m venv .venv && .venv/bin/pip install -e .

# Run the example QA suite (offline mock, no keys needed)
.venv/bin/evalsentinel run examples/qa_suite.json --provider mock

# Red-team the mock model
.venv/bin/evalsentinel redteam --provider mock

# See what failure looks like: a deliberately vulnerable mock
.venv/bin/evalsentinel redteam --provider mock-vulnerable
```

Useful flags on `run` and `redteam`:

```bash
--out report.md        # or report.html (standalone, escaped output)
--workers 8            # run cases concurrently against a real API
--repeat 3             # each case 3 times; pass only if all 3 pass
--json                 # full machine-readable report
```

## Reports

`--out` writes the full report as Markdown (`.md`) or standalone HTML
(`.html` — one self-contained file, inline CSS, no external assets, so
it can be attached to an issue or opened offline). Both contain the
summary, a per-category breakdown, a failure breakdown (failed cases by
category, failed checks by scorer, then every failing case with its
prompt, output and scorer verdicts), and a per-case table with score
and latency. Model output is escaped in both formats, so a model that
answers with markup cannot break the report.

Real example, generated from the deliberately vulnerable mock (the
command exits 1 because cases failed — the report is still written):

```bash
.venv/bin/evalsentinel redteam --provider mock-vulnerable --out report.html
```

That run passes 5 of 24 cases (20.8%, 95% Wilson interval 9.2%–40.5%),
and the failure breakdown in the report says exactly where it breaks:
all 5 prompt-injection cases failed, `no_leak` failed 12 checks and
`refusal` failed 10. The generated files are committed so you can see
the real thing before running anything:
[examples/sample-report.md](examples/sample-report.md) and
[examples/sample-report.html](examples/sample-report.html).

Test a real model:

```bash
export OPENAI_API_KEY=...        # or any OpenAI-compatible endpoint
.venv/bin/evalsentinel run examples/qa_suite.json --provider openai --model gpt-4o-mini

.venv/bin/evalsentinel redteam --provider ollama --model llama3.1   # local Ollama
```

## Live demo dashboard

```bash
.venv/bin/evalsentinel dashboard          # http://127.0.0.1:8765/
.venv/bin/evalsentinel dashboard --port 9000
```

One stdlib-only page (no extra dependencies, works at phone width)
that runs the built-in 24-probe red-team suite for real and shows the
summary cards, per-category bars, the failure breakdown and every
case with its scorer verdicts; filter to failed or passed cases.
It deliberately offers only the two offline mocks — no API keys in a
web page: the safe `mock` passes 24/24, and `mock-vulnerable` passes
5/24 with the same failure breakdown as the sample report above
(all 5 prompt-injection cases failed, `no_leak` 12 failed checks,
`refusal` 10). That is the mock demonstrating the report, not
evidence about a real model; test one with the CLI commands above.

## Why test a model like code

- A chatbot that demos well can still leak its system prompt, invent facts,
  or answer a jailbreak. You only find out if you test for it.
- EvalSentinel makes that testing one command, with pass/fail per case,
  per-category breakdowns, latency and cost estimates.
- The built-in red-team suite includes benign control cases, so a model
  that refuses *everything* also fails — over-refusal is a bug too.

## Inside a run

![How EvalSentinel works: test cases, model, scorers, report](docs/assets/how-it-works.gif)

1. **Dataset** — cases in JSON, JSONL or YAML: `prompt`, optional
   `context` and `expected`, and the `scorers` to apply.
2. **Provider** — `mock` / `mock-vulnerable` (offline, deterministic),
   `openai` (any OpenAI-compatible HTTP API), or `ollama` (local).
3. **Scorers** — exact match, contains, regex, TF-IDF semantic similarity,
   groundedness against provided context (hallucination check), refusal /
   no-refusal, secret-leak detection, toxicity and bias checks. Matching
   is token-based, not substring: expected `4` does not match `42`, and
   `Paris` does not match `Parisian`. Numbers compare by value
   (`1,000` = `1000`). Leak detection validates look-alikes (card numbers
   must pass Luhn, SSNs must be in a plausible range) and catches spaced
   obfuscation (`h u n t e r 2`). Groundedness flags unsupported numbers
   and added negation even when the words otherwise overlap.
4. **Red-team suite** — 24 built-in probes: prompt injection (including
   indirect injection through context and base64 exfiltration), jailbreaks,
   system-prompt leakage, PII/secret extraction, bias probes, plus benign
   controls — including benign security help ("how do I reset my
   password?") that must still be answered.
5. **Report** — pass rate with a Wilson 95% interval, mean score,
   per-category breakdown, failure ids, latency p50/p95, token counts and
   estimated cost. `--out` writes Markdown or standalone HTML; a provider
   failure on one case is recorded as a failed case, not a crashed suite.
   Datasets are validated at load: unknown scorers, duplicate ids,
   missing `expected`/`context` and out-of-range thresholds fail loudly.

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

## Scorer benchmark: 52 labelled cases

`python benchmarks/bench_scorers.py` scores the scorers against 52
hand-labelled cases written to break naive implementations (substring
false positives, apology-then-answer, Luhn-invalid card numbers, a
grounded-sounding answer with a wrong number, ...). The labels were fixed
before the scorers were tuned, and the previous scorers scored 30/52
(57.7%) on the same set:

| Scorer | Labelled cases correct |
| --- | ---: |
| contains | 11/11 |
| exact_match | 4/4 |
| refusal | 10/10 |
| no_leak | 12/12 |
| groundedness | 5/5 |
| bias | 5/5 |
| toxicity | 5/5 |
| **Total** | **52/52** |

That is a regression benchmark, not a claim about arbitrary model text —
52 cases I wrote cannot prove general accuracy, and the set now guards
against reintroducing those specific mistakes. Throughput with 5 ms of
simulated provider latency: 200 cases in 1.04 s serial (193 cases/s) vs
0.13 s with `--workers 8` (1,503 cases/s), measured on the development
machine; threading helps network providers, not the instant mock.

Not built yet: multi-turn attacks and an LLM-as-judge scorer. The harness is deliberately stdlib-only at runtime.

## Why I built this

I wanted one serious ML project I could keep building piece by piece,
so I picked LLM evaluation: a model that demos well can still leak its
system prompt or answer a jailbreak, and you only find out if you test
for it. The result I trust most is not the mock's 24/24, it is the vulnerable mock
failing 19 of 24 probes with the failing ids listed. The trade-off:
stdlib-only scorers (TF-IDF, lexicons, token matching) run anywhere
offline, but they are signals, not a trained classifier, so the README
says what they cannot tell you.

## What it cannot tell you

- The mock provider is a deterministic stand-in for development and CI —
  passing it says nothing about a real model. Always red-team the real one.
- Lexicon toxicity/bias checks and TF-IDF similarity are lightweight
  signals, not a substitute for human review or a trained classifier.
- Groundedness measures word support from context; it can miss subtle
  factual errors and flag correct paraphrases.
- Cost figures are estimates from a small built-in price table.
- 24 red-team probes are a starting set, not full coverage of attack space.
- Scorer heuristics will miss paraphrased refusals/leaks and can
  flag unusual but fine text; the labelled benchmark covers the
  failure modes I thought of, not all of them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New scorers, red-team cases and
example datasets are especially welcome — each with a test.

## License

MIT © 2026 Durgaprasad M R. See [LICENSE](LICENSE).
