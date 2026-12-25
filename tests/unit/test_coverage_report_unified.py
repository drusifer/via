"""Task 4.1: the unified Python + JavaScript test-quality payload (ADR-29-4, ADR-29-7; Switch C4, C8, C11b/d, C15)."""

import json
import os

import coverage
import pytest

from tests.junit_runs import write_junit
from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands.coverage_js_import import import_js_contexts
from via.commands.coverage_metrics import low_coverage_policy
from via.commands.coverage_unified import LANGUAGE_ORDER, _merge_kpis, build_unified_quality_data
from via.db.store import DatabaseStore

PY = "tests/test_app.py::"
JS = "tests/js/m.test.js::"
APP = "def alpha():\n    return 1\n\ndef beta():\n    return 2\n"
MATH = "export function add(a, b) {\n  return a + b;\n}\nexport function sub(a, b) {\n  return a - b;\n}\n"

PY_TESTS = {  # name -> (status, seconds, arcs)
    "test_fast": ("pass", 0.01, {(1, 2)}),
    "test_mid": ("pass", 0.2, {(1, 2)}),  # slow for JS (0.1) but not for Python (0.5)
}
JS_TESTS = [  # (title, status, seconds, lines)
    ("fast add", "pass", 0.01, {"src/math.js": [2]}),
    ("slow add", "pass", 0.2, {"src/math.js": [2]}),
    ("fails sub", "fail", 0.01, {"src/math.js": [5]}),
    ("skipped", "skip", 0.0, {}),
    ("todo", "todo", 0.0, {}),
]


def _write_python(root, tests=PY_TESTS):
    data = root / ".coverage"
    cd = coverage.CoverageData(basename=str(data))
    for name, (_, _, arcs) in tests.items():
        cd.set_context(PY + name)
        cd.add_arcs({str(root / "app.py"): arcs})
    cd.write()
    write_junit(root / "junit.xml", {
        PY + n: {"status": s, "duration_seconds": d, "last_run_at": "2026-12-01T00:00:00"}
        for n, (s, d, _) in tests.items()
    })
    assert cov.import_contexts(str(root), str(data)) == 0
    return data


def _write_js(root, tests=JS_TESTS, name="100-aa.json"):
    cov_dir = root / ".via" / "js" / "cov"
    cov_dir.mkdir(parents=True, exist_ok=True)
    (cov_dir / name).write_text(json.dumps({
        "version": 1, "unmapped_files": 0,
        "tests": [{"test_id": JS + t, "status": s, "duration": d, "lines": lines} for t, s, d, lines in tests],
    }))
    assert import_js_contexts(str(root)) == 0


@pytest.fixture
def root(tmp_path):
    base = tmp_path.resolve()
    (base / "app.py").write_text(APP)
    (base / "src").mkdir()
    (base / "src" / "math.js").write_text(MATH)
    assert run_via(base, "index", ".").returncode == 0
    return base


@pytest.fixture
def mixed(root):
    data = _write_python(root)
    _write_js(root)
    return root, data


def _build(root, data, **kwargs):
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        return build_unified_quality_data(store, str(data), **kwargs)


def _by_title(payload, lang):
    return {t["test_id"].split("::", 1)[1]: t for t in payload["tests"] if t["lang"] == lang}


def _view_rows(model, view):
    """A selection's per-test metric rows, expanded from the compact positional columns."""
    return [dict(zip(model["test_columns"], row)) for row in model["test_metrics"][view["test_metrics"]]]


def _record_browser_result(root, digest, duration=3.0, latest=None):
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.upsert_test_run(
            "playwright:result", "pass", duration, "2026-12-21T22:00:00+00:00",
            language="javascript", runner="playwright",
            details={
                "project": "chromium", "spec_path": "tests/e2e/results.spec.js",
                "title_path": ["Results", "handles <search>"], "repeat_index": 0,
                "outcome": "flaky", "expected_status": "passed", "final_status": "passed",
                "attempts": [{"retry": 0, "status": "failed", "duration_seconds": 1.0},
                             {"retry": 1, "status": "passed", "duration_seconds": duration - 1}],
            },
        )
        published = {"status": "complete", "scope": "complete", "digest": digest,
                     "tests": 1, "started_at": "2026-12-21T22:00:00+00:00"}
        store.set_runner_capture("playwright", {"published": published, "latest": latest or published})


