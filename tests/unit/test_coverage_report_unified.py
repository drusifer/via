"""Task 4.1: the unified Python + JavaScript test-quality payload (ADR-29-4, ADR-29-7; Switch C4, C8, C11b/d, C15)."""

import json
import os
from pathlib import Path

import coverage
import pytest

from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands.coverage_js_import import import_js_contexts
from via.commands.coverage_report import build_test_quality_data
from via.commands.coverage_unified import (
    LANGUAGE_ALLOW_LIST,
    REASONS,
    _merge_kpis,
    build_unified_quality_data,
    normalize_run_info,
)
from via.commands.requirement_evidence import capture_requirement_revisions, record_pytest_requirements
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
    (root / ".via" / "test_runs.json").write_text(json.dumps({
        PY + n: {"status": s, "duration_seconds": d, "last_run_at": "2026-12-01T00:00:00"}
        for n, (s, d, _) in tests.items()
    }))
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
    kwargs.setdefault("update_history", False)
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        return build_unified_quality_data(store, str(data), **kwargs)


def _by_title(payload, lang):
    return {t["test_id"].split("::", 1)[1]: t for t in payload["tests"] if t["lang"] == lang}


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


def test_browser_rows_keep_code_metrics_and_symbol_positions_unchanged(mixed):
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
    assert (browser["coverage_status"], browser["cov"], browser["overlap_pct"]) == ("not-collected", None, None)
    assert (browser["outcome"], len(browser["attempts"])) == ("flaky", 2)
    assert {row["runner"] for row in payload["tests"][:-1]} == {"pytest", "vitest"}
    for key in ("kpis", "symbols", "files", "breadth_by_lang", "coverage_by_lang"):
        assert payload[key] == before[key]
    assert payload["runner_summary"]["playwright"]["latest"]["reason"] == "browser-unavailable"
    assert payload["runner_summary"]["playwright"]["duration"] == 3


def test_browser_only_report_has_results_without_measured_code(root):
    _record_browser_result(root, "a" * 64)
    payload = _build(root, root / "missing.coverage")

    assert payload["overlap_mode"] is None
    assert payload["coverage_status"] == "not-collected"
    assert payload["coverage_by_lang"] == {}
    assert payload["symbols"] == []
    assert [row["runner"] for row in payload["tests"]] == ["playwright"]


def test_default_projection_combines_source_inventory_and_outcomes(mixed):
    root, data = mixed
    _record_browser_result(root, 'a' * 64)
    payload = _build(root, data)
    model = payload['coverage_projection']
    combined = model['selections']['symbols|all|all|captured']
    assert (combined['covered'], combined['eligible'], combined['percentage']) == (3, 4, 75.0)
    assert len(combined['tests']) == 8
    test = next(row for row in combined['tests'] if payload['tests'][row['index']]['runner'] == 'playwright')
    assert test['covered'] is None
    assert sum(band[0] for band in combined['breadth']) == 4
    assert {payload['tests'][row['index']]['runner'] for row in combined['scatter']} == {'pytest', 'vitest'}
    js = model['selections']['symbols|all|javascript|captured']
    assert (js['covered'], js['eligible']) == (2, 2)
    assert {payload['tests'][row['index']]['runner'] for row in js['tests']} == {'vitest', 'playwright'}
    pw = model['selections']['symbols|playwright|all|captured']
    assert pw['availability'] == 'unavailable' and pw['percentage'] is None


def test_history_uses_published_browser_digest_and_rejects_incompatible_runner_scope(mixed):
    root, data = mixed
    _build(root, data, update_history=True)
    _record_browser_result(root, "a" * 64)
    added = _build(root, data, update_history=True)
    assert added["coverage"]["runner_comparison"]["status"] == "incompatible-scope"
    _record_browser_result(root, "b" * 64, duration=4.0)
    changed = _build(root, data, update_history=True)
    assert changed["coverage"]["runner_comparison"] == {
        "status": "comparable", "test_count": {"before": 8, "after": 8, "delta": 0},
        "duration": {"before": 3.43, "after": 4.43, "delta": 1.0},
    }
    runs = changed['coverage']['history']['runs']
    before, after = [run['projection']['selections']['symbols|all|all|captured'] for run in runs[-2:]]
    assert before['key'] == after['key']
    assert (before['totals']['duration'], after['totals']['duration']) == (3.43, 4.43)
    assert json.loads(after['scatter'][0][0])[0] in {'pytest', 'vitest'}
    _record_browser_result(root, "b" * 64, duration=4.0, latest={
        "status": "partial", "scope": "partial", "selection": "focused", "digest": "c" * 64, "tests": 1,
    })
    partial = _build(root, data, update_history=True)
    assert partial["coverage"]["history"]["runs"] == changed["coverage"]["history"]["runs"]


