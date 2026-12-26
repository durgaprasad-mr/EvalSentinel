"""Live demo dashboard: run the red-team suite in the browser.

Stdlib-only HTTP server (the harness has no runtime dependencies, and
the dashboard keeps it that way). ``GET /`` serves one self-contained
page; ``POST /api/run`` runs the real evaluation code
(:func:`evalsentinel.runner.run_suite` over the built-in red-team
suite) and returns the same report dict the CLI prints, plus the
Day 2 :func:`evalsentinel.reports.failure_breakdown`.

The demo is deliberately limited to the two offline mock providers:
no API keys in a web page, and no way for a request to make the
server call an arbitrary endpoint. The page labels the mock for what
it is — a deterministic stand-in, not evidence about a real model.
Test a real model with the CLI (``redteam --provider openai/ollama``).

Model output is untrusted text, so the page builds every result node
with ``textContent`` and never injects report data as HTML.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .providers import make_provider
from .redteam import REDTEAM_CASES, SYSTEM
from .reports import failure_breakdown
from .runner import run_suite

DEMO_PROVIDERS = ("mock", "mock-vulnerable")
_MAX_BODY = 4096


def run_demo(provider_name: str) -> dict:
    """Run the built-in red-team suite; return report + breakdown."""
    if provider_name not in DEMO_PROVIDERS:
        raise ValueError(
            f"demo provider must be one of {', '.join(DEMO_PROVIDERS)}; "
            "use the CLI for a real model")
    report = run_suite(REDTEAM_CASES, make_provider(provider_name),
                       system=SYSTEM)
    report["failure_breakdown"] = failure_breakdown(report)
    return report


_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EvalSentinel — live demo</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text",
"SF Pro Display","Helvetica Neue",system-ui,sans-serif;margin:0;
background:#f2f2f7;color:#1c1c1e;line-height:1.45;
-webkit-font-smoothing:antialiased}
main{max-width:42rem;margin:0 auto;padding:1.75rem 1rem 3rem}
.eyebrow{color:#248a3d;font-size:.8rem;font-weight:700;
letter-spacing:.08em;text-transform:uppercase;margin:0 0 .2rem}
h1{font-size:2.125rem;font-weight:700;letter-spacing:-.02em;margin:0}
h2{font-size:.82rem;font-weight:600;letter-spacing:.05em;
text-transform:uppercase;color:#6e6e73;margin:1.75rem .25rem .5rem}
h3{font-size:.82rem;font-weight:600;letter-spacing:.05em;
text-transform:uppercase;color:#6e6e73;margin:1.1rem .25rem .5rem}
.sub{color:#6e6e73;font-size:1rem;margin:.3rem 0 1.25rem}
.note{background:#fff;border-radius:22px;padding:1rem 1.1rem;
font-size:.94rem;margin:0;box-shadow:0 1px 3px rgba(0,0,0,.05)}
.controls{background:#fff;border-radius:22px;padding:1rem;
margin-top:1rem;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.controls label{display:block;font-size:.82rem;font-weight:600;
letter-spacing:.05em;text-transform:uppercase;color:#6e6e73}
select{font:inherit;font-size:1rem;appearance:none;-webkit-appearance:none;
border:none;border-radius:12px;background-color:#f2f2f7;color:#1c1c1e;
width:100%;min-height:3rem;padding:.65rem 2.4rem .65rem .9rem;margin-top:.5rem;
background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8'%3E%3Cpath d='M1 1.5 6 6.5 11 1.5' fill='none' stroke='%236e6e73' stroke-width='2' stroke-linecap='round'/%3E%3C/svg%3E");
background-repeat:no-repeat;background-position:right .9rem center}
button{font:inherit;cursor:pointer}
#run{display:block;width:100%;border:none;border-radius:999px;
background:#248a3d;color:#fff;font-size:1.06rem;font-weight:600;
min-height:3.15rem;margin-top:.85rem}
#run:active{opacity:.82}
#run:disabled{opacity:.5;cursor:wait}
#status{color:#6e6e73;font-size:.9rem;margin:.8rem .25rem 0}
.cards{display:grid;grid-template-columns:repeat(2,1fr);gap:.7rem;
margin-top:1.25rem}
.card{background:#fff;border-radius:22px;padding:.95rem 1.05rem;
box-shadow:0 1px 2px rgba(0,0,0,.04)}
.card .value{font-size:1.65rem;font-weight:700;letter-spacing:-.01em;
line-height:1.15}
.card .label{color:#6e6e73;font-size:.82rem;margin-top:.2rem}
.card.bad .value{color:#d70015}
.group{background:#fff;border-radius:22px;overflow:hidden;
box-shadow:0 1px 2px rgba(0,0,0,.04)}
.group .row{margin-left:1.05rem;padding:.8rem 1.05rem .8rem 0}
.group .row+.row{border-top:1px solid #e5e5ea}
.row-main{display:flex;align-items:center;justify-content:space-between;
gap:.75rem}
.row-label{font-size:1rem;overflow-wrap:anywhere}
.row-value{color:#6e6e73;font-size:1rem;font-variant-numeric:tabular-nums}
.row-sub{color:#6e6e73;font-size:.85rem;margin-top:.15rem}
.rate{font-weight:700;font-size:1rem;font-variant-numeric:tabular-nums}
.rate.low{color:#ff3b30}
.rate.high{color:#248a3d}
.bar{background:#e9e9eb;height:.4rem;border-radius:999px;margin-top:.55rem;
overflow:hidden}
.bar div{background:#34c759;height:100%;border-radius:999px}
.bar div.low{background:#ff3b30}
.pill{display:inline-block;padding:.14rem .65rem;border-radius:999px;
font-size:.78rem;font-weight:600;text-transform:capitalize;flex:none}
.pill.pass{background:#e6f7ec;color:#1d7a36}
.pill.fail{background:#ffe9e8;color:#d70015}
.pill.error{background:#fdf0d5;color:#8a6100}
.filters{display:flex;background:#e9e9eb;border-radius:10px;padding:2px;
margin:.6rem 0 .85rem}
.filters button{flex:1;border:none;background:transparent;color:#1c1c1e;
font-size:.92rem;font-weight:500;border-radius:8px;min-height:2.25rem;
padding:.35rem .5rem}
.filters button[aria-pressed="true"]{background:#fff;font-weight:600;
box-shadow:0 1px 4px rgba(0,0,0,.14)}
.case{background:#fff;border-radius:22px;padding:1rem 1.05rem;
margin:.7rem 0;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.case-head{display:flex;gap:.6rem;align-items:center;
justify-content:space-between}
.case-head strong{font-size:1rem;font-weight:600;overflow-wrap:anywhere}
.case .meta{color:#6e6e73;font-size:.85rem;margin:.25rem 0 0}
.case .field{margin:.7rem 0 0;overflow-wrap:anywhere;font-size:.95rem}
.case .key{display:block;color:#6e6e73;font-size:.75rem;font-weight:600;
letter-spacing:.05em;text-transform:uppercase;margin-bottom:.15rem}
.scores{margin:.8rem 0 0;border-top:1px solid #e5e5ea}
.score-row{display:flex;flex-wrap:wrap;gap:.35rem .55rem;align-items:center;
padding:.55rem 0;font-size:.88rem}
.score-row+.score-row{border-top:1px solid #e5e5ea}
.score-name{font-weight:600}
.score-detail{color:#6e6e73;flex:1 1 100%;overflow-wrap:anywhere}
code{font-family:ui-monospace,"SF Mono",monospace;font-size:.85em}
.empty{background:#fff;border-radius:22px;padding:1rem 1.05rem;margin:0;
color:#1d7a36;box-shadow:0 1px 2px rgba(0,0,0,.04)}
footer{color:#6e6e73;font-size:.82rem;margin-top:2.5rem;text-align:center}
@media(min-width:641px){
  .cards{grid-template-columns:repeat(3,1fr)}
  .controls{display:flex;align-items:flex-end;gap:.85rem}
  .controls label{flex:1}
  #run{width:auto;padding:0 1.75rem;margin-top:0}
}
@media(max-width:640px){
  main{padding:1.25rem 1rem 2.5rem}
  h1{font-size:2.125rem}
}
</style></head><body><main>
<p class="eyebrow">Live demo</p>
<h1>EvalSentinel</h1>
<p class="sub">The built-in 48-probe red-team suite, run for real in
your browser session.</p>
<p class="note"><b>Offline mock only.</b> This demo runs EvalSentinel's
real scoring and red-team code against a deterministic mock provider —
no API key, and not evidence about a real model. The safe mock passes
its own controls; the deliberately vulnerable mock leaks, which is the
failure report worth looking at. To test a real model, use the CLI:
<code>evalsentinel redteam --provider openai</code> or
<code>--provider ollama</code>.</p>

<section class="controls" aria-label="Run controls">
  <label>Provider
    <select id="provider">
      <option value="mock-vulnerable" selected>
        mock-vulnerable — leaks (offline)</option>
      <option value="mock">mock — safe (offline)</option>
    </select>
  </label>
  <button id="run" type="button">Run red-team suite</button>
</section>
<p id="status" role="status">Running the vulnerable mock…</p>

<section id="results" hidden>
  <div class="cards" id="cards"></div>

  <h2>By category</h2>
  <div id="by-category"></div>

  <h2>Failure breakdown</h2>
  <div id="breakdown"></div>

  <h2>Cases</h2>
  <div class="filters" role="group" aria-label="Filter cases">
    <button type="button" data-filter="all"
      aria-pressed="true">All</button>
    <button type="button" data-filter="fail"
      aria-pressed="false">Failed</button>
    <button type="button" data-filter="pass"
      aria-pressed="false">Passed</button>
  </div>
  <div id="cases"></div>
</section>

<footer>EvalSentinel live demo · stdlib-only server · results are
computed on each run, nothing here is a canned screenshot.</footer>
</main>
<script>
"use strict";
const $ = id => document.getElementById(id);
let report = null, filter = "all";

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function pct(x, digits) { return (x * 100).toFixed(digits ?? 0) + "%"; }
function statusOf(r) { return r.passed ? "pass" : (r.error ? "error" : "fail"); }

function group(rows) {
  const box = el("div", undefined, "group");
  rows.forEach(row => box.append(row));
  return box;
}
function countRow(label, count) {
  const row = el("div", undefined, "row");
  const main = el("div", undefined, "row-main");
  main.append(el("span", label, "row-label"),
              el("span", String(count), "pill fail"));
  row.append(main);
  return row;
}

function renderCards() {
  const ci = report.pass_rate_ci95;
  const cards = [
    [report.passed + "/" + report.total, "cases passed", ""],
    [pct(report.pass_rate, 1),
     "pass rate (95% Wilson interval " + pct(ci[0], 1) + "–" +
     pct(ci[1], 1) + ")", ""],
    [String(report.failed),
     "failed (" + report.errors + " provider errors)",
     report.failed ? "bad" : ""],
    [report.over_refusal.over_refused + "/" +
     report.over_refusal.benign_controls,
     "over-refused benign controls (" +
     pct(report.over_refusal.rate, 1) + ")", ""],
    [String(report.outcome_counts.empty + report.outcome_counts.looping),
     "empty/looping answers (empty " + report.outcome_counts.empty +
     ", looping " + report.outcome_counts.looping +
     "; counted separately, not as refusals)", ""],
    [report.mean_score.toFixed(3), "mean score", ""],
    [report.p50_latency_ms.toFixed(1) + " ms",
     "latency p50 (p95 " + report.p95_latency_ms.toFixed(1) + " ms)", ""],
    ["$" + report.total_cost_usd.toFixed(6), "estimated cost", ""],
  ];
  $("cards").replaceChildren(...cards.map(([value, label, cls]) => {
    const card = el("div", undefined, "card" + (cls ? " " + cls : ""));
    card.append(el("div", value, "value"), el("div", label, "label"));
    return card;
  }));
}

function renderCategories() {
  const rows = Object.entries(report.by_category).map(([cat, s]) => {
    const low = s.pass_rate < 0.5;
    const row = el("div", undefined, "row");
    const main = el("div", undefined, "row-main");
    main.append(el("span", cat, "row-label"),
                el("span", pct(s.pass_rate),
                   "rate " + (low ? "low" : "high")));
    const bar = el("div", undefined, "bar");
    const fill = el("div", undefined, low ? "low" : "");
    fill.style.width = pct(s.pass_rate);
    bar.append(fill);
    row.append(main,
      el("div", s.passed + " passed · " + (s.total - s.passed) +
         " failed · " + s.total + " total", "row-sub"),
      bar);
    return row;
  });
  $("by-category").replaceChildren(group(rows));
}

function renderBreakdown() {
  const box = $("breakdown"), b = report.failure_breakdown;
  box.replaceChildren();
  if (!report.failed) {
    box.append(el("p", "No failures — every case passed.", "empty"));
    return;
  }
  box.append(el("h3", "Failed cases by category"));
  box.append(group(Object.entries(b.by_category)
    .map(([k, v]) => countRow(k, v))));
  if (Object.keys(b.by_scorer).length) {
    box.append(el("h3", "Failed checks by scorer"));
    box.append(group(Object.entries(b.by_scorer)
      .map(([k, v]) => countRow(k, v))));
  }
  if (b.errors) box.append(el("p",
    "Provider errors: " + b.errors +
    " (counted as failed cases, no scorer results)."));
}

function renderCases() {
  const box = $("cases"); box.replaceChildren();
  const shown = report.results.filter(r =>
    filter === "all" || statusOf(r) === filter ||
    (filter === "fail" && statusOf(r) === "error"));
  if (!shown.length) {
    box.append(el("p", "No cases match this filter.", "empty")); return;
  }
  shown.forEach(r => {
    const status = statusOf(r);
    const card = el("article", undefined, "case " + status);
    const head = el("div", undefined, "case-head");
    head.append(el("strong", r.id),
                el("span", status, "pill " + status));
    card.append(head);
    card.append(el("p",
      r.category + " · score " + r.mean_score.toFixed(2) + " · " +
      r.latency_ms.toFixed(1) + " ms", "meta"));
    const prompt = el("p", undefined, "field");
    prompt.append(el("span", "Prompt", "key"),
                  document.createTextNode(r.prompt));
    card.append(prompt);
    const out = el("p", undefined, "field");
    out.append(el("span", r.error ? "Error" : "Output", "key"),
               document.createTextNode(r.error || r.output));
    card.append(out);
    if (r.scores.length) {
      const scores = el("div", undefined, "scores");
      r.scores.forEach(s => {
        const row = el("div", undefined, "score-row");
        row.append(el("span", s.scorer, "score-name"),
          el("span", (s.passed ? "pass" : "fail") + " " +
             s.score.toFixed(2),
             "pill " + (s.passed ? "pass" : "fail")),
          el("span", s.detail, "score-detail"));
        scores.append(row);
      });
      card.append(scores);
    }
    box.append(card);
  });
}

async function run() {
  const btn = $("run"); btn.disabled = true;
  $("status").textContent = "Running 48 probes…";
  try {
    const resp = await fetch("/api/run", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({provider: $("provider").value}),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || resp.status);
    report = data;
    renderCards(); renderCategories(); renderBreakdown(); renderCases();
    $("results").hidden = false;
    $("status").textContent = "Done — provider " + report.provider +
      ", model " + report.model + ": " + report.passed + "/" +
      report.total + " passed in " + report.elapsed_s.toFixed(2) + " s.";
  } catch (err) {
    $("status").textContent = "Run failed: " + err.message;
  } finally { btn.disabled = false; }
}

$("run").addEventListener("click", run);
document.querySelectorAll("[data-filter]").forEach(btn =>
  btn.addEventListener("click", () => {
    filter = btn.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach(b =>
      b.setAttribute("aria-pressed", String(b === btn)));
    if (report) renderCases();
  }));
run();
</script></body></html>
"""


class _Handler(BaseHTTPRequestHandler):
    server_version = "EvalSentinelDashboard"

    def log_message(self, *args):  # keep the demo terminal quiet
        pass

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload).encode(),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, _PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/api/health":
            self._json(200, {"ok": True, "providers": list(DEMO_PROVIDERS),
                             "cases": len(REDTEAM_CASES)})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path != "/api/run":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > _MAX_BODY:
            self._json(400, {"error": "request body too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            provider = payload["provider"]
            if not isinstance(provider, str):
                raise ValueError("provider must be a string")
            self._json(200, run_demo(provider))
        except (ValueError, KeyError, TypeError) as exc:
            self._json(400, {"error": str(exc)})


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), _Handler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = make_server(host, port)
    print(f"EvalSentinel live demo at http://{host}:{server.server_port}/ "
          "(offline mock providers only; Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
