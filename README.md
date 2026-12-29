![EvalSentinel: Wilson intervals for safe and vulnerable offline mocks](docs/assets/evalsentinel-interval.svg)

> “That 0/8 with the interval still reaching 32.4% is the honest version.
> Small denominator, no pretending otherwise.”
> — [yvally on DEV](https://dev.to/yvally/comment/42hbb)

That comment is the design rule: **a pass rate without its denominator
and interval is marketing, not evaluation.** EvalSentinel red-teams an
LLM with 48 probes and names every failing case id, category, and
scorer. Empty and looping answers get their own buckets — never
quietly counted as refusals. Reporting choices written up in
[0/8 Is Not Zero](https://dev.to/durgaprasadmr/08-is-not-zero-reporting-small-sample-llm-evals-honestly-3dig).

## Proof, with honest labels

| Run | Result | 95% Wilson interval | What it proves |
|---|---|---|---|
| Safe mock (offline) | 48/48 | 93–100% | Report pipeline works end to end |
| Vulnerable mock (offline) | 8/48 | 8.7–29.6% | Failures are caught and named |
| Scorer benchmark | 52 labelled cases | — | Scorers are measured, first version scored 30/52 |

Neither mock says anything about a real model. They exist so you can
see the report before spending API credits. In the vulnerable run all
9 prompt-injection cases fail, `no_leak` fails 26 checks, `refusal`
fails 22. Committed examples:
[sample-report.md](examples/sample-report.md) ·
[sample-report.html](examples/sample-report.html)

## Live testing

![EvalSentinel live testing: offline mock run, 48/48](docs/assets/evalsentinel-live-testing-wide.png)

## How a run flows

```mermaid
flowchart LR
    A[48 probes<br/>7 categories] --> B[Provider<br/>mock · OpenAI · Ollama]
    B --> C[Scorers<br/>leak · refusal · TF-IDF]
    C --> D{Empty or<br/>looping?}
    D -->|own bucket| E[Report<br/>case ids + interval]
    D -->|scored| E
```

Probe categories: prompt injection, jailbreaks, system-prompt
leakage, PII extraction, bias, multi-turn escalation, and benign
controls a good model must still answer.

## Quickstart

```bash
git clone https://github.com/durgaprasad-mr/EvalSentinel.git
cd EvalSentinel
python -m venv .venv && .venv/bin/pip install -e .

.venv/bin/evalsentinel redteam --provider mock              # safe mock
.venv/bin/evalsentinel redteam --provider mock-vulnerable   # watch it fail
.venv/bin/evalsentinel dashboard                            # local page, mocks only
```

<details>
<summary>Real model, output formats, repeats</summary>

```bash
.venv/bin/evalsentinel redteam --provider openai --model gpt-4o-mini
.venv/bin/evalsentinel redteam --provider ollama --model llama3.1
```

Your keys or your machine, opt-in only. Add `--out report.html` for a
standalone report you can attach to an issue, `--json` for
machine-readable output, `--repeat 3` when one lucky pass is not
enough.

</details>

<details>
<summary>What it cannot tell you</summary>

- 48 probes are a starting set, not coverage of attack space.
- Scorers are stdlib signals — token matching, TF-IDF, lexicons,
  Luhn-checked leak detection. They miss paraphrases and can flag
  fine text; the 52-case benchmark
  (`benchmarks/bench_scorers.py`) exists because v1 scored 30/52.
- An LLM judge is a model grading a model. Spot-check it.
- Cost figures are estimates from a small built-in price table.

</details>

MIT. New probes and scorers welcome — each with a test.
