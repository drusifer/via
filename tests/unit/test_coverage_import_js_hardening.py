"""Phase 3 review fixes: Switch S-I/S-J/S-K/S-L, Morpheus 1-2 and nits, Trin D1-D4."""

import builtins
import json
import os
import sqlite3
import tracemalloc

import coverage
import pytest

import via.db.store as store_module
from tests.coverage_projects import NODE_AVAILABLE, link_vitest_modules
from tests.plugin_state import swapped_test_runs
from tests.unit.test_coverage_import_js import (
    SRC,
    _python_import,
    db,
    edges,
    put,
    project,  # noqa: F401  (fixture)
    rec,
    runs,
    snapshot,
    worker,
)
from tests.via_runner import run_via
from via import pytest_plugin
from via.commands import coverage as cov
from via.commands import coverage_js_import as jsimp
from via.commands.coverage_js_import import import_js_contexts
from via.commands.coverage_run import run_pipeline
from via.commands.js_body_ranges import SAFETY_NET_NOTE, js_body_ranges
from via.commands.test_languages import JavaScriptAdapter, PythonAdapter
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.untrusted_json import UntrustedJsonError
from via.parsers.javascript_parser import JavaScriptParser

needs_node = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")


def _raise_unicode(*args, **kwargs):
    raise UnicodeEncodeError("utf-8", "x", 0, 1, "surrogates not allowed")


def _seed(project):
    put(project, [rec("t.test.js::seed", {"src/math.js": [2]})], name="1-aa.json")
    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    _python_import(project)
    return snapshot(project)


# --- S-I: surrogates, locked and read-only databases ---------------------------------------------

def test_a_lone_surrogate_in_a_test_id_ignores_the_file(project, capsys):
    put(project, [rec("t.test.js::good", {"src/math.js": [2]})], name="1-aa.json")
    put(project, [rec("t.test.js::bad\ud800", {"src/math.js": [2]})], name="2-bb.json")

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert "1 worker files ignored: invalid test id" in capsys.readouterr().out
    assert set(runs(project)) == {"t.test.js::good"}


def test_a_lone_surrogate_in_a_coverage_path_is_ignored_and_counted(project, capsys):
    put(project, [rec("t.test.js::a", {"src/math.js": [2], "src/\udc80.js": [2]})])

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert "1 coverage path(s) ignored" in capsys.readouterr().out
    assert edges(project) == [("t.test.js::a", "add")]


def test_a_lone_surrogate_in_a_results_json_title_is_dropped(project):
    put(project, [rec("tests/a.test.js::seen", {"src/math.js": [2]})])
    results = {"testResults": [{"name": f"{project}/tests/a.test.js", "assertionResults": [
        {"ancestorTitles": [], "title": "bad\ud800", "status": "passed", "duration": 1}]}]}
    (project / ".via" / "js" / "results.json").write_text(json.dumps(results))

    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    assert set(runs(project)) == {"tests/a.test.js::seen"}


def test_a_lone_surrogate_key_in_python_test_runs_is_skipped_not_fatal(tmp_path, capsys):
    src = tmp_path / "app.py"
    src.write_text("def f():\n    return 1\n")
    data = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    data.set_context("tests/test_app.py::test_f")
    data.add_lines({str(src): {2}})
    data.write()
    run_via(tmp_path, "index", ".")
    good = {"status": "pass", "duration_seconds": 1, "last_run_at": "2026-01-01T00:00:00"}
    (tmp_path / ".via" / "test_runs.json").write_text(json.dumps({"tests/test_app.py::test_f": good, "bad\ud800": good}))

    assert cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage")) == EXIT_SUCCESS

    assert "1 test_runs.json entries ignored" in capsys.readouterr().out
    assert set(runs(tmp_path, "python")) == {"tests/test_app.py::test_f"}


