"""Task 4.3 (Python side): how the report page is assembled and embedded (Switch C10, C11).

The front end's behaviour is unit-tested under jsdom in tests/js/report.test.js;
here: the single self-contained page, the script-safe JSON embedding, and a
static lint over the template and script for unsafe DOM sinks.
"""

import json
import re
import subprocess
import sys
from html.parser import HTMLParser

import pytest

from via.commands import coverage_report as report
from via.commands.coverage_report import _HTML_TEMPLATE, _script_safe_json, render_test_quality_html

SCRIPT_JS = (report._REPORT_DIR / "report.js").read_text(encoding="utf-8")
TEMPLATE_HTML = (report._REPORT_DIR / "template.html").read_text(encoding="utf-8")

HOSTILE_TITLES = [
    "</script><img src=x onerror=alert(1)>",
    "<!--<script>",
    "-->",
    "line sep para",
    '"',
    "\\",
    "`",
    "${x}",
    "__REPORT_DATA__",
    "__REPORT_JS__",
    "&amp; <b>",
]


def _payload(titles=HOSTILE_TITLES):
    tests = [{
        "test_id": f"tests/t.py::{t}", "file": "tests/t.py", "status": "pass", "dur": 0.1, "cov": 1, "imp": None,
        "uniq": 1, "sps": 10.0, "asserts": 1, "smells": [], "smell_detail": t, "shared_fixture": None, "mocks": 0,
        "mocks_only": False, "overlap_pct": 0.0, "subsumed": False, "peer": None, "flag": "ok", "lang": "python",
    } for t in titles]
    return {
        "generated_at": "2026-12-16 00:00 UTC", "overlap_mode": "branches",
        "kpis": {"total_tests": len(tests), "total_dur": 1.0, "slow_threshold": 0.5, "slow_count": 0, "slow_dur": 0.0,
                 "slow_pct_time": 0.0, "slow_zero_count": 0, "slow_low_count": 0, "slow_overlap_count": 0,
                 "slow_0uniq_count": 0, "mocks_only_count": 0},
        "tests": tests, "files": [], "symbols": [], "coverage": {},
        "source_scope": {"python": "<img onerror=1>"},
    }


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags, self.scripts, self._in_script = [], [], False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "script":
            self._in_script = True
            self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False

    def handle_data(self, data):
        if self._in_script:
            self.scripts[-1] += data


def _parse(html):
    parser = _Tags()
    parser.feed(html)
    return parser


def _embedded(script_text):
    match = re.match(r"\s*const DATA = (.*?);\n", script_text, re.S)
    assert match, "the first statement of the script must be the data"
    return json.loads(match.group(1))


# --- assembly ------------------------------------------------------------------------------------

def test_the_page_is_one_self_contained_file_with_the_script_inlined():
    assert _HTML_TEMPLATE.count("__REPORT_DATA__") == 1
    assert "__REPORT_JS__" not in _HTML_TEMPLATE
    assert "window.ViaReport" in _HTML_TEMPLATE or "root.ViaReport" in _HTML_TEMPLATE
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=|@import|https?://", _HTML_TEMPLATE.replace("http://www.w3.org/2000/svg", ""))


def test_the_script_file_cannot_break_out_of_its_script_element():
    assert "</script" not in SCRIPT_JS.lower()
    assert "<!--" not in SCRIPT_JS
    assert "__REPORT_DATA__" not in SCRIPT_JS


def test_every_element_the_script_looks_up_exists_in_the_template():
    wanted = set(re.findall(r"\$\('([A-Za-z0-9_-]+)'\)", SCRIPT_JS))
    present = set(re.findall(r'\bid="([^"]+)"', TEMPLATE_HTML))
    created = {"empty-state", "coverage-target-status", "coverage-test-lookup"}  # built by the script itself

    assert wanted - present - created == set()
    assert {"lang-filter", "lang-banners", "scope-note", "parse-warnings", "tool-footer", "filter-live"} <= present


