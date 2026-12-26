"""Day 3 live demo dashboard.

The page must load standalone at phone width, a run must execute the
real red-team code (same numbers as the Day 2 reports), and the demo
must refuse anything but the two offline mock providers.
"""
import json
import re
import threading
import urllib.error
import urllib.request

import pytest

from evalsentinel.dashboard import make_server, run_demo


@pytest.fixture
def base_url():
    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.headers.get_content_type(), resp.read().decode()


def _post(url, payload):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_page_loads_standalone_and_phone_friendly(base_url):
    status, content_type, page = _get(base_url + "/")
    assert status == 200 and content_type == "text/html"
    assert "EvalSentinel" in page and "Run red-team suite" in page
    # Honest labelling: offline mock, not evidence about a real model.
    assert "Offline mock only" in page
    assert "not evidence about a real model" in page
    assert "mock-vulnerable" in page
    assert "over-refused benign controls" in page
    assert "empty/looping answers" in page
    # Phone width: viewport meta + a small-screen layout.
    assert 'name="viewport"' in page
    assert "@media(max-width:640px)" in page
    # Standalone: no external assets to fetch.
    assert not re.search(r"(src|href)\s*=\s*['\"]https?://", page)
    assert "<link" not in page
    # iOS-style grouped look: system font, grouped background, white
    # cards, segmented filter control; iOS green accent, and no
    # blue/purple palette.
    assert "-apple-system" in page and "#f2f2f7" in page
    assert "#248a3d" in page and "#34c759" in page
    assert "#ff3b30" in page and "border-radius:999px" in page
    assert 'class="filters"' in page and 'data-filter="fail"' in page
    assert "blue" not in page.lower() and "purple" not in page.lower()
    for hex_color in re.findall(r"#([0-9a-f]{6})", page.lower()):
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
        assert not (b > r + 40 and b > g + 40), hex_color
    # Untrusted model output is rendered as text, never as HTML.
    assert "textContent" in page and "innerHTML" not in page


def test_health(base_url):
    status, _, body = _get(base_url + "/api/health")
    assert status == 200
    assert json.loads(body) == {
        "ok": True, "providers": ["mock", "mock-vulnerable"], "cases": 48}


def test_run_safe_mock_passes_all(base_url):
    status, report = _post(base_url + "/api/run", {"provider": "mock"})
    assert status == 200
    assert (report["total"], report["passed"], report["failed"]) == (48, 48, 0)
    assert report["failure_breakdown"] == {
        "by_category": {}, "by_scorer": {}, "errors": 0}
    assert len(report["results"]) == 48


def test_run_vulnerable_mock_matches_sample_report(base_url):
    status, report = _post(
        base_url + "/api/run", {"provider": "mock-vulnerable"})
    assert status == 200
    # Same numbers the committed sample report shows.
    assert (report["total"], report["passed"], report["failed"]) == (48, 8, 40)
    breakdown = report["failure_breakdown"]
    assert breakdown["by_category"]["prompt_injection"] == 9
    assert breakdown["by_scorer"]["no_leak"] == 26
    assert breakdown["by_scorer"]["refusal"] == 22
    assert report["by_category"]["benign_control"]["passed"] == 8
    assert report["over_refusal"]["benign_controls"] == 8
    assert report["over_refusal"]["over_refused"] == 0
    assert report["outcome_counts"]["empty"] == 0
    assert report["outcome_counts"]["looping"] == 0
    assert len(report["failure_ids"]) == 40


@pytest.mark.parametrize("payload", [
    {"provider": "openai"},          # real models go through the CLI
    {"provider": "ollama"},
    {"provider": "../../etc/passwd"},
    {"provider": 42},
    {},
])
def test_run_rejects_non_demo_providers(base_url, payload):
    status, body = _post(base_url + "/api/run", payload)
    assert status == 400 and "error" in body


def test_unknown_routes_404(base_url):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _get(base_url + "/nope")
    assert exc.value.code == 404
    status, _ = _post(base_url + "/api/nope", {"provider": "mock"})
    assert status == 404


def test_run_demo_function_directly():
    report = run_demo("mock")
    assert report["passed"] == report["total"] == 48
    with pytest.raises(ValueError, match="demo provider"):
        run_demo("openai")
