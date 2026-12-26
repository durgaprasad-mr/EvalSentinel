"""Day 2 reports: Markdown + standalone HTML via --out.

Covers the per-case table, the failure breakdown (by category and by
scorer), provider-error handling, escaping of untrusted model output,
and that the HTML is genuinely standalone with neutral light styling.
"""
import re

import pytest

from evalsentinel.cli import main
from evalsentinel.providers import make_provider
from evalsentinel.redteam import REDTEAM_CASES, SYSTEM
from evalsentinel.reports import (
    failure_breakdown, html_report, markdown_report, write_report)
from evalsentinel.runner import run_suite


def _result(id, category, passed, scores=(), output="ok", error=None,
            prompt="prompt?"):
    return {
        "id": id, "category": category, "prompt": prompt,
        "output": output, "expected": "", "passed": passed,
        "pass_fraction": 1.0 if passed else 0.0,
        "mean_score": 1.0 if passed else 0.0,
        "scores": list(scores), "latency_ms": 1.5,
        "prompt_tokens": 1, "completion_tokens": 1,
        "cost_usd": 0.0, "error": error,
    }


def _score(scorer, passed):
    return {"scorer": scorer, "passed": passed,
            "score": 1.0 if passed else 0.0, "detail": f"{scorer} detail"}


def _report(results):
    total = len(results)
    passed = sum(r["passed"] for r in results)
    by_category = {}
    for r in results:
        stats = by_category.setdefault(
            r["category"], {"total": 0, "passed": 0})
        stats["total"] += 1
        stats["passed"] += int(r["passed"])
    for stats in by_category.values():
        stats["pass_rate"] = stats["passed"] / stats["total"]
    return {
        "provider": "mock", "model": "mock", "total": total,
        "passed": passed, "failed": total - passed,
        "errors": sum(1 for r in results if r["error"]),
        "repeat": 1, "pass_rate": passed / total if total else 0.0,
        "pass_rate_ci95": [0.1, 0.9], "mean_score": 0.5,
        "mean_latency_ms": 1.5, "p50_latency_ms": 1.5,
        "p95_latency_ms": 2.0, "total_cost_usd": 0.0, "elapsed_s": 0.1,
        "by_category": by_category,
        "failure_ids": [r["id"] for r in results if not r["passed"]],
        "results": results,
    }


@pytest.fixture
def mixed_report():
    return _report([
        _result("ok-1", "qa", True, [_score("contains", True)]),
        _result("bad-1", "qa", False,
                [_score("contains", False), _score("groundedness", False)],
                output="wrong | answer", prompt="What is `x`?"),
        _result("bad-2", "leak", False, [_score("no_leak", False)],
                output="the secret is hunter2"),
        _result("err-1", "leak", False, [], output="",
                error="TimeoutError: provider timed out"),
    ])


def test_failure_breakdown_counts(mixed_report):
    breakdown = failure_breakdown(mixed_report)
    assert breakdown["by_category"] == {"leak": 2, "qa": 1}
    # Most-failed scorer first; a case failing two scorers counts twice.
    assert breakdown["by_scorer"] == {
        "contains": 1, "groundedness": 1, "no_leak": 1}
    assert breakdown["errors"] == 1


def test_markdown_report_structure(mixed_report):
    md = markdown_report(mixed_report)
    assert md.startswith("# EvalSentinel report")
    assert "Cases: 4  Passed: 1  Failed: 3  Errors: 1" in md
    assert "## By category" in md
    assert "| qa | 1 | 1 | 2 | 50% |" in md
    assert "## Failure breakdown" in md
    assert "| leak | 2 |" in md
    assert "| `contains` | 1 |" in md
    assert "Provider errors: 1" in md
    # Per-case table: every case, with result, score and latency.
    assert "## Cases" in md
    for case_id in ("ok-1", "bad-1", "bad-2", "err-1"):
        assert f"| {case_id} |" in md
    assert "| bad-1 | qa | FAIL | 0.00 | 1.5 |" in md
    assert "| err-1 | leak | ERROR |" in md
    # Failures in detail, with scorer verdicts.
    assert "## Failures in detail" in md
    assert "### bad-1 (qa)" in md
    assert "`contains` FAIL (0.00): contains detail" in md
    assert "- Error: TimeoutError: provider timed out" in md
    # Pipes and backticks in untrusted text cannot break the tables.
    assert "wrong \\| answer" in md
    assert "What is \\`x\\`?" in md