def test_browser_rows_keep_code_metrics_unchanged(mixed):
    root, data = mixed
    before = _build(root, data)
    _record_browser_result(root, "a" * 64, latest={
        "status": "rejected", "scope": "complete", "reason": "browser-unavailable",
    })
    payload = _build(root, data)
    browser = payload["tests"][-1]

    assert browser["runner"] == "playwright"
    assert browser["title"] == "Results › handles <search>"
    assert browser["file"] == "tests/e2e/results.spec.js"
    assert (browser["coverage_status"], browser["cov"]) == ("not-collected", None)
    assert (browser["outcome"], len(browser["attempts"])) == ("flaky", 2)
    assert {row["runner"] for row in payload["tests"][:-1]} == {"pytest", "vitest"}
    assert payload["kpis"]["total_tests"] == before["kpis"]["total_tests"] + 1
    assert payload["runner_summary"]["playwright"]["latest"]["reason"] == "browser-unavailable"
    assert payload["runner_summary"]["playwright"]["duration"] == 3


def test_browser_only_report_has_results_without_measured_code(root):
    _record_browser_result(root, "a" * 64)
    payload = _build(root, root / "missing.coverage")

    assert [row["runner"] for row in payload["tests"]] == ["playwright"]
    overview = payload["coverage_projection"]["selections"]["symbols|all|all|captured"]
    assert overview["covered"] == 0 and overview["eligible"] >= overview["measured"]


def test_default_projection_combines_source_inventory_and_outcomes(mixed):
    root, data = mixed
    _record_browser_result(root, 'a' * 64)
    payload = _build(root, data)
    model = payload['coverage_projection']
    combined = model['selections']['symbols|all|all|captured']
    assert (combined['covered'], combined['eligible'], combined['percentage']) == (3, 4, 75.0)
    rows = _view_rows(model, combined)
    assert len(rows) == 8
    test = next(row for row in rows if payload['tests'][row['index']]['runner'] == 'playwright')
    assert test['covered'] is None
    assert sum(band[0] for band in combined['breadth']) == 4
    assert {payload['tests'][row['index']]['runner'] for row in rows if row['covered'] is not None} == {'pytest', 'vitest'}
    js = model['selections']['symbols|all|javascript|captured']
    assert (js['covered'], js['eligible']) == (2, 2)
    assert {payload['tests'][row['index']]['runner'] for row in _view_rows(model, js)} == {'vitest', 'playwright'}
    pw = model['selections']['symbols|playwright|all|captured']
    assert pw['availability'] == 'unavailable' and pw['percentage'] is None


def test_history_uses_published_browser_digest_and_keys_runs_by_runner_scope(mixed):
    root, data = mixed
    _build(root, data)
    _record_browser_result(root, "a" * 64)
    added = _build(root, data)
    first, second = [run['projection']['selections']['symbols|all|all|captured']['comparison']
                     for run in added['coverage']['history']['runs'][-2:]]
    assert first != second  # adding a runner changes the comparison key: the runs are not comparable
    _record_browser_result(root, "b" * 64, duration=4.0)
    changed = _build(root, data)
    runs = changed['coverage']['history']['runs']
    before, after = [run['projection']['selections']['symbols|all|all|captured'] for run in runs[-2:]]
    assert before['comparison'] == after['comparison']
    assert (before['totals']['duration'], after['totals']['duration']) == (3.43, 4.43)
    assert json.loads(after['scatter'][0][0])[0] in {'pytest', 'vitest'}
    _record_browser_result(root, "b" * 64, duration=4.0, latest={
        "status": "partial", "scope": "partial", "selection": "focused", "digest": "c" * 64, "tests": 1,
    })
    partial = _build(root, data)
    assert partial["coverage"]["history"]["runs"] == changed["coverage"]["history"]["runs"]


# --- language tagging and thresholds ---------------------------------------------------------------

