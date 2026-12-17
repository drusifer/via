"""Sprint 29 Phase 3 closeout: two invariants checked as fast unit tests.

1. After the pytest plugin records a run and an import runs, `test_runs` has one
   row per collected test (Python, JavaScript, and both together).
2. The language-aware Python import yields the same `covered-by` edges as the
   pre-language (Python-only) behaviour, pinned here as a literal baseline.
"""

import json
import sqlite3
from types import SimpleNamespace

import coverage
import pytest

from tests.plugin_state import swapped_test_runs
from tests.via_runner import run_via
from via import pytest_plugin
from via.commands import coverage as cov
from via.commands.coverage_js_import import import_js_contexts
from via.core.constants import EXIT_SUCCESS

APP = "def alpha():\n    return 1\n\ndef beta():\n    return 2\n"
T = "tests/test_app.py::"


def _report(nodeid, when, outcome, duration=0.01):
    return SimpleNamespace(nodeid=nodeid, when=when, outcome=outcome, duration=duration)


def _record(root, outcomes):
    """Drive the real plugin hooks for *outcomes* ({nodeid: (setup, call)}) and write test_runs.json."""
    with swapped_test_runs():
        for nodeid, (setup, call) in outcomes.items():
            pytest_plugin.pytest_runtest_logreport(_report(nodeid, "setup", setup))
            if call is not None:
                pytest_plugin.pytest_runtest_logreport(_report(nodeid, "call", call))
            pytest_plugin.pytest_runtest_logreport(_report(nodeid, "teardown", "passed"))
        pytest_plugin.pytest_sessionfinish(SimpleNamespace(config=SimpleNamespace(rootdir=str(root))), 0)


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()
    (root / "app.py").write_text(APP)
    (root / "src").mkdir()
    (root / "src" / "math.js").write_text("export function add(a, b) {\n  return a + b;\n}\n")
    assert run_via(root, "index", ".").returncode == 0
    return root


def _write_coverage(root, contexts):
    data = root / ".coverage"
    cd = coverage.CoverageData(basename=str(data))
    for ctx, lines in contexts.items():
        cd.set_context(ctx)
        cd.add_lines({str(root / "app.py"): lines})
    cd.write()
    return data


def _query(root, sql):
    with sqlite3.connect(str(root / ".via" / "index.db")) as conn:
        return conn.execute(sql).fetchall()


def _covered_by(root):
    return _query(
        root,
        "SELECT t.symbol_name, s.symbol_name, r.reference_type FROM symbol_references r "
        "JOIN symbols s ON s.id = r.from_symbol_id JOIN symbols t ON t.id = r.to_symbol_id "
        "WHERE r.reference_type = 'covered-by' ORDER BY 1, 2",
    )


PY_OUTCOMES = {
    T + "test_pass": ("passed", "passed"),
    T + "test_fail": ("passed", "failed"),
    T + "test_skip": ("skipped", None),
    T + "test_setup_error": ("failed", None),
}


def test_python_test_runs_row_count_equals_collected_tests(project, monkeypatch):
    _record(project, PY_OUTCOMES)
    data = _write_coverage(project, {T + "test_pass": {2}, T + "test_fail": {5}})

    assert cov.import_contexts(str(project), str(data)) == EXIT_SUCCESS

    rows = _query(project, "SELECT test_id, status, language FROM test_runs ORDER BY test_id")
    assert len(rows) == len(PY_OUTCOMES)
    assert {r[0] for r in rows} == set(PY_OUTCOMES)
    assert {r[0]: r[1] for r in rows} == {
        T + "test_pass": "pass", T + "test_fail": "fail", T + "test_skip": "skip", T + "test_setup_error": "error",
    }
    assert {r[2] for r in rows} == {"python"}


def test_javascript_test_runs_row_count_equals_collected_tests(project):
    tests = [
        {"test_id": f"t.test.js::{n}", "status": s, "duration": 0.01, "lines": lines}
        for n, s, lines in [
            ("pass", "pass", {"src/math.js": [2]}),
            ("fail", "fail", {"src/math.js": [2]}),
            ("skip", "skip", {}),
            ("todo", "todo", {}),
        ]
    ]
    cov_dir = project / ".via" / "js" / "cov"
    cov_dir.mkdir(parents=True)
    (cov_dir / "100-aa.json").write_text(json.dumps({"version": 1, "unmapped_files": 0, "tests": tests}))

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    rows = _query(project, "SELECT test_id, language FROM test_runs")
    assert len(rows) == len(tests)
    assert {r[0] for r in rows} == {t["test_id"] for t in tests}
    assert {r[1] for r in rows} == {"javascript"}