# --- language tagging, thresholds, overlap pools -------------------------------------------------

def test_python_only_data_yields_one_language_and_matches_the_python_wrapper(root):
    data = _write_python(root)
    unified = _build(root, data)
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        legacy = build_test_quality_data(store, str(data), update_history=False)

    assert [e["id"] for e in unified["languages"]] == ["python"]
    assert list(unified["kpis_by_lang"]) == ["python"]
    assert {t["lang"] for t in unified["tests"]} == {"python"}
    for key in ("kpis", "tests", "files", "symbols", "overlap_mode"):
        assert unified[key] == legacy[key]
    assert all(len(entry) == 3 for entry in unified["symbols"])  # Python rows keep the pre-language shape


def test_requirements_are_optional_and_link_an_attested_pytest_row(root):
    data = _write_python(root)
    assert "requirements" not in _build(root, data)
    for path in ("via/web/template.py", "tests/unit/test_web_template.py"):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((Path(__file__).resolve().parents[2] / path).read_bytes())
    test_id = "tests/unit/test_web_template.py::TestHTMLTemplate::test_has_run_btn"
    revision = capture_requirement_revisions(str(root), "pytest")
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.upsert_test_run(test_id, "pass", 0.1, "2026-12-21T20:20:00",
                              details={"requirements_attested": True})
        record_pytest_requirements(store, {
            test_id: {"status": "pass", "last_run_at": "2026-12-21T20:20:00",
                      "evidence_complete": True, "expected_failure": False,
                      "evidence_revisions": revision},
        })
    payload = _build(root, data)
    requirements = payload["requirements"]
    assert requirements["counts"] == {"verified": 1, "failed": 0, "not-run": 0, "missing-test": 3}
    assert requirements["items"][0]["tests"][0]["test_id"] == test_id
    assert test_id in {row["test_id"] for row in payload["tests"]}


def test_every_row_and_symbol_is_tagged_with_its_language(mixed):
    payload = _build(*mixed)

    assert {t["lang"] for t in payload["tests"]} == {"python", "javascript"}
    assert {f["lang"] for f in payload["files"]} == {"python", "javascript"}
    langs = {entry[0].split(":")[0]: (entry[3] if len(entry) > 3 else "python") for entry in payload["symbols"]}
    assert langs == {"app.py": "python", "src/math.js": "javascript"}
    assert all(e["id"] in LANGUAGE_ALLOW_LIST for e in payload["languages"])


def test_thresholds_are_per_language(mixed):
    payload = _build(*mixed, slow_threshold=0.5, slow_threshold_js=0.1)

    assert payload["kpis_by_lang"]["python"]["slow_threshold"] == 0.5
    assert payload["kpis_by_lang"]["javascript"]["slow_threshold"] == 0.1
    assert payload["kpis_by_lang"]["python"]["slow_count"] == 0  # test_mid is 0.2 s
    assert payload["kpis_by_lang"]["javascript"]["slow_count"] == 1  # "slow add" is 0.2 s
    assert {e["id"]: e["slow_threshold"] for e in payload["languages"]} == {"python": 0.5, "javascript": 0.1}


def test_a_javascript_test_never_overlaps_a_python_test(mixed):
    payload = _build(*mixed, slow_threshold=0.05, slow_threshold_js=0.05)
    py_ids = {t["test_id"] for t in payload["tests"] if t["lang"] == "python"}
    js = _by_title(payload, "javascript")

    assert js["slow add"]["subsumed"] is True
    assert js["slow add"]["peer"] == JS + "fast add"
    for t in payload["tests"]:
        if t["peer"]:
            assert (t["peer"] in py_ids) == (t["lang"] == "python")


def test_overall_kpis_blend_the_languages(mixed):
    payload = _build(*mixed)
    py, js = payload["kpis_by_lang"]["python"], payload["kpis_by_lang"]["javascript"]

    assert payload["kpis"]["total_tests"] == py["total_tests"] + js["total_tests"]
    assert payload["kpis"]["total_dur"] == round(py["total_dur"] + js["total_dur"], 1)
    assert payload["kpis"]["slow_threshold"] == py["slow_threshold"]