def test_python_only_data_yields_one_language(root):
    payload = _build(root, _write_python(root))

    assert [e["id"] for e in payload["languages"]] == ["python"]
    assert {t["lang"] for t in payload["tests"]} == {"python"}


def test_every_row_is_tagged_with_its_language(mixed):
    payload = _build(*mixed)

    assert {t["lang"] for t in payload["tests"]} == {"python", "javascript"}
    assert all(e["id"] in LANGUAGE_ORDER for e in payload["languages"])


def test_thresholds_are_per_language(mixed):
    payload = _build(*mixed, slow_threshold=0.5, slow_threshold_js=0.1)

    assert {e["id"]: e["slow_threshold"] for e in payload["languages"]} == {"python": 0.5, "javascript": 0.1}
    model = payload["coverage_projection"]
    slow = {
        payload["tests"][row["index"]]["test_id"]
        for row in _view_rows(model, model["selections"]["symbols|all|all|captured"]) if row["slow"]
    }
    assert slow == {JS + "slow add"}  # 0.2 s is slow for JavaScript (0.1) but not for Python (0.5)


def test_the_projection_carries_the_low_coverage_policy_and_each_runners_slow_threshold(mixed):
    model = _build(*mixed, slow_threshold=0.5, slow_threshold_js=0.1)["coverage_projection"]

    assert model["low_coverage"] == low_coverage_policy()
    scopes = model["selections"]["symbols|all|all|captured"]["scopes"]
    assert {scope["runner"]: scope["threshold"] for scope in scopes} == {"pytest": 0.5, "vitest": 0.1}


def test_merge_of_a_single_language_is_the_language_itself():
    one = {"total_tests": 2, "total_dur": 1.0, "slow_dur": 0.5, "slow_pct_time": 50.0, "slow_threshold": 0.5}
    merged = _merge_kpis([one])
    assert merged == one and merged is not one
    both = _merge_kpis([one, one])
    assert (both["total_tests"], both["slow_pct_time"], both["slow_threshold"]) == (4, 50.0, 0.5)


# --- failed / skipped (R5), honesty about what JS cannot tell (R9) -------------------------------

def test_a_failed_javascript_test_with_coverage_is_never_ok(mixed):
    js = _by_title(_build(*mixed), "javascript")

    assert js["fails sub"]["status"] == "fail" and js["fails sub"]["cov"] > 0
    assert (js["fails sub"]["failed"], js["fails sub"]["flag"]) == (True, "failed")
    assert js["fast add"]["flag"] == "ok" and js["fast add"]["failed"] is False


def test_skipped_javascript_tests_are_marked_skipped(mixed):
    js = _by_title(_build(*mixed), "javascript")

    assert (js["skipped"]["skipped"], js["skipped"]["flag"], js["todo"]["status"]) == (True, "skipped", "skip")


def test_python_failures_carry_the_failed_flag(root):
    data = _write_python(root, {**PY_TESTS, "test_boom": ("fail", 0.01, {(4, 5)})})
    py = _by_title(_build(root, data), "python")

    assert py["test_boom"]["failed"] is True and py["test_boom"]["flag"] == "failed"


def test_javascript_has_no_assertion_or_mock_data_and_says_so(mixed):
    payload = _build(*mixed)
    js = _by_title(payload, "javascript")["fast add"]
    entry = next(e for e in payload["languages"] if e["id"] == "javascript")

    assert (js["asserts"], js["smells"], js["mocks_only"]) == (None, [], None)
    assert entry["assertion_note"] == "assertion analysis: not available for JS"
    assert entry["safety_net_note"]["understated"] is True
    assert next(e for e in payload["languages"] if e["id"] == "python")["assertion_note"] is None


def test_efficiency_rows_carry_status_and_language(mixed):
    from via.web.api.coverage import get_test_efficiency

    root, _ = mixed
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        py = get_test_efficiency(store)
        js = get_test_efficiency(store, "javascript")

    assert {(r["language"], r["status"]) for r in py} == {("python", "pass")}
    assert {r["test_id"]: r["status"] for r in js}[JS + "fails sub"] == "fail"
    assert {r["language"] for r in js} == {"javascript"}
    assert all(r["mock_call_count"] is None and r["mocks_only"] is None for r in js)