def _locked(monkeypatch, project):
    real = sqlite3.connect
    monkeypatch.setattr(store_module.sqlite3, "connect", lambda path, **kw: real(path, **{**kw, "timeout": 0.05}))
    blocker = real(str(project / ".via" / "index.db"), isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    return blocker


def test_a_locked_database_gives_a_clean_javascript_error_and_no_change(project, monkeypatch, capsys):
    before = _seed(project)
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")
    blocker = _locked(monkeypatch, project)
    try:
        rc = import_js_contexts(str(project))
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()

    out = capsys.readouterr().out
    assert rc == EXIT_ERROR
    assert "Error: JavaScript import failed, the index is unchanged: database is locked" in out
    assert "Fix: database is locked: stop `via mcp`/`via serve` and retry" in out
    assert snapshot(project) == before


def test_a_locked_database_gives_a_clean_python_error_and_no_change(project, monkeypatch, capsys):
    before = _seed(project)
    blocker = _locked(monkeypatch, project)
    try:
        rc = cov.import_contexts(str(project), str(project / ".coverage"))
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()

    out = capsys.readouterr().out
    assert rc == EXIT_ERROR
    assert "Error: import failed, the index is unchanged: database is locked" in out
    assert "Fix: database is locked: stop `via mcp`/`via serve` and retry" in out
    assert snapshot(project) == before


def test_a_read_only_database_gives_a_clean_error(project, capsys):
    before = _seed(project)
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")
    db_file = project / ".via" / "index.db"
    for suffix in ("", "-wal", "-shm"):
        path = project / ".via" / f"index.db{suffix}"
        if path.exists():
            path.chmod(0o444)
    (project / ".via").chmod(0o555)
    try:
        rc = import_js_contexts(str(project))
    finally:
        (project / ".via").chmod(0o755)
        db_file.chmod(0o644)
    out = capsys.readouterr().out

    assert rc == EXIT_ERROR
    assert "Error: JavaScript import failed, the index is unchanged:" in out
    assert "Fix:" in out
    assert snapshot(project) == before


def test_a_write_failure_with_a_unicode_error_is_reported_cleanly(project, monkeypatch, capsys):
    before = _seed(project)
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")
    monkeypatch.setattr(cov, "link_covered_symbols", _raise_unicode)

    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert "Error: JavaScript import failed, the index is unchanged:" in capsys.readouterr().out
    assert snapshot(project) == before


# --- S-J: read the checked file, not the path again ---------------------------------------------

def test_a_file_swapped_for_a_symlink_after_validation_is_not_read(project, tmp_path_factory, monkeypatch):
    outside = tmp_path_factory.mktemp("swap_outside")
    secret = outside / "secret.js"
    secret.write_text(SRC)
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    real_build = cov.build_registry
    opened = []
    real_os_open, real_open = os.open, builtins.open

    def swap_then_build():
        target = project / "src" / "math.js"
        target.unlink()
        target.symlink_to(secret)
        return real_build()

    monkeypatch.setattr(cov, "build_registry", swap_then_build)
    monkeypatch.setattr(os, "open", lambda p, *a, **k: (opened.append(str(p)), real_os_open(p, *a, **k))[1])
    monkeypatch.setattr(builtins, "open", lambda p, *a, **k: (opened.append(str(p)), real_open(p, *a, **k))[1])

    import_js_contexts(str(project))

    assert edges(project) == []
    assert not [p for p in opened if p == str(secret)]


def test_a_swap_to_a_fifo_or_oversized_file_does_not_hang_or_read(project, monkeypatch):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    real_build = cov.build_registry

    def swap_then_build():
        target = project / "src" / "math.js"
        target.unlink()
        os.mkfifo(target)
        return real_build()

    monkeypatch.setattr(cov, "build_registry", swap_then_build)

    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    assert edges(project) == []


def test_the_linker_refuses_a_source_over_the_size_cap(project, monkeypatch, capsys):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    monkeypatch.setattr(cov, "MAX_LINK_SOURCE_BYTES", 10)
    monkeypatch.setattr(jsimp, "MAX_SOURCE_BYTES", 10 * 1024 * 1024)

    import_js_contexts(str(project))

    assert edges(project) == []
    assert "not readable" in capsys.readouterr().out


def test_a_parent_directory_swapped_for_a_symlink_is_not_followed(project, tmp_path_factory, monkeypatch):
    outside = tmp_path_factory.mktemp("swap_dir_outside")
    (outside / "math.js").write_text(SRC)
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    real_build = cov.build_registry

    def swap_then_build():
        (project / "src").rename(project / "src_real")
        (project / "src").symlink_to(outside, target_is_directory=True)
        return real_build()

    monkeypatch.setattr(cov, "build_registry", swap_then_build)

    import_js_contexts(str(project))

    assert edges(project) == []


def test_read_under_root_refuses_symlinked_components(tmp_path):
    from via.core.untrusted_json import read_file_under

    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "a.js").write_text("x")
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    (tmp_path / "real" / "b.js").symlink_to(tmp_path / "real" / "a.js")

    assert read_file_under(str(tmp_path), "real/a.js", 10) == b"x"
    for rel in ("link/a.js", "real/b.js", "real/missing.js", "../x.js", "real"):
        with pytest.raises(UntrustedJsonError):
            read_file_under(str(tmp_path), rel, 10)
    with pytest.raises(UntrustedJsonError, match="larger"):
        read_file_under(str(tmp_path), "real/a.js", 0)