def test_merge_of_a_single_language_is_the_language_itself():
    one = {"total_tests": 2, "total_dur": 1.0, "slow_dur": 0.5, "slow_pct_time": 50.0, "slow_threshold": 0.5,
           "smell_counts": {"x": 1}}
    merged = _merge_kpis([one])
    assert merged == one and merged is not one
    both = _merge_kpis([one, {**one, "smell_counts": {"x": 2, "y": 1}}])
    assert (both["total_tests"], both["smell_counts"], both["slow_pct_time"]) == (4, {"x": 3, "y": 1}, 50.0)


# --- failed / skipped (R5), honesty about what JS cannot tell (R9) -------------------------------

def test_a_failed_javascript_test_with_coverage_is_never_ok(mixed):
    js = _by_title(_build(*mixed), "javascript")

    assert js["fails sub"]["status"] == "fail" and js["fails sub"]["cov"] > 0
    assert (js["fails sub"]["failed"], js["fails sub"]["flag"]) == (True, "failed")
    assert js["fast add"]["flag"] == "ok" and js["fast add"]["failed"] is False


def test_skipped_javascript_tests_are_counted_apart_from_the_averages(mixed):
    payload = _build(*mixed)
    js_kpis = payload["kpis_by_lang"]["javascript"]
    js = _by_title(payload, "javascript")

    assert (js["skipped"]["skipped"], js["skipped"]["flag"], js["todo"]["status"]) == (True, "skipped", "skip")
    assert js_kpis["skipped_count"] == 2 and js_kpis["failed_count"] == 1
    assert js_kpis["total_tests"] == 3  # pass, pass, fail
    assert sum(f["tests"] for f in payload["files"] if f["lang"] == "javascript") == 3


def test_python_failures_keep_their_pinned_flag_but_carry_the_failed_boolean(root):
    data = _write_python(root, {**PY_TESTS, "test_boom": ("fail", 0.01, {(4, 5)})})
    py = _by_title(_build(root, data), "python")

    assert py["test_boom"]["failed"] is True and py["test_boom"]["flag"] == "ok"  # golden-pinned classification


def test_javascript_has_no_assertion_or_mock_data_and_says_so(mixed):
    payload = _build(*mixed)
    js = _by_title(payload, "javascript")["fast add"]
    entry = next(e for e in payload["languages"] if e["id"] == "javascript")

    assert (js["asserts"], js["smells"], js["mocks"], js["mocks_only"], js["imp"]) == (None, [], None, None, None)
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


def test_javascript_symbol_coverage_replaces_module_coverage(mixed):
    payload = _build(*mixed)
    js = payload["coverage_by_lang"]["javascript"]

    assert js["kind"] == "symbol" and payload["coverage_by_lang"]["python"]["kind"] == "module"
    assert (js["total_symbols"], js["covered_symbols"], js["stmts"], js["branches"]) == (2, 2, None, None)
    assert js["cov_pct"] == 100.0
    assert payload["coverage"]["total_symbols"] == payload["coverage_by_lang"]["python"]["total_symbols"]


# --- run status: never silent (ADR-29-5) --------------------------------------------------------

def test_a_language_that_was_not_run_is_reported_with_its_old_results_as_stale(mixed):
    root, data = mixed
    payload = _build(root, data, run_info={
        "python": {"ran": True},
        "javascript": {"ran": False, "reason": "disabled", "detail": "disabled by --no-js"},
    })
    entry = next(e for e in payload["languages"] if e["id"] == "javascript")

    assert (entry["ran"], entry["status"], entry["reason"], entry["detail"]) == (False, "stale", "disabled", "disabled by --no-js")
    assert entry["tests"] == 5 and entry["last_run"]
    assert entry["fix"] == "via coverage run"
    assert {t["lang"] for t in payload["tests"]} == {"python", "javascript"}


def test_a_language_that_was_not_run_and_has_no_data_says_no_data(root):
    data = _write_python(root)
    payload = _build(root, data, run_info={
        "python": {"ran": True},
        "javascript": {"ran": False, "reason": "not-installed", "detail": "node was not found", "fix": "install node"},
    })
    entry = payload["languages"][1]

    assert (entry["id"], entry["status"], entry["tests"], entry["fix"]) == ("javascript", "no-data", 0, "install node")
    assert "javascript" not in payload["kpis_by_lang"]