def test_the_template_markup_declares_the_filter_group_accessibly():
    parsed = _parse(TEMPLATE_HTML)
    group = next(attrs for tag, attrs in parsed.tags if attrs.get("id") == "lang-filter")
    buttons = [attrs for tag, attrs in parsed.tags if tag == "button" and "data-lang" in attrs]

    assert group["role"] == "group" and group["aria-label"]
    assert [b["data-lang"] for b in buttons] == ["all", "python", "javascript"]
    assert all(b["type"] == "button" and b["aria-pressed"] in ("true", "false") for b in buttons)


# --- C10: embedding ------------------------------------------------------------------------------

def test_the_embedded_json_escapes_the_script_breakout_characters():
    text = _script_safe_json({"a": "</script><!--<script>-->&  "})

    for raw in ("<", ">", "&", " ", " "):
        assert raw not in text
    assert json.loads(text) == {"a": "</script><!--<script>-->&  "}


def test_hostile_titles_round_trip_through_a_real_html_parse_with_one_script_and_no_extra_elements():
    payload = _payload()
    html = render_test_quality_html(payload)
    clean = _parse(render_test_quality_html(_payload(["plain"])))
    parsed = _parse(html)

    assert len(parsed.scripts) == 1
    assert _embedded(parsed.scripts[0]) == json.loads(json.dumps(payload))
    assert [t for t, _ in parsed.tags] == [t for t, _ in clean.tags]  # the titles added no element
    assert not [1 for t, a in parsed.tags if t in ("img", "iframe", "object", "embed") or any(k.startswith("on") for k in a)]


def test_a_title_equal_to_the_data_sentinel_is_data_not_a_second_substitution():
    html = render_test_quality_html(_payload(["__REPORT_DATA__", "__REPORT_JS__"]))

    assert _embedded(_parse(html).scripts[0])["tests"][0]["smell_detail"] == "__REPORT_DATA__"
    assert html.count("const DATA = ") == 1


def test_the_script_text_after_the_data_is_the_inlined_front_end():
    script = _parse(render_test_quality_html(_payload(["x"]))).scripts[0]

    assert script.rstrip().endswith("ViaReport.initReport(DATA, document, window);")
    assert SCRIPT_JS.strip() in script


# --- C11: static lint over the template and the script ------------------------------------------

_ALWAYS_UNSAFE = re.compile(
    r"insertAdjacentHTML|document\s*\.\s*write|\beval\s*\(|new\s+Function|\bFunction\s*\(|['\"`]\s*javascript\s*:|srcdoc|"
    r"\bsetTimeout\s*\(\s*['\"`]|\.setAttribute\(\s*['\"]on|\.setAttribute\(\s*['\"](?:href|src)['\"]"
)
_HTML_ASSIGN = re.compile(r"\.(?:inner|outer)HTML\s*(?:\+?=)\s*(.+?);\s*$", re.M)


def _interpolations(template):
    """The `${...}` expressions of one template literal (brace-balanced)."""
    out, i = [], 0
    while (i := template.find("${", i)) >= 0:
        depth, j = 1, i + 2
        while j < len(template) and depth:
            depth += {"{": 1, "}": -1}.get(template[j], 0)
            j += 1
        out.append(template[i + 2:j - 1].strip())
        i = j
    return out


def unsafe_sinks(js):
    """Findings: dangerous APIs, or an innerHTML/outerHTML assignment that is not a literal or all-`esc(` template."""
    found = [m.group(0) for m in _ALWAYS_UNSAFE.finditer(js)]
    for m in _HTML_ASSIGN.finditer(js):
        rhs = m.group(1).strip()
        if rhs in ("''", '""', "``"):
            continue
        if rhs.startswith("`") and all(e.startswith("esc(") for e in _interpolations(rhs)):
            continue
        found.append(m.group(0))
    return found


@pytest.mark.parametrize("snippet", [
    "el.innerHTML = `<b>${t.title}</b>`;",
    "el.innerHTML = rows.map(x => x).join('');",
    "el.innerHTML += name;",
    "el.outerHTML = x;",
    "el.insertAdjacentHTML('beforeend', x);",
    "document.write(x);",
    "eval(x);",
    "new Function('return 1');",
    "setTimeout('x()', 1);",
    "a.setAttribute('href', t.test_id);",
    "a.setAttribute('onclick', x);",
    "const u = 'javascript:alert(1)';",
])
def test_the_lint_flags_unsafe_sinks(snippet):
    assert unsafe_sinks(snippet)


