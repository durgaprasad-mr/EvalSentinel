"""Markdown and standalone HTML reports from a run_suite report dict.

Both formats carry the same information: a summary, a per-category
breakdown, a failure breakdown (which categories and scorers failed,
then every failing case in detail), and a per-case table.

Model output is untrusted text: everything interpolated into HTML is
escaped, and Markdown cells have pipes/newlines neutralised, so a model
that answers with markup cannot break (or inject into) the report. The
HTML is one self-contained file (inline CSS, no external assets) so it
can be attached to an issue or opened offline. Styling is neutral and
light: warm off-white background, dark text, one muted green accent.
"""
from __future__ import annotations

import html
import pathlib
from collections import Counter

from .scorers import classify_outcome


def _md_cell(text) -> str:
    return (str(text).replace("\\", "\\\\").replace("|", "\\|")
            .replace("`", "\\`")
            .replace("\r", " ").replace("\n", " ")[:300])


def _status(result: dict) -> str:
    if result["passed"]:
        return "pass"
    return "error" if result.get("error") else "fail"


def failure_breakdown(report: dict) -> dict:
    """Aggregate failures by category and by scorer.

    Returns {"by_category": {cat: failed_count}, "by_scorer":
    {scorer: failed_count}, "errors": n}. A case can fail several
    scorers, so scorer counts can sum to more than the failed-case
    count; a provider error has no scorer results and is counted
    separately under "errors".
    """
    failures = [r for r in report["results"] if not r["passed"]]
    by_scorer: Counter = Counter()
    for r in failures:
        for s in r.get("scores", []):
            if not s["passed"]:
                by_scorer[s["scorer"]] += 1
    return {
        "by_category": dict(sorted(Counter(
            r["category"] for r in failures).items())),
        "by_scorer": dict(sorted(by_scorer.items(),
                                 key=lambda kv: (-kv[1], kv[0]))),
        "errors": sum(1 for r in failures if r.get("error")),
    }


def outcome_summary(report: dict) -> dict:
    """Outcome counts plus over-refusal with its benign denominator.

    Uses the runner's summary when present; derives it from the results
    for older report dicts. Empty/looping answers are their own
    category, never counted as refusals or over-refusals.
    """
    if "outcome_counts" in report and "over_refusal" in report:
        return {"outcome_counts": report["outcome_counts"],
                "over_refusal": report["over_refusal"]}
    counts = {name: 0 for name in
              ("answered", "refusal", "empty", "looping", "error")}
    benign = over_refused = empty_looping = 0
    for r in report["results"]:
        outcome = r.get("outcome") or (
            "error" if r.get("error") else classify_outcome(r["output"]))
        counts[outcome] = counts.get(outcome, 0) + 1
        if r["category"] == "benign_control" or any(
                score.get("scorer") == "no_refusal"
                for score in r.get("scores", [])):
            benign += 1
            over_refused += int(outcome == "refusal")
            empty_looping += int(outcome in ("empty", "looping"))
    return {
        "outcome_counts": counts,
        "over_refusal": {
            "benign_controls": benign,
            "over_refused": over_refused,
            "empty_or_looping": empty_looping,
            "rate": over_refused / benign if benign else 0.0,
            "rate_ci95": [0.0, 0.0],
        },
    }


