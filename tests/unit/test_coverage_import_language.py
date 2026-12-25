"""Coverage ownership and collector isolation."""

import json
import sqlite3

import pytest

from via.commands import coverage as cov
from via.commands.coverage_js_import import import_js_contexts
from via.commands.coverage_unified import build_unified_quality_data
from via.db.store import DatabaseStore
from via.web.api.coverage import get_test_efficiency


@pytest.fixture
def store(tmp_path):
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
        yield s


def _test_symbol(store, name, language, runner=None):
    return store.insert_symbol(
        symbol_name=name, symbol_type='test', file_path='<test>', line_number=0,
        qualified_name=name, language=language, runner=runner,
    )


def _cols(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def test_upsert_defaults_to_python_and_stores_language(store):
    store.upsert_test_run("a", "pass", 0.1, "t")
    store.upsert_test_run("b", "pass", 0.1, "t", language="javascript")
    rows = {tuple(row) for row in store.conn.execute("SELECT test_id, language, runner FROM test_runs")}
    assert rows == {("a", "python", "pytest"), ("b", "javascript", "vitest")}


def test_clear_test_runs_is_per_language(store):
    store.upsert_test_run("a", "pass", 0.1, "t")
    store.upsert_test_run("b", "pass", 0.1, "t", language="javascript")
    store.clear_test_runs("javascript")
    assert [r[0] for r in store.conn.execute("SELECT test_id FROM test_runs")] == ["a"]
    store.clear_test_runs()
    assert store.conn.execute("SELECT COUNT(*) FROM test_runs").fetchone()[0] == 0


def test_count_test_symbols_counts_only_that_languages_test_symbols(store):
    _test_symbol(store, "py1", "python")
    _test_symbol(store, "js1", "javascript")
    store.insert_symbol(symbol_name="f", symbol_type='function', file_path='a.py',
                        line_number=1, qualified_name="a.f", language="javascript")
    assert store.count_test_symbols("python") == 1
    assert store.count_test_symbols("javascript") == 1


@pytest.mark.parametrize("bad", [None, ""])
def test_count_rejects_missing_language(store, bad):
    with pytest.raises(ValueError):
        store.count_test_symbols(bad)


def test_fresh_schema_has_runner_columns_and_indexes(store):
    for table, index in (("test_runs", "idx_test_runs_runner"), ("symbols", "idx_symbols_test_runner")):
        assert "runner" in _cols(store.conn, table)
        assert index in {row[1] for row in store.conn.execute(f"PRAGMA index_list({table})")}


def test_cross_runner_cannot_claim_an_existing_test_id(store):
    assert store.upsert_test_run("run-only", "pass", 0.1, "first", language="javascript", runner="playwright")
    old_symbol = _test_symbol(store, "symbol-only", "javascript", "playwright")
    for test_id in ("run-only", "symbol-only"):
        assert not store.upsert_test_run(test_id, "fail", 0.2, "second", language="javascript", runner="vitest")
        with pytest.raises(sqlite3.IntegrityError, match="another runner"):
            _test_symbol(store, test_id, "javascript", "vitest")
    assert store.get_test_run("run-only")["status"] == "pass"
    assert store.get_test_run("symbol-only") is None
    assert tuple(store.conn.execute("SELECT id, runner FROM symbols").fetchone()) == (old_symbol, "playwright")


# ---- import_contexts end to end (stubbing the coverage.py reader) ----

def _run_import(tmp_path, monkeypatch, tests, capsys):
    (tmp_path / ".coverage").write_text("x")
    monkeypatch.setattr(cov, "_covered_lines_by_test", lambda _p, _g: {t: {} for t in tests})

    def fake_link(store, _registry, by_test, language="python", *, runner=None):
        source = store.get_symbol_id("fixture", "function", "<fixture>", None)
        if source is None:
            source = store.insert_symbol("fixture", "function", "<fixture>", 1, "fixture")
        for t in by_test:
            test = _test_symbol(store, t, language, runner)
            store.insert_relationship(source, test, "covered-by")
        return len(by_test)

    monkeypatch.setattr(cov, "link_covered_symbols", fake_link)
    rc = cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage"))
    return rc, capsys.readouterr().out


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".via").mkdir()
    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
    return tmp_path


def test_python_import_does_not_delete_js_rows(project, monkeypatch, capsys):
    db = str(project / ".via" / "index.db")
    with DatabaseStore(db, str(project)) as s:
        _test_symbol(s, "js/a.test.js::t", "javascript")
        s.upsert_test_run("js/a.test.js::t", "pass", 0.1, "t", language="javascript")
    _run_import(project, monkeypatch, ["tests/t.py::a"], capsys)
    with DatabaseStore(db, str(project)) as s:
        assert s.count_test_symbols("javascript") == 1
        assert s.count_test_symbols("python") == 1
        assert s.conn.execute("SELECT COUNT(*) FROM test_runs WHERE language='javascript'").fetchone()[0] == 1


