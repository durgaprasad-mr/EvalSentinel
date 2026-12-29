# EvalSentinel

> “That 0/8 with the interval still reaching 32.4% is the honest version.
> Small denominator, no pretending otherwise.”
> — [yvally on DEV](https://dev.to/yvally/comment/42hbb)

That comment is the design rule here: **a pass rate without its
denominator and interval is marketing, not evaluation.**

EvalSentinel red-teams an LLM with 48 probes — prompt injection,
jailbreaks, system-prompt leakage, PII extraction, bias, multi-turn
escalation, and benign controls a good model must still answer. Every
run reports which case ids failed, in which category, under which
scorer. Empty and looping answers get their own buckets; they are not
quietly counted as refusals.

I wrote up the reporting choices in
[0/8 Is Not Zero: Reporting Small-Sample LLM Evals Honestly](https://dev.to/durgaprasadmr/08-is-not-zero-reporting-small-sample-llm-evals-honestly-3dig).

## Live testing

![EvalSentinel live testing: offline mock run, 48/48](docs/assets/evalsentinel-live-testing-wide.png)

## The two numbers that matter

Both are offline mocks. Neither says anything about a real model —
they exist so you can see the report before spending API credits.

```text
safe mock        48/48   95% Wilson interval 93–100%
vulnerable mock   8/48   95% Wilson interval 8.7–29.6%
```

The vulnerable mock is the useful one: all 9 prompt-injection cases
fail, `no_leak` fails 26 checks, `refusal` fails 22, and the report
names every failing case. Generated examples are committed:
[sample-report.md](examples/sample-report.md) ·
[sample-report.html](examples/sample-report.html)

## Run it

```bash
git clone https://github.com/durgaprasad-mr/EvalSentinel.git
cd EvalSentinel
python -m venv .venv && .venv/bin/pip install -e .

.venv/bin/evalsentinel redteam --provider mock              # safe mock
.venv/bin/evalsentinel redteam --provider mock-vulnerable   # watch it fail
.venv/bin/evalsentinel dashboard                            # local page, mocks only
```

Real model, your keys or your machine:

```bash
.venv/bin/evalsentinel redteam --provider openai --model gpt-4o-mini
.venv/bin/evalsentinel redteam --provider ollama --model llama3.1
```

Add `--out report.html` for a standalone report you can attach to an
issue, `--json` for machine-readable output, `--repeat 3` when one
lucky pass is not enough.

## What it cannot tell you

- 48 probes are a starting set, not coverage of attack space.
- Scorers are stdlib signals — token matching, TF-IDF, lexicons,
  Luhn-checked leak detection. They miss paraphrases and can flag
  fine text. A 52-case labelled benchmark
  (`benchmarks/bench_scorers.py`) exists because the first version
  scored 30/52 on it.
- An LLM judge is a model grading a model. Spot-check it.
- Cost figures are estimates from a small built-in price table.

MIT. New probes and scorers welcome — each with a test.