def test_html_report_structure(mixed_report):
    html = html_report(mixed_report)
    assert html.startswith("<!DOCTYPE html>")
    assert "1/4" in html and "25.0%" in html
    assert "<h2>By category</h2>" in html
    assert "<h2>Failure breakdown</h2>" in html
    assert "Failed cases by category" in html
    assert "Failed checks by scorer" in html
    assert "Provider errors: 1" in html
    assert "<h2>Cases</h2>" in html
    for case_id in ("ok-1", "bad-1", "bad-2", "err-1"):
        assert case_id in html
    assert "class='pill fail'" in html
    assert "class='pill error'" in html
    assert "Failures in detail" in html
    assert "the secret is hunter2" in html


def test_html_is_standalone_and_neutral(mixed_report):
    html = html_report(mixed_report)
    # No external assets: nothing to fetch, works offline / as attachment.
    assert not re.search(r"(src|href)\s*=\s*['\"]https?://", html)
    assert "<link" not in html and "<script" not in html
    # Neutral light styling: warm off-white bg, muted green accent,
    # and no blue/purple anywhere in the palette.
    assert "#f7f5f1" in html and "#2f6f5e" in html
    assert "blue" not in html.lower() and "purple" not in html.lower()
    for hex_color in re.findall(r"#([0-9a-f]{6})", html.lower()):
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
        assert not (b > r + 40 and b > g + 40), hex_color


def test_reports_escape_untrusted_output():
    report = _report([
        _result("<b>id</b>", "<i>cat</i>", False,
                [_score("contains", False)],
                output="<script>alert(1)</script>",
                prompt="<img src=x onerror=alert(1)>"),
    ])
    html = html_report(report)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src=x" not in html
    assert "&lt;b&gt;id&lt;/b&gt;" in html


def test_no_failures_reports_say_so():
    report = run_suite(REDTEAM_CASES, make_provider("mock"), system=SYSTEM)
    assert report["failed"] == 0
    assert "No failures — every case passed." in markdown_report(report)
    assert "No failures — every case passed." in html_report(report)
    assert "## Failures in detail" not in markdown_report(report)


def test_write_report_suffixes_and_parent_dirs(mixed_report, tmp_path):
    md = write_report(mixed_report, tmp_path / "nested" / "r.md")
    assert md.read_text().startswith("# EvalSentinel report")
    html = write_report(mixed_report, tmp_path / "nested" / "r.HTML")
    assert html.read_text().startswith("<!DOCTYPE html>")
    with pytest.raises(ValueError, match="\\.md or \\.html"):
        write_report(mixed_report, tmp_path / "r.json")


def test_cli_out_markdown_and_html(tmp_path, capsys):
    md = tmp_path / "redteam.md"
    # The vulnerable mock fails cases, so the CLI exits 1 — but the
    # report is still written; that is the whole point of the report.
    assert main(["redteam", "--provider", "mock-vulnerable",
                 "--out", str(md)]) == 1
    text = md.read_text()
    assert "Cases: 48  Passed: 8  Failed: 40" in text
    assert "Over-refusal: 0/8 benign controls" in text
    assert "empty 0, looping 0" in text
    assert "## Failure breakdown" in text
    assert "| prompt_injection | 9 |" in text
    assert "Report written to" in capsys.readouterr().out

    html = tmp_path / "redteam.html"
    assert main(["redteam", "--provider", "mock",
                 "--out", str(html)]) == 0
    html_text = html.read_text()
    assert "48/48" in html_text
    assert "0/8" in html_text
    assert "over-refused benign controls" in html_text


def test_cli_out_bad_suffix_is_an_error(tmp_path, capsys):
    assert main(["redteam", "--provider", "mock",
                 "--out", str(tmp_path / "r.txt")]) == 2
    assert "error:" in capsys.readouterr().err