def test_a_javascript_only_run_lists_the_failing_and_skipped_tests(root):
    _write_js(root)
    payload = _build(root, root / ".coverage", run_info={
        "python": {"ran": False, "reason": "disabled", "detail": "disabled by --js-only"},
        "javascript": {"ran": True, "versions": {"vitest": "4.0.1", "node": "v22.1.0"}},
    })
    js = _by_title(payload, "javascript")

    assert payload["lang"] == "javascript" and [e["id"] for e in payload["languages"]] == ["python", "javascript"]
    assert payload["languages"][0]["status"] == "no-data"
    assert payload["languages"][1]["tool_version"] == "vitest 4.0.1, node v22.1.0"
    assert {(t["status"], t["flag"]) for t in js.values() if t["failed"] or t["skipped"]} == {("fail", "failed"), ("skip", "skipped")}
    assert payload["kpis"]["total_tests"] == 3


def test_a_project_with_no_javascript_intent_has_no_javascript_entry(root):
    data = _write_python(root)
    payload = _build(root, data, run_info={"python": {"ran": True, "scope": "app"}})

    assert [e["id"] for e in payload["languages"]] == ["python"]
    assert payload["source_scope"] == {"python": "app"}


def test_a_reason_outside_the_closed_enum_degrades_to_unknown(root):
    info = normalize_run_info({"javascript": {"ran": False, "reason": "<script>", "detail": "x"}}, root)

    assert info["javascript"]["reason"] == "unknown" and "unknown" in REASONS
    assert normalize_run_info(None, root) is None
    assert normalize_run_info({"javascript": "junk", "ruby": {"ran": True}}, root) == {}


def test_detail_is_one_clean_capped_line_without_paths_or_control_characters(root):
    nasty = f"boom\x1b[31m\nline2 at {root}/src/x.js and {os.path.expanduser('~')}/.cache " + "z" * 500
    info = normalize_run_info({"javascript": {"ran": False, "reason": "run-failed", "detail": nasty}}, root)
    detail = info["javascript"]["detail"]

    assert len(detail) <= 200 and "\x1b" not in detail and "\n" not in detail
    assert str(root) not in detail and os.path.expanduser("~") not in detail


def test_tool_versions_are_version_shaped_and_name_allow_listed(root):
    info = normalize_run_info({"javascript": {"ran": True, "versions": {
        "vitest": "4.0.1", "node": "/usr/local/bin/node", "evil": "1.0", "x" * 40: "1",
    }}}, root)

    assert info["javascript"]["versions"] == {"vitest": "4.0.1", "node": "unknown"}


# --- C4, C15: nothing from the environment or the machine layout reaches the report --------------

def test_the_payload_has_no_environment_value_absolute_path_or_home(mixed, monkeypatch):
    root, data = mixed
    canary = "CANARY-7f3a9c-do-not-leak"
    monkeypatch.setenv("VIA_USER_CONFIG", f"/home/x/{canary}")
    monkeypatch.setenv("VIA_JS_ROOTS", canary)
    monkeypatch.setenv("SECRET_TOKEN", canary)
    payload = _build(root, data, run_info={
        "python": {"ran": True, "scope": "app"},
        "javascript": {"ran": False, "reason": "run-failed", "detail": f"failed in {root}/src with {canary}"},
    })
    text = json.dumps(payload)

    assert canary in text  # only the detail the caller itself supplied, never an env lookup
    for needle in (str(root), os.path.expanduser("~"), "VIA_USER_CONFIG", "SECRET_TOKEN"):
        assert needle not in text.replace(canary, "")
    clean = _build(root, data)
    assert canary not in json.dumps(clean)
    assert str(root) not in json.dumps(clean)


# --- C11b: language allow-list ------------------------------------------------------------------

def test_a_stored_language_outside_the_allow_list_never_reaches_the_payload(mixed):
    root, data = mixed
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.upsert_test_run("tests/x.test.rb::weird", "pass", 0.5, "t", language="ruby\"><img>")
    payload = _build(root, data)

    assert "ruby" not in json.dumps(payload)
    assert {t["lang"] for t in payload["tests"]} <= LANGUAGE_ALLOW_LIST


# --- C8: footers, parse warnings -----------------------------------------------------------------