def test_mixed_import_keeps_one_row_per_collected_test_per_language(project, monkeypatch):
    cov_dir = project / ".via" / "js" / "cov"
    cov_dir.mkdir(parents=True)
    js = [{"test_id": "t.test.js::a", "status": "pass", "duration": 0.01, "lines": {"src/math.js": [2]}}]
    (cov_dir / "100-aa.json").write_text(json.dumps({"version": 1, "unmapped_files": 0, "tests": js}))
    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    _record(project, PY_OUTCOMES)
    data = _write_coverage(project, {T + "test_pass": {2}})

    assert cov.import_contexts(str(project), str(data)) == EXIT_SUCCESS

    counts = dict(_query(project, "SELECT language, COUNT(*) FROM test_runs GROUP BY language"))
    assert counts == {"python": len(PY_OUTCOMES), "javascript": len(js)}


# Baseline: the Python-only import (pre-Sprint 29) linked each test symbol to the
# functions whose body lines it executed. Pinned literally so a regression in the
# language-aware path cannot change it silently.
BASELINE_EDGES = [
    (T + "test_a", "alpha", "covered-by"),
    (T + "test_ab", "alpha", "covered-by"),
    (T + "test_ab", "beta", "covered-by"),
    (T + "test_b", "beta", "covered-by"),
]
CONTEXTS = {T + "test_a": {2}, T + "test_b": {5}, T + "test_ab": {2, 5}}


def _py_import(root, **kwargs):
    run_via(root, "index", ".")
    (root / ".via" / "test_runs.json").write_text(json.dumps({
        t: {"status": "pass", "duration_seconds": 0.1, "last_run_at": "2026-01-01T00:00:00"} for t in CONTEXTS
    }))
    data = _write_coverage(root, CONTEXTS)
    assert cov.import_contexts(str(root), str(data), **kwargs) == EXIT_SUCCESS
    return _covered_by(root)


def test_python_covered_by_edges_match_the_python_only_baseline(project):
    assert _py_import(project) == BASELINE_EDGES


def test_explicit_python_language_edges_are_identical_to_the_default(project):
    default = _py_import(project)
    explicit = _py_import(project, language="python")
    assert explicit == default == BASELINE_EDGES


def test_python_edges_are_unchanged_by_a_javascript_import(project):
    before = _py_import(project)
    cov_dir = project / ".via" / "js" / "cov"
    cov_dir.mkdir(parents=True)
    js = [{"test_id": "t.test.js::a", "status": "pass", "duration": 0.01, "lines": {"src/math.js": [2]}}]
    (cov_dir / "100-aa.json").write_text(json.dumps({"version": 1, "unmapped_files": 0, "tests": js}))
    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    py_edges = [e for e in _covered_by(project) if e[0].startswith(T)]
    assert py_edges == before == BASELINE_EDGES


# --- Python linker shapes the baseline above does not reach -----------------------------------

BOX = (
    "class Box:\n"          # 1
    "    def put(self):\n"  # 2
    "        return 1\n"    # 3
    "\n"                    # 4
    "    def get(self):\n"  # 5
    "        return 2\n"    # 6
    "\n"                    # 7
    "def top():\n"          # 8
    "    return 3\n"        # 9
)
OTHER = "def gamma():\n    return 1\n"


@pytest.fixture
def shapes_project(tmp_path):
    root = tmp_path.resolve()
    (root / "box.py").write_text(BOX)
    (root / "other.py").write_text(OTHER)
    assert run_via(root, "index", ".").returncode == 0
    return root


def _import_shapes(root, contexts):
    """contexts: test name -> {file name: lines}. Returns the covered-by edges as (test, symbol)."""
    (root / ".via" / "test_runs.json").write_text(json.dumps({
        T + t: {"status": "pass", "duration_seconds": 0.1, "last_run_at": "2026-01-01T00:00:00"} for t in contexts
    }))
    data = root / ".coverage"
    cd = coverage.CoverageData(basename=str(data))
    for name, files in contexts.items():
        cd.set_context(T + name)
        cd.add_lines({str(root / f): lines for f, lines in files.items()})
    cd.write()
    assert cov.import_contexts(str(root), str(data)) == EXIT_SUCCESS
    return [(t.removeprefix(T), s) for t, s, _ in _covered_by(root)]


def test_method_hits_link_the_method_and_defer_the_class_to_its_covered_methods(shapes_project):
    edges = _import_shapes(shapes_project, {"test_put": {"box.py": {3}}, "test_get": {"box.py": {6}}})

    assert sorted(edges) == [
        ("test_get", "Box"), ("test_get", "get"),
        ("test_put", "Box"), ("test_put", "put"),
    ]


