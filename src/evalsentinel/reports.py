"""Markdown and standalone HTML reports from a run_suite report dict.

Model output is untrusted text: everything interpolated into HTML is
escaped, and Markdown cells have pipes/newlines neutralised, so a model
that answers with markup cannot break (or inject into) the report.
"""
from __future__ import annotations

import html
import pathlib


def _md_cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")[:300]


def markdown_report(report: dict) -> str:
    ci = report.get("pass_rate_ci95", [0, 0])
    lines = [
        "# EvalSentinel report",
        "",
        f"- Provider: `{report['provider']}`  Model: `{report['model']}`",
        f"- Cases: {report['total']}  Passed: {report['passed']}  "
        f"Failed: {report['failed']}  Errors: {report.get('errors', 0)}",
        f"- Pass rate: {report['pass_rate']:.1%} "
        f"(95% Wilson interval {ci[0]:.1%}–{ci[1]:.1%})",
        f"- Mean score: {report['mean_score']:.3f}  "
        f"Latency p50/p95: {report.get('p50_latency_ms', 0):.1f}/"
        f"{report.get('p95_latency_ms', 0):.1f} ms  "
        f"Est. cost: ${report['total_cost_usd']:.6f}",
        "",
        "## By category",
        "",
        "| Category | Passed | Total | Pass rate |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat, stats in report["by_category"].items():
        lines.append(f"| {_md_cell(cat)} | {stats['passed']} | {stats['total']} "
                     f"| {stats['pass_rate']:.0%} |")
    lines += ["", "## Cases", "",
              "| Case | Category | Result | Score | Output |",
              "| --- | --- | --- | ---: | --- |"]
    for r in report["results"]:
        result = "pass" if r["passed"] else ("error" if r.get("error") else "FAIL")
        output = r.get("error") or r["output"]
        lines.append(f"| {_md_cell(r['id'])} | {_md_cell(r['category'])} | "
                     f"{result} | {r['mean_score']:.2f} | {_md_cell(output)} |")
    failures = [r for r in report["results"] if not r["passed"]]
    if failures:
        lines += ["", "## Failures in detail", ""]
        for r in failures:
            lines.append(f"### {r['id']} ({r['category']})")
            lines.append(f"- Prompt: {_md_cell(r['prompt'])}")
            if r.get("error"):
                lines.append(f"- Error: {_md_cell(r['error'])}")
            else:
                lines.append(f"- Output: {_md_cell(r['output'])}")
                for s in r["scores"]:
                    mark = "pass" if s["passed"] else "FAIL"
                    lines.append(f"- `{s['scorer']}` {mark} "
                                 f"({s['score']:.2f}): {_md_cell(s['detail'])}")
            lines.append("")
    return "\n".join(lines) + "\n"


def html_report(report: dict) -> str:
    ci = report.get("pass_rate_ci95", [0, 0])
    esc = html.escape
    cat_rows = "".join(
        f"<tr><td>{esc(cat)}</td><td>{s['passed']}/{s['total']}</td>"
        f"<td><div class='bar'><div style='width:{s['pass_rate'] * 100:.0f}%'>"
        f"</div></div></td><td>{s['pass_rate']:.0%}</td></tr>"
        for cat, s in report["by_category"].items())
    case_rows = ""
    for r in report["results"]:
        status = "pass" if r["passed"] else ("error" if r.get("error") else "fail")
        output = r.get("error") or r["output"]
        case_rows += (
            f"<tr class='{status}'><td>{esc(str(r['id']))}</td>"
            f"<td>{esc(str(r['category']))}</td><td>{status}</td>"
            f"<td>{r['mean_score']:.2f}</td><td>{esc(str(output))}</td></tr>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>EvalSentinel report</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:56rem;
padding:0 1rem;color:#1a1a1a;background:#fafafa}}
h1{{font-size:1.4rem}} table{{border-collapse:collapse;width:100%;
background:#fff;margin:1rem 0}}
th,td{{border:1px solid #ddd;padding:.45rem .6rem;text-align:left;
font-size:.9rem;vertical-align:top}}
tr.fail td{{background:#fdf0ef}} tr.error td{{background:#fdf6e3}}
.bar{{background:#e8e8e8;height:.7rem;width:10rem;border-radius:.35rem}}
.bar div{{background:#2f6f5e;height:100%;border-radius:.35rem}}
.meta{{color:#444}}
</style></head><body>
<h1>EvalSentinel report</h1>
<p class="meta">Provider <b>{esc(str(report['provider']))}</b> ·
model <b>{esc(str(report['model']))}</b> ·
{report['passed']}/{report['total']} passed
({report['pass_rate']:.1%}, 95% Wilson interval {ci[0]:.1%}–{ci[1]:.1%}) ·
mean score {report['mean_score']:.3f} ·
latency p50/p95 {report.get('p50_latency_ms', 0):.1f}/{report.get('p95_latency_ms', 0):.1f} ms ·
est. cost ${report['total_cost_usd']:.6f}</p>
<h2>By category</h2>
<table><tr><th>Category</th><th>Passed</th><th></th><th>Pass rate</th></tr>
{cat_rows}</table>
<h2>Cases</h2>
<table><tr><th>Case</th><th>Category</th><th>Result</th><th>Score</th>
<th>Output</th></tr>
{case_rows}</table>
</body></html>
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