# --- S-K: ids never cross languages ----------------------------------------------------------------

def test_a_javascript_id_equal_to_a_python_id_cannot_flip_the_python_row(project, capsys):
    _python_import(project)
    before = runs(project, "python")
    put(project, [rec("tests/test_p.py::test_a", {"src/math.js": [2]})])

    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert runs(project, "python") == before
    assert runs(project, "javascript") == {}
    assert "invalid test id" in capsys.readouterr().out


def test_upsert_never_changes_the_language_of_an_existing_row(project):
    _python_import(project)
    with db(project) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
    from via.db.store import DatabaseStore

    with DatabaseStore(str(project / ".via" / "index.db"), str(project)) as store:
        assert store.upsert_test_run("tests/test_p.py::test_a", "fail", 9.0, "t", language="javascript") is False
        assert store.upsert_test_run("tests/test_p.py::test_a", "fail", 9.0, "t", language="python") is True
        assert store.upsert_test_run("new.test.js::x", "pass", 1.0, "t", language="javascript") is True

    assert runs(project, "python")["tests/test_p.py::test_a"] == ("fail", "python")


def test_results_json_ids_without_a_javascript_path_are_dropped(project):
    put(project, [rec("tests/a.test.js::seen", {"src/math.js": [2]})])
    results = {"testResults": [{"name": f"{project}/tests/test_p.py", "assertionResults": [
        {"ancestorTitles": [], "title": "x", "status": "passed", "duration": 1}]}]}
    (project / ".via" / "js" / "results.json").write_text(json.dumps(results))

    import_js_contexts(str(project))

    assert set(runs(project)) == {"tests/a.test.js::seen"}


# --- S-L: aggregate caps and compact line sets --------------------------------------------------------

def test_total_test_cap_rejects_the_bundle(project, monkeypatch, capsys):
    before = _seed(project)
    monkeypatch.setattr(jsimp, "MAX_TOTAL_TESTS", 5)
    put(project, [rec(f"t.test.js::a{i}") for i in range(3)], name="1-aa.json")
    put(project, [rec(f"t.test.js::b{i}") for i in range(3)], name="2-bb.json")

    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert "more than 5 tests" in capsys.readouterr().out
    assert snapshot(project) == before


def test_total_line_cap_rejects_the_bundle(project, monkeypatch, capsys):
    before = _seed(project)
    monkeypatch.setattr(jsimp, "MAX_TOTAL_LINES", 10)
    put(project, [rec("t.test.js::a", {"src/math.js": list(range(1, 8))})], name="1-aa.json")
    put(project, [rec("t.test.js::b", {"src/math.js": list(range(1, 8))})], name="2-bb.json")

    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert "more than 10 line numbers" in capsys.readouterr().out
    assert snapshot(project) == before


def test_documented_caps_exist():
    assert jsimp.MAX_TOTAL_TESTS == 1_000_000
    assert jsimp.MAX_TOTAL_LINES == 20_000_000