def test_a_class_with_methods_is_not_linked_by_a_class_header_hit_alone(shapes_project):
    assert _import_shapes(shapes_project, {"test_put": {"box.py": {1, 3}}}) == [
        ("test_put", "Box"), ("test_put", "put"),
    ]
    assert not [e for e in _covered_by(shapes_project) if e[1] == "get"]


def test_a_header_line_only_hit_creates_no_edge(shapes_project):
    """`def`/`class` header lines run at import time; only body lines count as coverage."""
    assert _import_shapes(shapes_project, {"test_import": {"box.py": {1, 2, 5, 8}}}) == []


def test_one_test_hitting_several_files_links_symbols_in_each(shapes_project):
    edges = _import_shapes(shapes_project, {
        "test_both": {"box.py": {9}, "other.py": {2}},
        "test_one": {"other.py": {2}},
    })

    assert sorted(edges) == [("test_both", "gamma"), ("test_both", "top"), ("test_one", "gamma")]


def _request(nodeid="a::t"):
    return SimpleNamespace(node=SimpleNamespace(nodeid=nodeid))


def test_the_autouse_guard_fires_when_a_test_clears_the_plugin_run_history():
    """Drive the guard fixture by hand: it must pass untouched and fail on a clear or a replace."""
    from tests.conftest import _guard_pytest_plugin_state

    guard = _guard_pytest_plugin_state.__wrapped__
    with swapped_test_runs({"a::t": {"status": "pass"}}):
        untouched = guard(_request())
        next(untouched)
        with pytest.raises(StopIteration):
            next(untouched)

        cleared = guard(_request())
        next(cleared)
        pytest_plugin._TEST_RUNS.clear()
        with pytest.raises(AssertionError, match="cleared"):
            next(cleared)

        pytest_plugin._TEST_RUNS["a::t"] = {"status": "pass"}
        replaced = guard(_request())
        next(replaced)
        with swapped_test_runs({"a::t": {"status": "pass"}}):
            with pytest.raises(AssertionError, match="replaced"):
                next(replaced)


def test_the_autouse_guard_fires_when_a_test_swaps_the_history_across_its_own_call_report():
    """A passing test that left `status=None` behind would be written to test_runs.json as a false `error`."""
    from tests.conftest import _guard_pytest_plugin_state

    guard = _guard_pytest_plugin_state.__wrapped__
    with swapped_test_runs({"a::t": {"duration": 0.0, "status": None}}):
        stranded = guard(_request("a::t"))
        next(stranded)
        with pytest.raises(AssertionError, match="call report"):
            next(stranded)

    with swapped_test_runs({"a::t": {"duration": 0.0, "status": "pass"}}):
        recorded = guard(_request("a::t"))
        next(recorded)
        with pytest.raises(StopIteration):
            next(recorded)


def test_a_test_swapping_the_history_with_the_helper_keeps_its_own_call_report_in_the_real_store(tmp_path):
    """Replay pytest's phases for a test that swaps the history: only the helper leaves a `pass` row (not `error`)."""
    def written_status(test_body, root):
        with swapped_test_runs():  # stands in for the real store of the session being recorded
            pytest_plugin.pytest_runtest_logreport(_report("t.py::a", "setup", "passed"))
            fixture_teardown = test_body()
            pytest_plugin.pytest_runtest_logreport(_report("t.py::a", "call", "passed"))
            fixture_teardown()
            pytest_plugin.pytest_runtest_logreport(_report("t.py::a", "teardown", "passed"))
            pytest_plugin.pytest_sessionfinish(SimpleNamespace(config=SimpleNamespace(rootdir=str(root))), 0)
        return json.loads((root / ".via" / "test_runs.json").read_text())["t.py::a"]["status"]

    def helper_body():
        with swapped_test_runs():  # body-scoped: already restored when the call report is logged
            pass
        return lambda: None

    def monkeypatch_body():
        real = pytest_plugin._TEST_RUNS
        pytest_plugin._TEST_RUNS = {}  # monkeypatch.setattr undoes this only in fixture teardown, after the call report
        def undo():
            pytest_plugin._TEST_RUNS = real
        return undo

    (tmp_path / "helper").mkdir()
    (tmp_path / "naive").mkdir()
    assert written_status(helper_body, tmp_path / "helper") == "pass"
    assert written_status(monkeypatch_body, tmp_path / "naive") == "error"
