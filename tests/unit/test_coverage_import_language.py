"""Coverage ownership, legacy schema upgrades and collector isolation."""

import json
import sqlite3
from contextlib import closing

import pytest

from via.commands import coverage as cov
from via.commands.coverage_unified import build_unified_quality_data
from via.commands.test_languages import JavaScriptAdapter
from via.db.schema import (
    CREATE_METADATA_TABLE,
    CREATE_REFERENCES_TABLE,
    CREATE_SCHEMA_MIGRATIONS_TABLE,
)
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


def test_delete_test_symbols_only_touches_that_languages_test_symbols(store):
    _test_symbol(store, "py1", "python")
    _test_symbol(store, "js1", "javascript")
    store.insert_symbol(symbol_name="f", symbol_type='function', file_path='a.py',
                        line_number=1, qualified_name="a.f", language="javascript")
    store.delete_test_symbols("javascript")
    names = {r[0] for r in store.conn.execute("SELECT symbol_name FROM symbols")}
    assert names == {"py1", "f"}
    assert store.count_test_symbols("python") == 1
    assert store.count_test_symbols("javascript") == 0


@pytest.mark.parametrize("bad", [None, ""])
def test_delete_and_count_reject_missing_language(store, bad):
    with pytest.raises(ValueError):
        store.delete_test_symbols(bad)
    with pytest.raises(ValueError):
        store.count_test_symbols(bad)


def _make_v8_db(path):
    store = DatabaseStore(str(path), str(path.parent))
    store.connect()
    store.initialize_schema()
    c = store.conn
    c.execute("DROP INDEX IF EXISTS idx_test_runs_language")
    c.execute("ALTER TABLE test_runs RENAME TO tr_new")
    c.execute("""CREATE TABLE test_runs (test_id TEXT PRIMARY KEY, status TEXT NOT NULL,
                 duration_seconds REAL NOT NULL, last_run_at TEXT NOT NULL)""")
    c.execute("DROP TABLE tr_new")
    c.execute("INSERT INTO test_runs VALUES ('tests/t.py::x', 'pass', 0.2, 't')")
    c.execute("INSERT INTO symbols (symbol_name, symbol_type, file_path, line_number, qualified_name)"
              " VALUES ('tests/t.py::x', 'test', '<test>', 0, 'tests/t.py::x')")
    c.execute("DELETE FROM schema_migrations WHERE version = 9")
    c.execute("UPDATE metadata SET value = '8' WHERE key = 'schema_version'")
    c.commit()
    store.close()


def test_v8_database_upgrades_and_is_idempotent(tmp_path):
    db = tmp_path / "index.db"
    _make_v8_db(db)
    raw = sqlite3.connect(db)
    assert "language" not in _cols(raw, "test_runs")
    raw.close()

    for _ in range(2):  # second pass proves idempotence
        with DatabaseStore(str(db), str(tmp_path)) as s:
            s.initialize_schema()
            assert s.get_metadata("schema_version") == "14"
            assert "language" in _cols(s.conn, "test_runs")
            assert s.conn.execute("SELECT language FROM test_runs").fetchone()[0] == "python"
            assert s.count_test_symbols("python") == 1  # legacy NULL-language test symbol adopted
            idx = {r[1] for r in s.conn.execute("PRAGMA index_list(test_runs)")}
            assert "idx_test_runs_language" in idx
            assert s.conn.execute(
                "SELECT COUNT(*) FROM schema_migrations WHERE version = 9").fetchone()[0] == 1


def test_fresh_schema_has_runner_columns_and_indexes(store):
    for table, index in (("test_runs", "idx_test_runs_runner"), ("symbols", "idx_symbols_test_runner")):
        assert "runner" in _cols(store.conn, table)
        assert index in {row[1] for row in store.conn.execute(f"PRAGMA index_list({table})")}


def _make_v9_db(path):
    with closing(sqlite3.connect(path)) as db:
        for ddl in (CREATE_METADATA_TABLE, CREATE_SCHEMA_MIGRATIONS_TABLE, CREATE_REFERENCES_TABLE):
            db.execute(ddl)
        db.executescript("""
            CREATE TABLE test_runs (
                test_id TEXT PRIMARY KEY, status TEXT NOT NULL, duration_seconds REAL NOT NULL,
                last_run_at TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'python'
            );
            CREATE TABLE symbols (
                id INTEGER PRIMARY KEY AUTOINCREMENT, symbol_name TEXT NOT NULL,
                symbol_type TEXT NOT NULL, file_path TEXT NOT NULL, line_number INTEGER NOT NULL,
                line_end INTEGER, byte_offset INTEGER, byte_length INTEGER,
                qualified_name TEXT NOT NULL, parent_name TEXT, mtime REAL, language TEXT,
                symbol_subtype TEXT
            );
            CREATE INDEX idx_test_runs_language ON test_runs(language);
            INSERT INTO metadata VALUES ('schema_version', '9');
            INSERT INTO schema_migrations VALUES (9, 0, 'pre-runner schema');
            INSERT INTO test_runs VALUES
                ('py', 'pass', 0.1, 't', 'python'),
                ('js', 'fail', 0.2, 't', 'javascript'),
                ('ts', 'skip', 0.3, 't', 'typescript');
            INSERT INTO symbols
                (id, symbol_name, symbol_type, file_path, line_number, qualified_name, language)
                VALUES (10, 'src', 'function', 'src.js', 1, 'src', 'javascript'),
                       (21, 'py', 'test', '<test>', 0, 'py', 'python'),
                       (22, 'js', 'test', '<test>', 0, 'js', 'javascript'),
                       (23, 'ts', 'test', '<test>', 0, 'ts', 'typescript'),
                       (24, 'legacy', 'test', '<test>', 0, 'legacy', NULL);
            INSERT INTO symbol_references VALUES (33, 10, 22, 'covered-by', 2);
        """)