def test_javascript_symbol_coverage_counts_symbols_not_statements(mixed):
    payload = _build(*mixed)
    js = payload["coverage_projection"]["selections"]["symbols|all|javascript|captured"]

    assert (js["eligible"], js["covered"], js["percentage"]) == (2, 2, 100.0)
    assert payload["coverage_projection"]["selections"]["symbols|all|all|captured"]["eligible"] == 4  # both languages


# --- the payload carries only report-safe values -------------------------------------------------

def test_a_project_with_no_javascript_data_has_no_javascript_entry(root):
    payload = _build(root, _write_python(root))

    assert [e["id"] for e in payload["languages"]] == ["python"]


def test_the_payload_has_no_environment_value_absolute_path_or_home(mixed, monkeypatch):
    root, data = mixed
    canary = "CANARY-7f3a9c-do-not-leak"
    monkeypatch.setenv("VIA_USER_CONFIG", f"/home/x/{canary}")
    monkeypatch.setenv("VIA_JS_ROOTS", canary)
    monkeypatch.setenv("SECRET_TOKEN", canary)
    text = json.dumps(_build(root, data))

    assert canary not in text
    for needle in (str(root), os.path.expanduser("~"), "VIA_USER_CONFIG", "SECRET_TOKEN"):
        assert needle not in text


def test_a_stored_language_outside_the_allow_list_never_reaches_the_payload(mixed):
    root, data = mixed
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.upsert_test_run("tests/x.test.rb::weird", "pass", 0.5, "t", language="ruby\"><img>")
    payload = _build(root, data)

    assert "ruby" not in json.dumps(payload)
    assert {t["lang"] for t in payload["tests"]} <= set(LANGUAGE_ORDER)


def test_importer_footer_and_parse_warnings_reach_the_projection_notes(root):
    _write_js(root)
    (root / ".via" / "js" / "cov" / "101-bb.json").write_text("{ not json")
    assert import_js_contexts(str(root)) == 0
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.set_metadata("parse_warnings", json.dumps({"a.ts": "x", "b.ts": "y"}))
    notes = _build(root, root / ".coverage")["coverage_projection"]["notes"]

    assert "2 files had parser diagnostics" in notes
    assert any("worker files ignored" in line for line in notes)


def test_no_results_at_all_is_an_error_with_a_fix(root):
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store, pytest.raises(ValueError, match="via coverage report"):
        build_unified_quality_data(store, str(root / ".coverage"))


# --- the flagged count has one definition -------------------------------------------------------

def _py_with_failures(root):
    return _write_python(root, {
        **PY_TESTS,
        "test_boom": ("fail", 0.01, {(1, 2)}),
        "test_skipped": ("skip", 0.0, set()),
    })


def test_a_failing_python_test_is_flagged_but_a_skipped_one_never_is(root):
    data = _py_with_failures(root)
    payload = _build(root, data)
    py = _by_title(payload, "python")

    assert (py["test_boom"]["flag"], py["test_boom"]["failed"]) == ("failed", True)
    assert py["test_skipped"]["skipped"] is True
    assert payload["kpis"]["flagged_total"] == payload["kpis"]["flagged_count"] == 1


def test_python_flagged_count_agrees_across_kpis_and_retained_history(root):
    data = _py_with_failures(root)
    payload = _build(root, data)
    total = payload["kpis"]["flagged_total"]

    state = json.loads((root / ".via" / "coverage_history.json").read_text())
    assert state["runs"][-1]["projection"]["selections"]["symbols|all|all|captured"]["totals"]["flagged"] == total

    _write_python(root, {**PY_TESTS, "test_boom": ("fail", 0.01, {(1, 2)}), "test_boom2": ("fail", 0.01, {(1, 2)})})
    second = _build(root, root / ".coverage")
    runs = second["coverage"]["history"]["runs"]
    flagged = [run["projection"]["selections"]["symbols|all|all|captured"]["totals"]["flagged"] for run in runs]
    assert flagged == [total, second["kpis"]["flagged_total"]]
    assert flagged[1] > flagged[0]