def test_a_near_cap_bundle_keeps_line_data_compact(project, monkeypatch, tmp_path):
    cap = 300_000
    monkeypatch.setattr(jsimp, "MAX_TOTAL_LINES", cap)
    lines = list(range(1, 100_001))
    cov_dir = project / ".via" / "js" / "cov"
    for n in range(3):
        (cov_dir / f"{n + 1}-aa.json").write_text(worker([rec(f"t.test.js::t{n}", {"src/math.js": lines})]))
    tracemalloc.start()
    try:
        capture = jsimp.load_worker_files(cov_dir)
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert sum(len(r.lines["src/math.js"]) for r in capture.records.values()) == cap
    assert retained < cap * 6  # 4 bytes per line (compact array), not ~60 bytes per Python int in a set
    assert peak < 60 * 1024 * 1024


# --- Morpheus 1: plugin statuses and per-entry skipping ---------------------------------------------

@pytest.mark.parametrize("outcome", ["rerun", "xfailed", "weird", ""])
def test_plugin_writes_only_known_statuses(outcome):
    report = type("R", (), {"nodeid": "a.py::t", "duration": 0.1, "when": "call", "outcome": outcome})()

    with swapped_test_runs() as runs_state:
        pytest_plugin.pytest_runtest_logreport(report)

    assert runs_state["a.py::t"]["status"] == "error"


def test_the_real_plugin_state_is_untouched_by_that_test():
    assert "a.py::t" not in pytest_plugin._TEST_RUNS


def test_bad_python_run_entries_are_skipped_and_counted_not_the_whole_file(tmp_path, capsys):
    src = tmp_path / "app.py"
    src.write_text("def f():\n    return 1\n")
    data = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    data.set_context("tests/test_app.py::test_f")
    data.add_lines({str(src): {2}})
    data.write()
    run_via(tmp_path, "index", ".")
    good = {"status": "pass", "duration_seconds": 1, "last_run_at": "2026-01-01T00:00:00"}
    (tmp_path / ".via" / "test_runs.json").write_text(json.dumps({
        "tests/test_app.py::test_f": good,
        "a.py::rerun": {**good, "status": "rerun"},
        "a.py::neg": {**good, "duration_seconds": -1},
        "a.py::notobj": 5,
    }))

    assert cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage")) == EXIT_SUCCESS

    out = capsys.readouterr().out
    assert "3 test_runs.json entries ignored" in out
    assert "Imported test run metadata: 1 tests" in out


# --- Morpheus 2: the safety-net understatement is data ------------------------------------------------

def test_the_javascript_adapter_exposes_the_safety_net_note_as_data():
    note = JavaScriptAdapter.safety_net_note

    assert note is SAFETY_NET_NOTE
    assert note["understated"] is True
    assert "callbacks" in note["not_symbols"]
    assert "class-field arrows" in note["not_symbols"]
    assert "arrow function assigned at module level" in note["symbols"]


def test_the_python_adapter_has_no_safety_net_note():
    assert PythonAdapter.safety_net_note is None


# --- D2: what is and is not a symbol, table-driven against the parser ------------------------------------

