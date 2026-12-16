"""Task 1.3 / ADR-29-5: per-language stale-data clearing and schema v9."""

import sqlite3

import pytest

from via.commands import coverage as cov
from via.db.schema import CREATE_TEST_RUNS_TABLE, SCHEMA_VERSION
from via.db.store import DatabaseStore


@pytest.fixture
def store(tmp_path):
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
        yield s


def _test_symbol(store, name, language):
    return store.insert_symbol(
        symbol_name=name, symbol_type='test', file_path='<test>', line_number=0,
        qualified_name=name, language=language,
    )


def _cols(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def test_schema_version_is_9():
    assert SCHEMA_VERSION == 9


def test_upsert_defaults_to_python_and_stores_language(store):
    store.upsert_test_run("a", "pass", 0.1, "t")
    store.upsert_test_run("b", "pass", 0.1, "t", language="javascript")
    langs = dict(store.conn.execute("SELECT test_id, language FROM test_runs"))
    assert langs == {"a": "python", "b": "javascript"}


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


def test_v8_database_upgrades_to_v9_and_is_idempotent(tmp_path):
    db = tmp_path / "index.db"
    _make_v8_db(db)
    raw = sqlite3.connect(db)
    assert "language" not in _cols(raw, "test_runs")
    raw.close()

    for _ in range(2):  # second pass proves idempotence
        with DatabaseStore(str(db), str(tmp_path)) as s:
            s.initialize_schema()
            assert s.get_metadata("schema_version") == "9"
            assert "language" in _cols(s.conn, "test_runs")
            assert s.conn.execute("SELECT language FROM test_runs").fetchone()[0] == "python"
            assert s.count_test_symbols("python") == 1  # legacy NULL-language test symbol adopted
            idx = {r[1] for r in s.conn.execute("PRAGMA index_list(test_runs)")}
            assert "idx_test_runs_language" in idx
            assert s.conn.execute(
                "SELECT COUNT(*) FROM schema_migrations WHERE version = 9").fetchone()[0] == 1


def test_fresh_schema_has_language_column():
    assert "language" in CREATE_TEST_RUNS_TABLE


# ---- import_contexts end to end (stubbing the coverage.py reader) ----

def _run_import(tmp_path, monkeypatch, tests, language, capsys):
    (tmp_path / ".coverage").write_text("x")
    monkeypatch.setattr(cov, "_covered_lines_by_test", lambda _p: {t: {} for t in tests})

    def fake_link(store, _registry, by_test, language="python"):
        for t in by_test:
            _test_symbol(store, t, language)
        return len(by_test)

    monkeypatch.setattr(cov, "_link_covered_symbols", fake_link)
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