def test_v9_migration_preserves_run_and_symbol_identity_and_edges(tmp_path):
    path = tmp_path / "index.db"
    _make_v9_db(path)
    with DatabaseStore(str(path), str(tmp_path)) as store:
        assert "runner" not in _cols(store.conn, "test_runs")
        assert "runner" not in _cols(store.conn, "symbols")
        store.initialize_schema()
        assert store.upsert_test_run("pw", "pass", 0.4, "t", language="javascript", runner="playwright")
        pw_symbol = _test_symbol(store, "pw", "javascript", "playwright")
        store.initialize_schema()

        assert store.get_metadata("schema_version") == "14"
        assert {tuple(row) for row in store.conn.execute(
            "SELECT test_id, status, duration_seconds, last_run_at, language, runner FROM test_runs"
        )} == {
            ("py", "pass", 0.1, "t", "python", "pytest"),
            ("js", "fail", 0.2, "t", "javascript", "vitest"),
            ("ts", "skip", 0.3, "t", "typescript", "vitest"),
            ("pw", "pass", 0.4, "t", "javascript", "playwright"),
        }
        assert {tuple(row) for row in store.conn.execute(
            "SELECT id, symbol_name, runner FROM symbols"
        )} == {(10, "src", None), (21, "py", "pytest"), (22, "js", "vitest"),
               (23, "ts", "vitest"), (24, "legacy", "pytest"), (pw_symbol, "pw", "playwright")}
        assert tuple(store.conn.execute("SELECT * FROM symbol_references").fetchone()) == (
            33, 10, 22, "covered-by", 2,
        )
        assert store.conn.execute(
            "SELECT COUNT(*) FROM schema_migrations WHERE version = 10"
        ).fetchone()[0] == 1
        assert store.count_test_symbols(runner="vitest") == 2
        assert store.count_test_runs(runner="vitest") == 2
        assert store.count_test_runs("javascript") == 2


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

def _run_import(tmp_path, monkeypatch, tests, language, capsys):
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
    rc = cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage"), language=language)
    return rc, capsys.readouterr().out


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".via").mkdir()
    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
    return tmp_path


def test_python_import_does_not_delete_js_rows_and_vice_versa(project, monkeypatch, capsys):
    db = str(project / ".via" / "index.db")
    with DatabaseStore(db, str(project)) as s:
        _test_symbol(s, "js/a.test.js::t", "javascript")
        s.upsert_test_run("js/a.test.js::t", "pass", 0.1, "t", language="javascript")
    _run_import(project, monkeypatch, ["tests/t.py::a"], "python", capsys)
    with DatabaseStore(db, str(project)) as s:
        assert s.count_test_symbols("javascript") == 1
        assert s.count_test_symbols("python") == 1
        assert s.conn.execute("SELECT COUNT(*) FROM test_runs WHERE language='javascript'").fetchone()[0] == 1
    _run_import(project, monkeypatch, ["js/b.test.js::u"], "javascript", capsys)
    with DatabaseStore(db, str(project)) as s:
        names = {r[0] for r in s.conn.execute("SELECT symbol_name FROM symbols WHERE symbol_type='test'")}
        assert names == {"tests/t.py::a", "js/b.test.js::u"}


def test_js_shrink_warning_names_language_literally(project, monkeypatch, capsys):
    db = str(project / ".via" / "index.db")
    with DatabaseStore(db, str(project)) as s:
        for i in range(100):
            _test_symbol(s, f"js/{i}.test.js::t", "javascript")
    _, out = _run_import(project, monkeypatch, [f"js/n{i}.test.js::t" for i in range(12)], "javascript", capsys)
    assert "JavaScript: this import covers 12 tests, 100 were previously tracked" in out


def test_python_shrink_warning_text_unchanged_and_ignores_js_count(project, monkeypatch, capsys):
    db = str(project / ".via" / "index.db")
    with DatabaseStore(db, str(project)) as s:
        for i in range(10):
            _test_symbol(s, f"t.py::{i}", "python")
        for i in range(500):
            _test_symbol(s, f"j{i}", "javascript")
    _, out = _run_import(project, monkeypatch, ["t.py::a"], "python", capsys)
    assert "Warning: this import covers 1 tests, but 10 were previously tracked" in out
    _, out = _run_import(project, monkeypatch, [f"t.py::{i}" for i in range(10)], "python", capsys)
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
    assert cov.import_js_contexts(str(project), explicit_roots=["src"]) == 0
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
        assert JavaScriptAdapter().overlap_sets(store) == {fresh_id: {source}}
        assert [row["test_id"] for row in get_test_efficiency(store, "javascript")] == [fresh_id]
        payload = build_unified_quality_data(store, None, update_history=False)
        assert [row["test_id"] for row in payload["tests"]] == [fresh_id]
        row = payload["tests"][0]
        assert (row["status"], row["cov"], row["uniq"], row["peer"]) == ("pass", 1, 1, None)
        assert payload["languages"][0]["tests"] == payload["kpis"]["total_tests"] == 1
        assert payload["symbols"] == [["src/subject.js:subject", "function", [0], "javascript"]]

    # A worker record cannot take over the other collector's ID even when it covers real source.
    write_capture(browser_id)
    assert cov.import_js_contexts(str(project), explicit_roots=["src"]) != 0
    with DatabaseStore(db, str(project)) as store:
        assert store.get_test_run(fresh_id)["status"] == "pass"
        assert store.get_test_covered_symbol_ids("javascript") == {browser_id: {source}, fresh_id: {source}}