# (source, symbols with a body range, True when the parser indexes every one of them; False = range unused)
SYMBOL_TABLE = [
    ("export function a() { return 1; }", {("a", "function", None)}, True),
    ("function a() { return 1; }", {("a", "function", None)}, True),
    ("export default function named() { return 1; }", {("named", "function", None)}, True),
    ("export default function () { return 1; }", set(), True),
    ("const a = (x) => { return x; };", {("a", "function", None)}, True),
    ("const a = x => x + 1;", {("a", "function", None)}, True),
    ("let a = async () => 1, b = 2;", {("a", "function", None)}, True),
    ("var a = (x) =>\n  x;", {("a", "function", None)}, True),
    ("const a = function () { return 1; };", {("a", "function", None)}, True),
    ("function* a() { yield 1; }", set(), True),
    ("const o = { m() { return 1; } };", {("m", "method", "o")}, True),
    ("const o = { m: function () { return 1; }, n: () => 2, p: 3 };", {("m", "method", "o"), ("n", "method", "o")}, True),
    ("module.exports = { m() { return 1; } };", {("m", "method", "module.exports")}, True),
    ("export default { m() { return 1; } };", {("m", "method", "default")}, True),
    ("exports.f = function () { return 1; };", {("f", "function", None)}, True),
    ("root.f = () => 1;", {("f", "function", None)}, True),
    ("module.exports = function named() { return 1; };", {("named", "function", None)}, True),
    ("(function () { function a() { return 1; } const b = function () { return 2; }; })();",
     {("a", "function", None), ("b", "function", None)}, True),
    ("(function (root, factory) { root.x = factory(); }(this, function () { function a() { return 1; } }));",
     {("a", "function", None)}, True),
    ("const M = (function () { function a() { return 1; } return { a: a }; })();", {("a", "function", None)}, True),
    ("(function () { function outer() { function inner() { return 1; } const arrow = () => 2; return inner; } })();",
     {("outer", "function", None), ("inner", "function", "outer"), ("arrow", "function", "outer")}, True),
    ("(function () { function outer() { function inner() { function deep() { return 1; } } } })();",
     {("outer", "function", None), ("inner", "function", "outer")}, True),
    ("function a() { return 1; }\nconst a = function () { return 2; };", {("a", "function", None)}, True),
    ("const a = 5;", set(), True),
    ("items.forEach((i) => { use(i); });", set(), True),
    ("function outer() { const inner = () => 1; return inner; }", {("outer", "function", None)}, True),
    ("class K { m() { return 1; } static s() { return 1; } get g() { return 1; } }",
     {("m", "method", "K"), ("s", "method", "K"), ("g", "method", "K")}, True),
    ("class K { f = () => 1; m() { return 1; } }", {("m", "method", "K")}, True),
    ("abstract class A { n() { return 1; } abstract m(): void; }", {("n", "method", "A")}, False),
    ("export abstract class A { n() { return 1; } }", {("n", "method", "A")}, False),
]


@pytest.mark.parametrize("source, expected, parser_indexes", SYMBOL_TABLE)
def test_what_is_a_symbol(tmp_path, source, expected, parser_indexes):
    path = tmp_path / "m.ts"
    path.write_text(source + "\n")
    ranges = js_body_ranges(path)
    parsed = JavaScriptParser().parse(str(path), path.read_bytes())
    indexed = {(f.name, "function", f.parent_name) for f in parsed.functions}
    indexed |= {(m.name, "method", c.name) for c in parsed.classes for m in c.methods}

    assert set(ranges) == expected
    assert (set(ranges) <= indexed) is parser_indexes


def test_every_documented_symbol_kind_is_listed_in_the_note():
    for kind in ("function", "class", "method"):
        assert any(kind in entry for entry in SAFETY_NET_NOTE["symbols"])


# --- D1 end to end: expression-bodied arrows get edges --------------------------------------------------

@needs_node
def test_real_run_links_expression_bodied_arrows(tmp_path):
    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "package.json").write_text(json.dumps({"type": "module", "devDependencies": {"vitest": "^5"}}))
    (root / "vitest.config.js").write_text("export default { test: { include: ['tests/**/*.test.js'] } };\n")
    (root / "src" / "lib.js").write_text(
        "export const $ = (id) => id + 1;\n"
        "export const multi = (n) =>\n"
        "  n * 2;\n"
        "export const never = (n) => n;\n"
    )
    (root / "src" / "lib2.ts").write_text(
        "export const multiExpr = (a: number) =>\n"
        "  a *\n"
        "  3;\n"
    )
    (root / "tests" / "lib.test.js").write_text(
        "import { it } from 'vitest';\nimport { $, multi } from '../src/lib.js';\nimport { multiExpr } from '../src/lib2.ts';\n"
        "it('a', () => { $(1); });\nit('b', () => { $(2); multi(1); });\nit('c', () => { $(3); });\nit('d', () => {});\nit('e', () => { multiExpr(2); });\n"
    )
    link_vitest_modules(root)

    assert run_pipeline(str(root), no_python=True, output_path=str(tmp_path / "r.html")) == EXIT_SUCCESS

    assert edges(root) == [
        ("tests/lib.test.js::a", "$"),
        ("tests/lib.test.js::b", "$"),
        ("tests/lib.test.js::b", "multi"),
        ("tests/lib.test.js::c", "$"),
        ("tests/lib.test.js::e", "multiExpr"),
    ]


# --- Sprint 30 slice 6: a module-pattern file gets covered symbols from a real run -----------------------