@pytest.mark.parametrize("snippet", [
    "el.innerHTML = '';",
    "el.innerHTML = `<b>${esc(t.title)}</b> ${esc(n)}`;",
    "el.textContent = t.title;",
    "a.setAttribute('class', 'x');",
])
def test_the_lint_accepts_escaped_and_literal_sinks(snippet):
    assert unsafe_sinks(snippet) == []


def test_the_report_script_and_markup_have_no_unsafe_sink():
    assert unsafe_sinks(SCRIPT_JS) == []
    assert unsafe_sinks(TEMPLATE_HTML) == []
    assert "innerHTML" not in SCRIPT_JS  # the page is built with DOM APIs; stricter than the lint above


def test_the_markup_has_no_inline_handlers_or_links_from_data():
    parsed = _parse(TEMPLATE_HTML)

    assert not [1 for _, attrs in parsed.tags if any(k.startswith("on") for k in attrs)]
    assert not [1 for tag, attrs in parsed.tags if tag == "a" or "href" in attrs or "src" in attrs]


# --- the real commands -----------------------------------------------------------------------------

def test_report_command_accepts_the_javascript_threshold_flag(tmp_path):
    out = subprocess.run(
        [sys.executable, "-m", "via", "coverage", "report", "--help"], capture_output=True, text=True, cwd=str(tmp_path), timeout=60,
    ).stdout

    assert "--slow-threshold-js" in out


def test_a_written_report_embeds_the_unified_payload(tmp_path):
    from tests.unit.test_coverage_report_unified import APP, JS, MATH, PY, _write_js, _write_python  # noqa: F401
    from tests.via_runner import run_via
    from via.commands.coverage_report import generate_coverage_report

    (tmp_path / "app.py").write_text(APP)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "math.js").write_text(MATH)
    assert run_via(tmp_path, "index", ".").returncode == 0
    _write_python(tmp_path)
    _write_js(tmp_path)
    out = tmp_path / "coverage" / "r.html"

    assert generate_coverage_report(str(tmp_path), output_path=str(out), coverage_file=str(tmp_path / ".coverage")) == 0

    data = _embedded(_parse(out.read_text(encoding="utf-8")).scripts[0])
    assert [e["id"] for e in data["languages"]] == ["python", "javascript"]
    assert {t["lang"] for t in data["tests"]} == {"python", "javascript"}
    assert str(tmp_path) not in out.read_text(encoding="utf-8")


def test_hidden_elements_stay_hidden_even_when_a_rule_sets_their_display():
    """`.lang-filter-row { display: flex }` would otherwise defeat the `hidden` attribute in a real browser (jsdom ignores CSS)."""
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important", TEMPLATE_HTML)


# --- Content-Security-Policy (Switch P4-2) ------------------------------------------------------

def _csp(html):
    parsed = _parse(html)
    return next(a["content"] for t, a in parsed.tags if t == "meta" and a.get("http-equiv") == "Content-Security-Policy"), parsed


def test_the_page_carries_a_csp_that_allows_only_its_own_script_by_hash():
    import base64
    import hashlib

    html = render_test_quality_html(_payload())
    policy, parsed = _csp(html)
    digest = base64.b64encode(hashlib.sha256(parsed.scripts[0].encode("utf-8")).digest()).decode("ascii")

    assert f"script-src 'sha256-{digest}'" in policy
    assert "default-src 'none'" in policy and "img-src data:" in policy
    assert "unsafe-inline" not in policy.split("script-src")[1].split(";")[0]
    assert "__REPORT_CSP_HASH__" not in html
    assert not re.search(r"https?:|\bunsafe-eval\b|connect-src|\*", policy)


def test_different_data_gives_a_different_script_hash():
    first = _csp(render_test_quality_html(_payload(["a"])))[0]
    second = _csp(render_test_quality_html(_payload(["b"])))[0]

    assert first != second


def _style_rules():
    """Parse only stylesheet blocks once, preserving selector and declaration order."""
    css = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", TEMPLATE_HTML, flags=re.S))
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return tuple(
        (
            tuple(part.strip() for part in selectors.split(",")),
            {key.strip(): value.strip() for key, value in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body)},
        )
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    )