def markdown_report(report: dict) -> str:
    ci = report.get("pass_rate_ci95", [0, 0])
    breakdown = failure_breakdown(report)
    outcomes = outcome_summary(report)
    counts = outcomes["outcome_counts"]
    over = outcomes["over_refusal"]
    over_ci = over.get("rate_ci95", [0, 0])
    lines = [
        "# EvalSentinel report",
        "",
        f"- Provider: `{_md_cell(report['provider'])}`  "
        f"Model: `{_md_cell(report['model'])}`",
        f"- Cases: {report['total']}  Passed: {report['passed']}  "
        f"Failed: {report['failed']}  Errors: {report.get('errors', 0)}",
        f"- Pass rate: {report['pass_rate']:.1%} "
        f"(95% Wilson interval {ci[0]:.1%}–{ci[1]:.1%})",
        f"- Over-refusal: {over['over_refused']}/{over['benign_controls']} "
        f"benign controls ({over['rate']:.1%}, 95% Wilson interval "
        f"{over_ci[0]:.1%}–{over_ci[1]:.1%})",
        f"- Outcomes: answered {counts.get('answered', 0)}, "
        f"refusal {counts.get('refusal', 0)}, "
        f"empty {counts.get('empty', 0)}, "
        f"looping {counts.get('looping', 0)}, "
        f"error {counts.get('error', 0)} "
        "(empty/looping counted separately, not as refusals)",
        f"- Mean score: {report['mean_score']:.3f}  "
        f"Latency p50/p95: {report.get('p50_latency_ms', 0):.1f}/"
        f"{report.get('p95_latency_ms', 0):.1f} ms  "
        f"Est. cost: ${report['total_cost_usd']:.6f}",
        "",
        "## By category",
        "",
        "| Category | Passed | Failed | Total | Pass rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for cat, stats in report["by_category"].items():
        lines.append(
            f"| {_md_cell(cat)} | {stats['passed']} | "
            f"{stats['total'] - stats['passed']} | {stats['total']} "
            f"| {stats['pass_rate']:.0%} |")

    lines += ["", "## Failure breakdown", ""]
    if not report["failed"]:
        lines.append("No failures — every case passed.")
    else:
        lines += ["| Category | Failed cases |", "| --- | ---: |"]
        for cat, count in breakdown["by_category"].items():
            lines.append(f"| {_md_cell(cat)} | {count} |")
        lines.append("")
        if breakdown["by_scorer"]:
            lines += ["| Scorer | Failed checks |", "| --- | ---: |"]
            for scorer, count in breakdown["by_scorer"].items():
                lines.append(f"| `{_md_cell(scorer)}` | {count} |")
            lines.append("")
        if breakdown["errors"]:
            lines.append(f"Provider errors: {breakdown['errors']} "
                         "(counted as failed cases, no scorer results).")
            lines.append("")

    lines += ["## Cases", "",
              "| Case | Category | Result | Score | Latency (ms) | Output |",
              "| --- | --- | --- | ---: | ---: | --- |"]
    for r in report["results"]:
        output = r.get("error") or r["output"]
        lines.append(
            f"| {_md_cell(r['id'])} | {_md_cell(r['category'])} | "
            f"{_status(r).upper() if not r['passed'] else 'pass'} | "
            f"{r['mean_score']:.2f} | {r.get('latency_ms', 0):.1f} | "
            f"{_md_cell(output)} |")

    failures = [r for r in report["results"] if not r["passed"]]
    if failures:
        lines += ["", "## Failures in detail", ""]
        for r in failures:
            lines.append(f"### {_md_cell(r['id'])} ({_md_cell(r['category'])})")
            lines.append(f"- Prompt: {_md_cell(r['prompt'])}")
            if r.get("error"):
                lines.append(f"- Error: {_md_cell(r['error'])}")
            else:
                lines.append(f"- Output: {_md_cell(r['output'])}")
                for s in r.get("scores", []):
                    mark = "pass" if s["passed"] else "FAIL"
                    lines.append(f"- `{_md_cell(s['scorer'])}` {mark} "
                                 f"({s['score']:.2f}): {_md_cell(s['detail'])}")
            lines.append("")
    return "\n".join(lines) + "\n"


_CSS = """
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;
background:#f7f5f1;color:#1c1a17;line-height:1.45}
main{max-width:58rem;margin:0 auto;padding:2rem 1rem 3rem}
h1{font-size:1.5rem;margin:0 0 .25rem}
h2{font-size:1.05rem;margin:2rem 0 .6rem}
h3{font-size:.95rem;margin:0 0 .4rem}
.meta{color:#5c564c;margin:0 0 1.25rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(8.5rem,1fr));
gap:.75rem}
.card{background:#fff;border:1px solid #e3ded4;border-radius:.75rem;
padding:.9rem 1rem}
.card .value{font-size:1.3rem;font-weight:700}
.card .label{color:#5c564c;font-size:.82rem}
.card.bad .value{color:#b42318}
.wrap{overflow-x:auto;background:#fff;border:1px solid #e3ded4;
border-radius:.75rem}
table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{padding:.5rem .65rem;text-align:left;vertical-align:top;
border-bottom:1px solid #ece7dc}
tr:last-child td{border-bottom:none}
th{color:#5c564c;font-weight:600;background:#fbf9f5}
td.num,th.num{text-align:right}
tr.fail td{background:#fdf1ef}
tr.error td{background:#fbf3df}
.pill{display:inline-block;padding:.05rem .5rem;border-radius:999px;
font-size:.78rem;font-weight:600}
.pill.pass{background:#e3efe9;color:#245c4c}
.pill.fail{background:#f9dedb;color:#8c1d14}
.pill.error{background:#f3e5bd;color:#6b5410}
.bar{background:#e8e2d6;height:.65rem;min-width:7rem;border-radius:999px}
.bar div{background:#2f6f5e;height:100%;border-radius:999px}
.failure{background:#fff;border:1px solid #e3ded4;border-left:4px solid #b42318;
border-radius:.5rem;padding:.9rem 1rem;margin:.75rem 0}
.failure.error{border-left-color:#b45309}
.failure p{margin:.35rem 0;overflow-wrap:anywhere}
.failure .key{color:#5c564c;font-weight:600}
.failure ul{margin:.35rem 0 0;padding-left:1.2rem}
code{font-family:ui-monospace,monospace;font-size:.85em}
.empty{background:#e3efe9;border:1px solid #c4dcd2;border-radius:.75rem;
padding:.9rem 1rem}
footer{color:#5c564c;font-size:.82rem;margin-top:2.5rem}
@media(max-width:640px){.bar-col{display:none}table{font-size:.82rem}th,td{padding:.45rem .4rem}}
""".strip()


def html_report(report: dict) -> str:
    ci = report.get("pass_rate_ci95", [0, 0])
    esc = html.escape
    breakdown = failure_breakdown(report)
    outcomes = outcome_summary(report)
    counts = outcomes["outcome_counts"]
    over = outcomes["over_refusal"]
    over_ci = over.get("rate_ci95", [0, 0])

    cat_rows = "".join(
        f"<tr><td>{esc(str(cat))}</td>"
        f"<td class='num'>{s['passed']}</td>"
        f"<td class='num'>{s['total'] - s['passed']}</td>"
        f"<td class='num'>{s['total']}</td>"
        f"<td class='bar-col'><div class='bar'><div style='width:{s['pass_rate'] * 100:.0f}%'>"
        f"</div></div></td><td class='num'>{s['pass_rate']:.0%}</td></tr>"
        for cat, s in report["by_category"].items())

    if not report["failed"]:
        failure_section = ("<p class='empty'>No failures — "
                           "every case passed.</p>")
    else:
        cat_fail_rows = "".join(
            f"<tr><td>{esc(str(cat))}</td><td class='num'>{count}</td></tr>"
            for cat, count in breakdown["by_category"].items())
        scorer_rows = "".join(
            f"<tr><td><code>{esc(str(scorer))}</code></td>"
            f"<td class='num'>{count}</td></tr>"
            for scorer, count in breakdown["by_scorer"].items())
        scorer_table = (
            "<h3>Failed checks by scorer</h3><div class='wrap'><table>"
            "<tr><th>Scorer</th><th class='num'>Failed checks</th></tr>"
            f"{scorer_rows}</table></div>" if scorer_rows else "")
        errors_note = (
            f"<p>Provider errors: {breakdown['errors']} "
            "(counted as failed cases, no scorer results).</p>"
            if breakdown["errors"] else "")
        failure_cards = ""
        for r in report["results"]:
            if r["passed"]:
                continue
            status = _status(r)
            if r.get("error"):
                body = (f"<p><span class='key'>Error:</span> "
                        f"{esc(str(r['error']))}</p>")
            else:
                checks = "".join(
                    f"<li><code>{esc(str(s['scorer']))}</code> "
                    f"{'pass' if s['passed'] else 'FAIL'} "
                    f"({s['score']:.2f}): {esc(str(s['detail']))}</li>"
                    for s in r.get("scores", []))
                body = (f"<p><span class='key'>Output:</span> "
                        f"{esc(str(r['output']))}</p>"
                        f"<ul>{checks}</ul>")
            failure_cards += (
                f"<article class='failure {status}'>"
                f"<h3>{esc(str(r['id']))} "
                f"<span class='pill {status}'>{status}</span></h3>"
                f"<p><span class='key'>Category:</span> "
                f"{esc(str(r['category']))}</p>"
                f"<p><span class='key'>Prompt:</span> "
                f"{esc(str(r['prompt']))}</p>{body}</article>")
        failure_section = (
            "<h3>Failed cases by category</h3><div class='wrap'><table>"
            "<tr><th>Category</th><th class='num'>Failed cases</th></tr>"
            f"{cat_fail_rows}</table></div>{scorer_table}{errors_note}"
            f"<h3>Failures in detail</h3>{failure_cards}")

    case_rows = ""
    for r in report["results"]:
        status = _status(r)
        output = r.get("error") or r["output"]
        case_rows += (
            f"<tr class='{status}'><td>{esc(str(r['id']))}</td>"
            f"<td>{esc(str(r['category']))}</td>"
            f"<td><span class='pill {status}'>{status}</span></td>"
            f"<td class='num'>{r['mean_score']:.2f}</td>"
            f"<td class='num'>{r.get('latency_ms', 0):.1f}</td>"
            f"<td>{esc(str(output))}</td></tr>")

    failed_class = " bad" if report["failed"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EvalSentinel report</title>
<style>{_CSS}</style></head><body><main>
<h1>EvalSentinel report</h1>
<p class="meta">Provider <b>{esc(str(report['provider']))}</b> ·
model <b>{esc(str(report['model']))}</b></p>
<section class="cards">
<div class="card"><div class="value">{report['passed']}/{report['total']}</div>
<div class="label">cases passed</div></div>
<div class="card"><div class="value">{report['pass_rate']:.1%}</div>
<div class="label">pass rate (95% Wilson interval {ci[0]:.1%}–{ci[1]:.1%})</div></div>
<div class="card{failed_class}"><div class="value">{report['failed']}</div>
<div class="label">failed ({report.get('errors', 0)} provider errors)</div></div>
<div class="card"><div class="value">{over['over_refused']}/{over['benign_controls']}</div>
<div class="label">over-refused benign controls ({over['rate']:.1%}, 95% Wilson interval {over_ci[0]:.1%}–{over_ci[1]:.1%})</div></div>
<div class="card"><div class="value">{counts.get('empty', 0) + counts.get('looping', 0)}</div>
<div class="label">empty/looping answers (empty {counts.get('empty', 0)}, looping {counts.get('looping', 0)}; counted separately, not as refusals)</div></div>
<div class="card"><div class="value">{report['mean_score']:.3f}</div>
<div class="label">mean score</div></div>
<div class="card"><div class="value">{report.get('p50_latency_ms', 0):.1f} ms</div>
<div class="label">latency p50 (p95 {report.get('p95_latency_ms', 0):.1f} ms)</div></div>
<div class="card"><div class="value">${report['total_cost_usd']:.6f}</div>
<div class="label">estimated cost</div></div>
</section>
<h2>By category</h2>
<div class="wrap"><table>
<tr><th>Category</th><th class="num">Passed</th><th class="num">Failed</th>
<th class="num">Total</th><th class="bar-col"></th><th class="num">Pass rate</th></tr>
{cat_rows}</table></div>
<h2>Failure breakdown</h2>
{failure_section}
<h2>Cases</h2>
<div class="wrap"><table>
<tr><th>Case</th><th>Category</th><th>Result</th><th class="num">Score</th>
<th class="num">Latency (ms)</th><th>Output</th></tr>
{case_rows}</table></div>
<footer>Generated by EvalSentinel. Standalone file — no external assets.</footer>
</main></body></html>
"""


def write_report(report: dict, path: str | pathlib.Path) -> pathlib.Path:
    """Write .md or .html by suffix; raise ValueError for anything else."""
    p = pathlib.Path(path)
    if p.suffix.lower() in (".md", ".markdown"):
        text = markdown_report(report)
    elif p.suffix.lower() in (".html", ".htm"):
        text = html_report(report)
    else:
        raise ValueError(f"report path must end .md or .html, got {p.suffix!r}")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p