def test_js_shrink_warning_names_language_literally(store, capsys):
    for i in range(100):
        _test_symbol(store, f"js/{i}.test.js::t", "javascript")

    cov.warn_if_shrunk(store, "javascript", 12, runner="vitest")

    assert "JavaScript: this import covers 12 tests, 100 were previously tracked" in capsys.readouterr().out


def test_python_shrink_warning_text_unchanged_and_ignores_js_count(project, monkeypatch, capsys):
    db = str(project / ".via" / "index.db")
    with DatabaseStore(db, str(project)) as s:
        for i in range(10):
            _test_symbol(s, f"t.py::{i}", "python")
        for i in range(500):
            _test_symbol(s, f"j{i}", "javascript")
    _, out = _run_import(project, monkeypatch, ["t.py::a"], capsys)
    assert "Warning: this import covers 1 tests, but 10 were previously tracked" in out
    _, out = _run_import(project, monkeypatch, [f"t.py::{i}" for i in range(10)], capsys)
    assert "previously tracked" not in out


def test_vitest_refresh_preserves_same_language_runner_and_excludes_it_from_metrics(project, capsys):
    src = project / "src" / "subject.js"
    src.parent.mkdir()
    src.write_text("export function subject() {\n  return 1;\n}\n")
    worker = project / ".via" / "js" / "cov" / "123-aa.json"
    worker.parent.mkdir(parents=True)
    db = str(project / ".via" / "index.db")
    browser_id = "tests/browser.spec.js::asserts the browser outcome"
    stale_id = "tests/subject.test.js::old Vitest result"
    fresh_id = "tests/subject.test.js::new Vitest result"
    with DatabaseStore(db, str(project)) as store:
        source = store.insert_symbol(
            "subject", "function", str(src), 1, "subject", language="javascript", line_end=3,
        )
        browser = _test_symbol(store, browser_id, "javascript", "playwright")
        browser_edge = store.insert_relationship(source, browser, "covered-by")
        store.upsert_test_run(browser_id, "pass", 0.2, "t", language="javascript", runner="playwright")
        for i in range(7):
            _test_symbol(store, f"other-browser-test-{i}", "javascript", "playwright")
        stale = _test_symbol(store, stale_id, "javascript")
        store.insert_relationship(source, stale, "covered-by")
        store.upsert_test_run(stale_id, "fail", 0.8, "t", language="javascript")

    def write_capture(test_id):
        worker.write_text(json.dumps({
            "version": 1, "unmapped_files": 0,
            "tests": [{
                "test_id": test_id, "status": "pass", "duration": 1.5, "lines": {"src/subject.js": [2]},
            }],
        }))

    write_capture(fresh_id)
    assert import_js_contexts(str(project)) == 0
    assert "were previously tracked" not in capsys.readouterr().out
    with DatabaseStore(db, str(project)) as store:
        assert store.get_test_run(stale_id) is None
        assert store.get_test_run(browser_id)["duration_seconds"] == 0.2
        assert tuple(store.conn.execute(
            "SELECT id, from_symbol_id, to_symbol_id FROM symbol_references WHERE id = ?", (browser_edge,),
        ).fetchone()) == (browser_edge, source, browser)
        assert store.count_test_symbols(runner="playwright") == 8
        assert store.count_test_symbols(runner="vitest") == 1
        assert store.count_test_runs("javascript") == 2
        assert store.count_test_runs(runner="vitest") == 1
        assert store.get_test_covered_symbol_ids("javascript") == {browser_id: {source}, fresh_id: {source}}
        assert store.get_test_covered_file_counts("javascript", runner="vitest") == {fresh_id: {"src/subject.js": 1}}
        assert [row["test_id"] for row in get_test_efficiency(store, "javascript")] == [fresh_id]
        payload = build_unified_quality_data(store, None)
        assert [row["test_id"] for row in payload["tests"]] == [fresh_id]
        row = payload["tests"][0]
        assert (row["status"], row["cov"]) == ("pass", 1)
        assert payload["languages"][0]["tests"] == payload["kpis"]["total_tests"] == 1

    # A worker record cannot take over the other collector's ID even when it covers real source.
    write_capture(browser_id)
    assert import_js_contexts(str(project)) != 0
    with DatabaseStore(db, str(project)) as store:
        assert store.get_test_run(fresh_id)["status"] == "pass"
        assert store.get_test_covered_symbol_ids("javascript") == {browser_id: {source}, fresh_id: {source}}