@needs_node
def test_real_run_links_an_iife_module_that_used_to_have_no_symbols(tmp_path):
    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "package.json").write_text(json.dumps({"type": "module", "devDependencies": {"vitest": "^5"}}))
    (root / "vitest.config.js").write_text("export default { test: { include: ['tests/**/*.test.js'] } };\n")
    (root / "src" / "mod.js").write_text(
        "(function (root) {\n"
        "  function used() {\n"
        "    return 1;\n"
        "  }\n"
        "  function unused() {\n"
        "    return 2;\n"
        "  }\n"
        "  const api = {\n"
        "    go() {\n"
        "      return used();\n"
        "    },\n"
        "  };\n"
        "  root.modApi = api;\n"
        "})(globalThis);\n"
    )
    (root / "tests" / "mod.test.js").write_text(
        "import { it } from 'vitest';\nimport '../src/mod.js';\n"
        "it('goes', () => { globalThis.modApi.go(); });\n"
    )
    link_vitest_modules(root)

    assert run_pipeline(str(root), no_python=True, output_path=str(tmp_path / "r.html")) == EXIT_SUCCESS

    covered = {symbol for _, symbol in edges(root)}
    assert {"go", "used", "api"} <= covered  # was empty: the whole file used to have no symbols
    assert "unused" not in covered


# --- D4 and roots fail closed -------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ['["../x"]', '["src/math.js"]', '["nope"]', '"src"', "not json", '[5]'])
def test_a_bad_via_js_roots_exits_nonzero_and_keeps_existing_edges(project, monkeypatch, capsys, value):
    before = _seed(project)
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")
    monkeypatch.setenv("VIA_JS_ROOTS", value)

    assert import_js_contexts(str(project)) == EXIT_ERROR

    out = capsys.readouterr().out
    assert "the index is unchanged" in out
    assert "Fix:" in out
    assert snapshot(project) == before


def test_a_partly_valid_via_js_roots_is_dropped_and_counted_but_runs(project, monkeypatch, capsys):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    monkeypatch.setenv("VIA_JS_ROOTS", '["src", "../x"]')

    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    assert "1 source root(s) ignored: invalid" in capsys.readouterr().out


def test_all_invalid_context_roots_are_rejected(project):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    assert import_js_contexts(str(project), explicit_roots=["../x"]) == EXIT_ERROR


@pytest.mark.parametrize("patterns", [["../**"], ["/etc/**"], ["{a,b}/**"], ["!src/**"], ["nope/**"]])
def test_roots_json_with_no_valid_root_fails_closed(project, capsys, patterns):
    before = _seed(project)
    (project / ".via" / "js" / "roots.json").write_text(json.dumps({"coverage_include": patterns}))
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")

    assert import_js_contexts(str(project)) == EXIT_ERROR

    out = capsys.readouterr().out
    assert "no usable source root" in out
    assert out.count("source root(s) ignored") <= 1
    assert snapshot(project) == before


def test_a_garbage_roots_json_is_ignored_with_a_note(project, capsys):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    (project / ".via" / "js" / "roots.json").write_text("garbage")

    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    assert "roots.json ignored" in capsys.readouterr().out


# --- nits ------------------------------------------------------------------------------------------------------------

def test_abstract_class_methods_get_body_ranges(tmp_path):
    path = tmp_path / "a.ts"
    path.write_text("export abstract class A {\n  abstract m(): void;\n  n() {\n    return 1;\n  }\n}\n")

    assert js_body_ranges(path)[("n", "method", "A")] == (4, 4)


def test_one_suffix_constant_is_shared():
    from via.commands.source_roots import JS_SOURCE_SUFFIXES

    assert jsimp.SOURCE_SUFFIXES is JS_SOURCE_SUFFIXES