def test_importer_footer_and_parse_warnings_reach_the_payload(root):
    _write_js(root)
    (root / ".via" / "js" / "cov" / "101-bb.json").write_text("{ not json")
    assert import_js_contexts(str(root)) == 0
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        store.set_metadata("parse_warnings", json.dumps({"a.ts": "x", "b.ts": "y"}))
    payload = _build(root, root / ".coverage", run_info={"python": {"ran": False, "reason": "disabled"}, "javascript": {"ran": True}})

    assert payload["parse_warnings"] == 2
    assert any("worker files ignored" in line for line in payload["import_notes"])


def test_no_results_at_all_is_an_error_with_a_fix(root):
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store, pytest.raises(ValueError, match="Fix:"):
        build_unified_quality_data(store, str(root / ".coverage"), update_history=False, languages=("javascript",))


def test_missing_python_coverage_data_is_still_an_error_when_python_ran(root):
    _write_python(root)
    (root / ".coverage").unlink()
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store, pytest.raises(ValueError, match="not found"):
        build_unified_quality_data(store, str(root / ".coverage"), update_history=False)


def test_stale_python_without_its_coverage_file_degrades_instead_of_failing(root):
    data = _write_python(root)
    _write_js(root)
    data.unlink()
    payload = _build(root, data, run_info={"python": {"ran": False, "reason": "disabled"}, "javascript": {"ran": True}})
    entry = payload["languages"][0]

    assert entry["status"] == "stale" and entry["data_note"]
    assert _by_title(payload, "python")


# --- one flagged rule on the server and the client (Gate 4 B1) -----------------------------------

def _py_with_failures(root):
    return _write_python(root, {
        **PY_TESTS,
        "test_boom": ("fail", 0.01, {(1, 2)}),   # covers symbols, so its quality flag stays `ok`
        "test_skipped": ("skip", 0.0, set()),
    })


def test_a_failing_python_test_is_flagged_but_a_skipped_one_never_is(root):
    data = _py_with_failures(root)
    payload = _build(root, data)
    py = _by_title(payload, "python")
    k = payload["kpis_by_lang"]["python"]

    assert (py["test_boom"]["flag"], py["test_boom"]["failed"]) == ("ok", True)  # golden-pinned flag
    assert py["test_skipped"]["skipped"] is True
    assert k["flagged_total"] == sum(1 for t in py.values() if not t["skipped"] and (t["failed"] or t["flag"] != "ok"))
    assert k["flagged_total"] == k["flagged_count"] + 1  # `flagged_count` stays the golden-pinned quality-flag count
    assert (k["failed_count"], k["skipped_count"]) == (1, 1)
    assert k["total_tests"] == len(py)  # Python skipped tests ARE in the totals (unlike JavaScript)


def test_python_flagged_count_agrees_across_kpis_history_and_comparison(root):
    data = _py_with_failures(root)
    payload = _build(root, data, update_history=True)
    total = payload["kpis"]["flagged_total"]

    state = json.loads((root / ".via" / "coverage_history.json").read_text())
    assert state["current"]["flagged_count"] == total
    assert state["current"]["by_lang"]["python"]["flagged_count"] == total

    _write_python(root, {**PY_TESTS, "test_boom": ("fail", 0.01, {(1, 2)}), "test_boom2": ("fail", 0.01, {(1, 2)})})
    second = _build(root, root / ".coverage", update_history=True)
    cmp = second["coverage"]["comparison"]
    assert cmp["flagged_count"] == {"before": total, "after": second["kpis"]["flagged_total"], "delta": second["kpis"]["flagged_total"] - total}
    assert cmp["by_lang"]["python"]["flagged_count"]["before"] == total


def test_javascript_flagged_total_matches_its_flags(mixed):
    k = _build(*mixed)["kpis_by_lang"]["javascript"]

    assert k["flagged_total"] == k["flagged_count"] == 2  # failed + slow-low; skipped tests are never flagged


def test_symbol_rows_keep_three_elements_for_python_and_add_the_language_for_others(mixed):
    rows = _build(*mixed)["symbols"]

    assert {len(r) for r in rows if r[0].startswith("app.py")} == {3}
    assert {r[3] for r in rows if r[0].startswith("src/")} == {"javascript"}
    assert all(isinstance(r[2], list) for r in rows)  # indexes into tests[]; the report is the only reader of these rows