_STYLE_RULES = _style_rules()


def _declarations(selector_part):
    """Merged declarations of every template rule whose selector list contains `selector_part` (later rules win)."""
    merged = {}
    for selectors, declarations in _STYLE_RULES:
        if selector_part in selectors:
            merged.update(declarations)
    return merged


def test_the_language_filter_focus_ring_is_drawn_inside_its_clipping_container():
    """D1: `.seg-toggle { overflow: hidden }` clips a ring drawn outside the button, so the offset must not be positive."""
    assert _declarations(".seg-toggle")["overflow"] == "hidden"
    offset = _declarations(".seg-toggle .seg-btn:focus-visible")["outline-offset"]
    assert int(offset.removesuffix("px")) < 0


def test_the_pressed_language_button_ring_contrasts_with_its_fill():
    """D1: the pressed button is filled with the primary colour, so a primary ring on it would be invisible."""
    pressed = _declarations('.seg-toggle .seg-btn[aria-pressed="true"]:focus-visible')["outline-color"]
    assert "--primary-foreground" in pressed
    assert "--primary," in _declarations('.seg-btn[aria-pressed="true"]')["background"]


# --- Sprint 29 Task 5.2: the closed smell allow-list covers every code an analyzer can emit ------

def _smell_meta():
    block = re.search(r"const SMELL_META = \{(.*?)\n  \};", SCRIPT_JS, re.S).group(1)
    return {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(
        r"'?([\w-]+)'?: \{ label: '([^']+)', cls: '([\w-]+)'", block)}


def test_smell_meta_has_a_label_for_every_python_and_js_smell_code():
    from tests.js_smell_corpus import load_manifest

    codes = load_manifest()["smell_codes"]
    meta = _smell_meta()
    assert set(codes["python_parity"]) | set(codes["js_only_new"]) <= set(meta)
    assert meta["no-matcher"] == ("NO MATCHER", "b-low")
    assert meta["not-throw-only"] == ("NOT-THROW ONLY", "b-low")


def test_hostile_smell_detail_on_the_new_codes_adds_no_element_and_is_data():
    hostile = '</script><img src=x onerror=alert(1)>\u202e'
    payload = _payload(["plain"])
    payload["tests"][0].update(smells=["no-matcher", "not-throw-only"], smell_detail=hostile, flag="smelly-assert")
    html = render_test_quality_html(payload)
    clean = _parse(render_test_quality_html(_payload(["plain"])))
    parsed = _parse(html)

    assert len(parsed.scripts) == 1
    assert _embedded(parsed.scripts[0])["tests"][0]["smell_detail"] == hostile
    assert [t for t, _ in parsed.tags] == [t for t, _ in clean.tags]
    assert unsafe_sinks(SCRIPT_JS) == []


# --- Sprint 29 Task 6.1: the legend (Agent Instructions) explains every badge the report can show --

def _agent_instructions():
    start = TEMPLATE_HTML.index('id="agent-instructions"')
    return TEMPLATE_HTML[start:TEMPLATE_HTML.index("\n  </div>\n", start)]


def _list_item(block, lead):
    return next(li for li in re.findall(r"<li>(.*?)</li>", block, re.S) if lead in li)


def test_the_new_javascript_smell_labels_are_explained_in_the_agent_instructions():
    meta = _smell_meta()
    block = _agent_instructions()

    for code in ("no-matcher", "not-throw-only"):
        assert meta[code][0] in _list_item(block, "Smelly Asserts")
        assert meta[code][0] in _list_item(block, "Harden smelly assertions")


def test_every_smell_badge_label_appears_in_the_agent_instructions_so_a_new_smell_needs_legend_text():
    block = _agent_instructions()

    missing = [label for label, _ in _smell_meta().values() if f"<code>{label}</code>" not in block]
    assert missing == []


def test_the_agent_instructions_legend_is_static_markup_with_no_unsafe_sink():
    assert unsafe_sinks(_agent_instructions()) == []
    assert "innerHTML" not in _agent_instructions()