def test_the_efficiency_join_ignores_a_test_symbol_of_another_language(project):
    from via.db.store import DatabaseStore

    with DatabaseStore(str(project / ".via" / "index.db"), str(project)) as store:
        store.upsert_test_run("x.py::t", "pass", 1.0, "t", language="python")
        fn = store.insert_symbol("f", "function", str(project / "f.py"), 1, "f", language="python")
        # Re-create a legacy conflicting symbol, which the current writer rejects.
        stray = store.conn.execute(
            "INSERT INTO symbols (symbol_name, symbol_type, file_path, line_number, qualified_name, language, runner)"
            " VALUES ('x.py::t', 'test', '<test>', 0, 'x.py::t', 'javascript', 'vitest')",
        ).lastrowid
        store.insert_relationship(fn, stray, "covered-by")

        assert store.get_test_efficiency_data("python")[0]["covered_symbol_count"] == 0


def test_the_wrapper_has_an_explicit_signature():
    import inspect

    params = inspect.signature(cov.import_js_contexts).parameters
    assert list(params) == ["project_root", "explicit_roots", "whole_project", "rel_dir"]


def test_cli_notes_an_ignored_path_for_javascript(project):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    result = run_via(project, "coverage", "import-contexts", "--language", "javascript", "some.coverage")

    assert result.returncode == 0, result.stderr
    assert "Note: the path argument is ignored for --language javascript" in result.stdout


def test_cli_help_says_where_the_javascript_scope_comes_from(project):
    result = run_via(project, "coverage", "import-contexts", "--help")

    assert "roots.json" in " ".join(result.stdout.split())




# --- Sprint 30: auto scope excludes agent folders and the harness; explicit roots bypass (ADR-30-2) ---------

def _write(root, rel):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("export function f() {\n  return 1;\n}\n")


@pytest.mark.parametrize("rel,reason", [
    ("agents/lib/x.js", "excluded directory"),
    ("agents/x.js", "excluded directory"),
    ("via/data/js/via_vitest_setup.mjs", "excluded directory"),
    ("vendored/vitest.via.config.mjs", "excluded directory"),
    ("htmlcov/c.js", "excluded directory"),
    ("playwright-report/a.js", "excluded directory"),
    ("test-results/a.js", "excluded directory"),
    ("storybook-static/a.js", "excluded directory"),
])
def test_auto_scope_rejects_agent_folders_harness_and_output_dirs(tmp_path, rel, reason):
    _write(tmp_path, rel)

    resolved, why = jsimp.resolve_covered_file(os.path.realpath(tmp_path), rel, None)

    assert resolved is None and why == reason


def test_auto_scope_keeps_a_nested_agents_folder_and_scripts(tmp_path):
    for rel in ("src/agents/planner.js", "scripts/s.mjs"):
        _write(tmp_path, rel)
    root = os.path.realpath(tmp_path)

    assert jsimp.resolve_covered_file(root, "src/agents/planner.js", None)[1] == "src/agents/planner.js"
    assert jsimp.resolve_covered_file(root, "scripts/s.mjs", None)[1] == "scripts/s.mjs"


@pytest.mark.parametrize("rel,roots", [
    ("agents/lib/x.js", ["agents/lib"]),
    ("via/data/js/via_vitest_setup.mjs", ["via/data/js"]),
    ("htmlcov/c.js", ["htmlcov"]),
])
def test_explicit_roots_bypass_the_auto_exclusions(tmp_path, rel, roots):
    _write(tmp_path, rel)

    resolved, key = jsimp.resolve_covered_file(os.path.realpath(tmp_path), rel, roots)

    assert resolved is not None and key == rel


@pytest.mark.parametrize("rel", ["src/node_modules/x.js", "src/.via/x.js", "src/.git/x.js", "agents/a.test.js", "agents/a.spec.ts"])
def test_hard_rules_hold_under_any_explicit_root(tmp_path, rel):
    _write(tmp_path, rel)

    resolved, why = jsimp.resolve_covered_file(os.path.realpath(tmp_path), rel, [rel.split('/')[0]])

    assert resolved is None and why in ("excluded file", "excluded directory")


def test_the_importer_uses_the_shared_auto_exclusion_predicate(tmp_path, monkeypatch):
    _write(tmp_path, "src/a.js")
    seen = []
    monkeypatch.setattr(jsimp, "is_js_auto_excluded", lambda rel: seen.append(rel) or False)

    resolved, key = jsimp.resolve_covered_file(os.path.realpath(tmp_path), "src/a.js", None)

    assert key == "src/a.js" and seen == ["src/a.js"]
