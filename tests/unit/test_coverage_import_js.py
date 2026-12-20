"""Task 3.2: `import_js_contexts` (C8 loader, C9a paths, C12 file names, C21 roots, ADR-29-5/-6/-7).

Worker artifacts are written by hand here; a real capture is exercised at the bottom (needs node).
"""

import builtins
import io
import json
import os
import re
import sqlite3
from pathlib import Path

import coverage
import pytest

from tests.coverage_projects import NODE_AVAILABLE, link_vitest_modules
from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands import coverage_js_import as jsimp
from via.commands.coverage_js_import import (
    check_coverage_path,
    import_js_contexts,
    resolve_import_roots,
)
from via.commands.coverage_run import run_pipeline
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS

needs_node = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")

SRC = (
    "export function add(a, b) {\n"      # 1 header
    "  return a + b;\n"                  # 2 body
    "}\n"                                # 3 closing brace
    "\n"
    "export const twice = (x) =>\n"       # 5 header
    "  x * 2;\n"                          # 6 body
    "\n"
    "export class Box {\n"                # 8
    "  open() {\n"                        # 9
    "    return 1;\n"                     # 10
    "  }\n"                               # 11
    "}\n"
)


def worker(tests):
    return json.dumps({"version": 1, "unmapped_files": 0, "tests": tests})


def rec(test_id, lines=None, status="pass", duration=0.01):
    return {"test_id": test_id, "status": status, "duration": duration, "lines": lines or {}}


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()
    (root / "src").mkdir()
    (root / "src" / "math.js").write_text(SRC)
    (root / "src" / "view.tsx").write_text("export const View = (p: {n: number}) => {\n  return <b>{p.n}</b>;\n};\n")
    (root / "tests").mkdir()
    assert run_via(root, "index", ".").returncode == 0
    (root / ".via" / "js" / "cov").mkdir(parents=True)
    return root


def put(project, tests, name="100-aa.json"):
    (project / ".via" / "js" / "cov" / name).write_text(worker(tests))


def put_raw(project, text, name="100-aa.json"):
    (project / ".via" / "js" / "cov" / name).write_text(text)


def db(project):
    return sqlite3.connect(str(project / ".via" / "index.db"))


def edges(project):
    sql = (
        "SELECT t.symbol_name, s.symbol_name FROM symbol_references r "
        "JOIN symbols s ON s.id = r.from_symbol_id JOIN symbols t ON t.id = r.to_symbol_id "
        "WHERE r.reference_type = 'covered-by' ORDER BY 1, 2"
    )
    with db(project) as conn:
        return conn.execute(sql).fetchall()


def runs(project, language="javascript"):
    with db(project) as conn:
        return dict(
            (tid, (status, lang))
            for tid, status, lang in conn.execute("SELECT test_id, status, language FROM test_runs")
            if lang == language
        )


def snapshot(project):
    with db(project) as conn:
        return {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
            for table in ("symbols", "symbol_references", "test_runs")
        }


# --- linking: body ranges, symbols, languages ----------------------------------------------------

def test_edges_use_body_ranges_not_header_or_closing_lines(project, capsys):
    put(project, [
        rec("tests/a.test.js::header only", {"src/math.js": [1, 3, 8, 9, 11, 12]}),
        rec("tests/a.test.js::runs add", {"src/math.js": [1, 2, 3]}),
        rec("tests/a.test.js::runs twice", {"src/math.js": [6]}),
        rec("tests/a.test.js::runs open", {"src/math.js": [10]}),
    ])

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert edges(project) == [
        ("tests/a.test.js::runs add", "add"),
        ("tests/a.test.js::runs open", "Box"),
        ("tests/a.test.js::runs open", "open"),
        ("tests/a.test.js::runs twice", "twice"),
    ]
    out = capsys.readouterr().out
    assert "Imported JavaScript per-test covered-by relationships: 4 across 4 tests" in out
    assert "Imported JavaScript test run metadata: 4 tests" in out


def test_tsx_file_and_test_symbols_are_language_tagged(project):
    put(project, [rec("tests/v.test.tsx::renders", {"src/view.tsx": [2]})])

    import_js_contexts(str(project))

    assert edges(project) == [("tests/v.test.tsx::renders", "View")]
    with db(project) as conn:
        row = conn.execute("SELECT language, file_path FROM symbols WHERE symbol_type = 'test'").fetchone()
    assert row == ("javascript", "<test>")


def test_test_runs_rows_carry_status_duration_and_language(project):
    put(project, [
        rec("t.test.js::ok", {"src/math.js": [2]}, "pass", 0.25),
        rec("t.test.js::bad", {"src/math.js": [2]}, "fail", 1.5),
        rec("t.test.js::skipped", None, "skip", 0),
        rec("t.test.js::later", None, "todo", 0),
        rec("t.test.js::dup", {"src/math.js": [2]}),
        rec("t.test.js::dup#2", {"src/math.js": [2]}),
    ])

    import_js_contexts(str(project))

    assert runs(project) == {
        "t.test.js::ok": ("pass", "javascript"),
        "t.test.js::bad": ("fail", "javascript"),
        "t.test.js::skipped": ("skip", "javascript"),
        "t.test.js::later": ("skip", "javascript"),
        "t.test.js::dup": ("pass", "javascript"),
        "t.test.js::dup#2": ("pass", "javascript"),
    }
    with db(project) as conn:
        assert conn.execute(
            "SELECT duration_seconds FROM test_runs WHERE test_id = 't.test.js::bad'"
        ).fetchone() == (1.5,)
    assert {t for t, _ in edges(project)} == {"t.test.js::ok", "t.test.js::bad", "t.test.js::dup", "t.test.js::dup#2"}


def test_results_json_supplies_tests_no_worker_recorded(project):
    put(project, [rec("tests/a.test.js::seen", {"src/math.js": [2]})])
    results = {"testResults": [{
        "name": f"{project}/tests/a.test.js",
        "assertionResults": [
            {"ancestorTitles": [], "title": "seen", "status": "failed", "duration": 5},
            {"ancestorTitles": ["suite"], "title": "in a skipped suite", "status": "skipped", "duration": None},
            {"ancestorTitles": ["suite"], "title": "later", "status": "todo", "duration": 0},
            {"ancestorTitles": ["suite"], "title": "later", "status": "pending", "duration": 0},
        ],
    }, {"name": "/elsewhere/x.test.js", "assertionResults": [
        {"ancestorTitles": [], "title": "outside", "status": "passed", "duration": 1}]}]}
    (project / ".via" / "js" / "results.json").write_text(json.dumps(results))

    import_js_contexts(str(project))

    assert runs(project) == {
        "tests/a.test.js::seen": ("fail", "javascript"),
        "tests/a.test.js::suite > in a skipped suite": ("skip", "javascript"),
        "tests/a.test.js::suite > later": ("skip", "javascript"),
        "tests/a.test.js::suite > later#2": ("skip", "javascript"),
    }


def test_query_round_trip_what_a_js_test_covers_and_who_covers_a_function(project):
    put(project, [
        rec("tests/a.test.js::adds", {"src/math.js": [2]}),
        rec("tests/a.test.js::doubles", {"src/math.js": [6]}),
    ])
    import_js_contexts(str(project))

    covers = run_via(project, "-mg", "*", "-tf", "--via", "covered-by", "-mg", "*adds*", "-oJ")
    assert covers.returncode == 0, covers.stderr
    assert [r["symbol_name"] for r in json.loads(covers.stdout)] == ["add"]

    covered = run_via(project, "-mg", "*", "-tf", "--sans", "covered-by", "-mg", "*", "-oJ")
    names = {r["symbol_name"] for r in json.loads(covered.stdout)}
    assert names == {"View"}  # `add` and `twice` are covered; `-tf` lists functions only


def test_shrink_warning_names_javascript(project, capsys):
    put(project, [rec(f"t.test.js::t{i}", {"src/math.js": [2]}) for i in range(12)])
    import_js_contexts(str(project))
    capsys.readouterr()

    put(project, [rec("t.test.js::t0", {"src/math.js": [2]})])
    import_js_contexts(str(project))

    out = capsys.readouterr().out
    assert "Warning: JavaScript: this import covers 1 tests, 12 were previously tracked." in out
    assert set(runs(project)) == {"t.test.js::t0"}


# --- language isolation (ADR-29-5) ---------------------------------------------------------------

def _python_import(project, test_ids=("tests/test_p.py::test_a", "tests/test_p.py::test_b")):
    src = project / "pkg.py"
    src.write_text("def pf():\n    return 1\n")
    run_via(project, "index", ".")
    data = project / ".coverage"
    if data.exists():
        data.unlink()
    data_set = coverage.CoverageData(basename=str(data))
    for test_id in test_ids:
        data_set.set_context(test_id)
        data_set.add_lines({str(src): {2}})
    data_set.write()
    (project / ".via" / "test_runs.json").write_text(json.dumps({
        t: {"status": "pass", "duration_seconds": 0.1, "last_run_at": "2026-01-01T00:00:00"} for t in test_ids
    }))
    assert cov.import_contexts(str(project), str(data)) == EXIT_SUCCESS


def _by_language(project):
    with db(project) as conn:
        return {
            "symbols": sorted(r[0] for r in conn.execute(
                "SELECT symbol_name || '/' || language FROM symbols WHERE symbol_type = 'test'")),
            "runs": sorted(conn.execute("SELECT test_id, language FROM test_runs")),
            "edges": sorted(edges(project)),
        }


def test_importing_javascript_then_python_leaves_the_other_language_untouched(project):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    import_js_contexts(str(project))
    js_only = _by_language(project)

    _python_import(project)

    both = _by_language(project)
    assert set(js_only["symbols"]) <= set(both["symbols"])
    assert ("t.test.js::a", "javascript") in both["runs"]
    assert ("t.test.js::a", "add") in both["edges"]
    assert ("tests/test_p.py::test_a", "pf") in both["edges"]
    assert sorted(runs(project, "python")) == ["tests/test_p.py::test_a", "tests/test_p.py::test_b"]


def test_importing_python_then_javascript_leaves_python_rows_byte_identical(project):
    _python_import(project)
    with db(project) as conn:
        python_before = (
            conn.execute("SELECT * FROM test_runs WHERE language = 'python' ORDER BY test_id").fetchall(),
            conn.execute("SELECT symbol_name, language FROM symbols WHERE symbol_type = 'test' AND language = 'python'"
                         " ORDER BY 1").fetchall(),
        )
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    import_js_contexts(str(project))
    import_js_contexts(str(project))  # a second JS import replaces only JS

    with db(project) as conn:
        assert conn.execute("SELECT * FROM test_runs WHERE language = 'python' ORDER BY test_id").fetchall() == python_before[0]
        assert conn.execute("SELECT symbol_name, language FROM symbols WHERE symbol_type = 'test' AND language = 'python'"
                            " ORDER BY 1").fetchall() == python_before[1]
    assert ("tests/test_p.py::test_a", "pf") in edges(project)


def test_a_python_reimport_does_not_clear_javascript(project):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])
    import_js_contexts(str(project))

    _python_import(project)
    _python_import(project, test_ids=("tests/test_p.py::only",))

    assert "t.test.js::a" in runs(project)
    assert ("t.test.js::a", "add") in edges(project)


# --- C8: hardened loading, whole-bundle atomicity ------------------------------------------------

def _seed(project):
    put(project, [rec("t.test.js::seed", {"src/math.js": [2]})], name="1-aa.json")
    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    _python_import(project)
    return snapshot(project)


BAD_FILES = {
    "truncated": lambda: worker([rec("t.test.js::x")])[:-9],
    "not json": lambda: "hello",
    "empty": lambda: "",
    "deep nesting 10k": lambda: "[" * 10_000 + "]" * 10_000,
    "deep inside tests": lambda: '{"tests": [' + "[" * 200 + "]" * 200 + "]}",
    "NaN duration": lambda: '{"tests":[{"test_id":"a","status":"pass","duration":NaN,"lines":{}}]}',
    "Infinity duration": lambda: '{"tests":[{"test_id":"a","status":"pass","duration":Infinity,"lines":{}}]}',
    "1e999 duration": lambda: '{"tests":[{"test_id":"a","status":"pass","duration":1e999,"lines":{}}]}',
    "negative duration": lambda: worker([rec("a", duration=-1)]),
    "top-level list": lambda: "[]",
    "tests not a list": lambda: '{"tests": 5}',
    "entry not an object": lambda: '{"tests": [5]}',
    "test id not a string": lambda: worker([rec(5)]),
    "test id empty": lambda: worker([rec("")]),
    "test id too long": lambda: worker([rec("x" * 1025)]),
    "test id with NUL": lambda: worker([rec("a\x00b")]),
    "test id with newline": lambda: worker([rec("a\nb")]),
    "bad status": lambda: worker([rec("a", status="passed")]),
    "status not a string": lambda: worker([rec("a", status=["pass"])]),
    "lines not an object": lambda: '{"tests":[{"test_id":"a","status":"pass","duration":0,"lines":[1]}]}',
    "line list not a list": lambda: worker([rec("a", {"src/math.js": 5})]),
    "line 1e9": lambda: worker([rec("a", {"src/math.js": [1_000_000_000]})]),
    "line zero": lambda: worker([rec("a", {"src/math.js": [0]})]),
    "line negative": lambda: worker([rec("a", {"src/math.js": [-3]})]),
    "line bool": lambda: worker([rec("a", {"src/math.js": [True]})]),
    "line float": lambda: worker([rec("a", {"src/math.js": [2.5]})]),
    "line string": lambda: worker([rec("a", {"src/math.js": ["2"]})]),
    "too many lines": lambda: worker([rec("a", {"src/math.js": list(range(1, 200_002))})]),
    "too many files": lambda: worker([rec("a", {f"src/f{i}.js": [1] for i in range(5001)})]),
    "duplicate id in one file": lambda: worker([rec("a"), rec("a")]),
}


@pytest.mark.parametrize("name", list(BAD_FILES))
def test_a_bad_worker_file_is_skipped_and_reported_while_good_files_import(project, capsys, name):
    put(project, [rec("t.test.js::good", {"src/math.js": [2]})], name="1-aa.json")
    put_raw(project, BAD_FILES[name](), name="2-bb.json")

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    out = capsys.readouterr().out
    assert "1 worker files ignored: " in out
    assert set(runs(project)) == {"t.test.js::good"}


@pytest.mark.parametrize("name", list(BAD_FILES))
def test_a_bundle_with_no_valid_file_is_rejected_and_the_database_is_unchanged(project, capsys, name):
    before = _seed(project)
    put_raw(project, BAD_FILES[name](), name="1-aa.json")

    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert snapshot(project) == before
    assert "the index is unchanged" in capsys.readouterr().out


def test_oversize_file_is_ignored_by_the_per_file_cap(project, monkeypatch, capsys):
    put(project, [rec("t.test.js::good", {"src/math.js": [2]})], name="1-aa.json")
    put(project, [rec(f"t.test.js::big{i}", {"src/math.js": [2]}) for i in range(20)], name="2-bb.json")
    monkeypatch.setattr(jsimp, "MAX_WORKER_BYTES", 400)

    import_js_contexts(str(project))

    out = capsys.readouterr().out
    assert "1 worker files ignored: larger than 400 bytes" in out
    assert set(runs(project)) == {"t.test.js::good"}


def test_aggregate_and_file_count_caps_reject_the_whole_bundle(project, monkeypatch, capsys):
    before = _seed(project)
    for n in range(3):
        put(project, [rec(f"t.test.js::t{n}", {"src/math.js": [2]})], name=f"{n + 10}-aa.json")

    monkeypatch.setattr(jsimp, "MAX_WORKER_FILES", 2)
    assert import_js_contexts(str(project)) == EXIT_ERROR
    monkeypatch.setattr(jsimp, "MAX_WORKER_FILES", 5000)
    monkeypatch.setattr(jsimp, "MAX_AGGREGATE_BYTES", 10)
    assert import_js_contexts(str(project)) == EXIT_ERROR

    assert snapshot(project) == before
    assert "the index is unchanged" in capsys.readouterr().out


def test_a_100k_test_file_imports(project):
    tests = [rec(f"big.test.js::t{i}", None, "skip", 0) for i in range(100_000)]
    put(project, tests)

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    # Only cardinality is under test; do not transfer/materialize 100,000 status rows.
    with db(project) as conn:
        count = conn.execute("SELECT COUNT(*) FROM test_runs WHERE language = 'javascript'").fetchone()[0]
    assert count == 100_000


def test_duplicate_test_ids_across_files_ignore_the_later_file(project, capsys):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})], name="1-aa.json")
    put(project, [rec("t.test.js::a", {"src/math.js": [6]}), rec("t.test.js::b", {})], name="2-bb.json")

    import_js_contexts(str(project))

    assert "1 worker files ignored: duplicate test id across worker files" in capsys.readouterr().out
    assert edges(project) == [("t.test.js::a", "add")]
    assert set(runs(project)) == {"t.test.js::a"}


def test_only_strictly_named_regular_worker_files_are_read(project, tmp_path):
    cov_dir = project / ".via" / "js" / "cov"
    put(project, [rec("t.test.js::good", {"src/math.js": [2]})], name="1-aa.json")
    put(project, [rec("t.test.js::tmp")], name="2-bb.json.tmp")
    put(project, [rec("t.test.js::named")], name="evil.json")
    put(project, [rec("t.test.js::upper")], name="3-AB.json")
    outside = tmp_path.parent / "outside_worker.json"
    outside.write_text(worker([rec("t.test.js::linked")]))
    (cov_dir / "4-cc.json").symlink_to(outside)
    os.mkfifo(cov_dir / "5-dd.json")

    import_js_contexts(str(project))

    assert set(runs(project)) == {"t.test.js::good"}


def test_symlinked_cov_directory_is_refused(project, tmp_path, capsys):
    real = project / ".via" / "js" / "cov"
    elsewhere = project / "elsewhere"
    real.rename(elsewhere)
    real.symlink_to(elsewhere)
    (elsewhere / "1-aa.json").write_text(worker([rec("t.test.js::a")]))

    assert import_js_contexts(str(project)) == EXIT_ERROR
    assert "not a plain directory" in capsys.readouterr().out


def test_missing_capture_and_missing_database_are_errors(tmp_path, capsys):
    assert import_js_contexts(str(tmp_path)) == EXIT_ERROR
    (tmp_path / ".via").mkdir()
    (tmp_path / ".via" / "index.db").write_text("")
    assert import_js_contexts(str(tmp_path)) == EXIT_ERROR
    assert "no JavaScript capture found" in capsys.readouterr().out


def test_a_failure_while_writing_rolls_the_whole_import_back(project, monkeypatch):
    before = _seed(project)
    put(project, [rec("t.test.js::new", {"src/math.js": [2]})], name="1-aa.json")

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(cov, "link_covered_symbols", boom)
    with pytest.raises(RuntimeError):
        import_js_contexts(str(project))

    assert snapshot(project) == before


def test_a_failure_while_writing_python_rolls_back_too(project, monkeypatch):
    before = _seed(project)
    monkeypatch.setattr(cov, "_import_test_runs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    with pytest.raises(RuntimeError):
        cov.import_contexts(str(project), str(project / ".coverage"))

    assert snapshot(project) == before


# --- C9a: coverage paths -------------------------------------------------------------------------

HOSTILE_PATHS = [
    "../outside.js", "src/../../outside.js", "/etc/passwd.js", "C:/Windows/x.js", "c:x.js",
    "src\\math.js", "src/math.js\x00.py", "./src/math.js", "src/./math.js", "src//math.js", "",
    "src/math.js/", "a" * 5000 + ".js", "src/ma\x1bth.js", "node_modules/pkg/index.js",
    ".via/js/via_vitest_setup.mjs", ".git/hooks/x.js", "src/math.py", "src/math.js.map", "src/missing.js",
    "src", "tests/a.test.js",
]


@pytest.mark.parametrize("path", HOSTILE_PATHS)
def test_hostile_coverage_paths_yield_zero_edges_and_never_fail_the_import(project, capsys, path):
    (project / "node_modules" / "pkg").mkdir(parents=True)
    (project / "node_modules" / "pkg" / "index.js").write_text(SRC)
    (project / "tests" / "a.test.js").write_text(SRC)
    put(project, [rec("t.test.js::h", {path: [2], "src/math.js": [2]}), rec("t.test.js::only", {path: [2]})])

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert edges(project) == [("t.test.js::h", "add")]
    assert "1 coverage path(s) ignored" in capsys.readouterr().out
    assert set(runs(project)) == {"t.test.js::h", "t.test.js::only"}


def test_pure_path_check_runs_before_any_filesystem_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("filesystem touched")

    monkeypatch.setattr(os.path, "realpath", forbidden)
    monkeypatch.setattr(os, "lstat", forbidden)
    monkeypatch.setattr(os, "stat", forbidden)
    monkeypatch.setattr(builtins, "open", forbidden)
    for path in ("../x.js", "/x.js", "C:/x.js", "a\\b.js", "a\x00.js", "a//b.js", "a/./b.js", ""):
        assert check_coverage_path(path) is not None
    assert check_coverage_path("src/ok.js") is None


def test_symlinks_pointing_outside_the_project_are_never_read(project, tmp_path_factory, monkeypatch):
    outside = tmp_path_factory.mktemp("outside_root")
    (outside / "secret.js").write_text(SRC)
    (outside / "dir").mkdir()
    (outside / "dir" / "inner.js").write_text(SRC)
    (project / "src" / "link.js").symlink_to(outside / "secret.js")
    (project / "src" / "linkdir").symlink_to(outside / "dir")
    opened = []
    real_open, real_os_open = builtins.open, os.open

    def spy_open(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    def spy_os_open(path, *args, **kwargs):
        opened.append(str(path))
        return real_os_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(os, "open", spy_os_open)
    monkeypatch.setattr(io, "open", spy_open)
    put(project, [rec("t.test.js::s", {"src/link.js": [2], "src/linkdir/inner.js": [2]})])

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert edges(project) == []
    assert not [p for p in opened if str(outside) in p]


def test_a_symlink_inside_the_project_is_keyed_by_its_real_path(project):
    (project / "src" / "alias.js").symlink_to(project / "src" / "math.js")
    put(project, [rec("t.test.js::a", {"src/alias.js": [2]})])

    import_js_contexts(str(project))

    assert edges(project) == [("t.test.js::a", "add")]


def test_oversized_source_files_are_skipped_with_a_count(project, monkeypatch, capsys):
    monkeypatch.setattr(jsimp, "MAX_SOURCE_BYTES", 10)
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    import_js_contexts(str(project))

    assert edges(project) == []
    assert "1 coverage path(s) ignored" in capsys.readouterr().out


# --- C21: roots ------------------------------------------------------------------------------------

def test_line_sets_outside_the_validated_roots_yield_zero_edges(project):
    (project / "lib").mkdir()
    (project / "lib" / "other.js").write_text(SRC)
    run_via(project, "index", ".")
    put(project, [rec("t.test.js::a", {"src/math.js": [2], "lib/other.js": [2]})])

    import_js_contexts(str(project), explicit_roots=["src"])

    assert [(t, s) for t, s in edges(project)] == [("t.test.js::a", "add")]
    assert {Path(p) for p in _edge_files(project)} == {project / "src" / "math.js"}


def test_auto_mode_capture_is_pruned_by_the_importer_using_the_context_roots(project):
    (project / "lib").mkdir()
    (project / "lib" / "other.js").write_text(SRC)
    run_via(project, "index", ".")
    put(project, [rec("t.test.js::a", {"src/math.js": [2], "lib/other.js": [2]})])

    import_js_contexts(str(project), explicit_roots=["lib"])
    assert {Path(p).name for p in _edge_files(project)} == {"other.js"}

    import_js_contexts(str(project), whole_project=True)
    assert {str(Path(p).relative_to(project)) for p in _edge_files(project)} == {"src/math.js", "lib/other.js"}


def _edge_files(project):
    with db(project) as conn:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT s.file_path FROM symbol_references r JOIN symbols s ON s.id = r.from_symbol_id "
            "WHERE r.reference_type = 'covered-by'")]


@pytest.mark.parametrize("roots", [
    ["../x"], ["/etc"], ["a\\b"], ["src/../../x"], ["C:/x"], ["src\x00"], ["node_modules"], [""], [5], ["nope"],
])
def test_tampered_context_roots_with_no_valid_root_reject_the_import(project, capsys, roots):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    assert import_js_contexts(str(project), explicit_roots=roots) == EXIT_ERROR

    out = capsys.readouterr().out
    assert "no usable source root in the run context" in out
    assert edges(project) == []


def test_a_symlinked_root_leading_outside_is_dropped(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside_dir")
    (project / "escape").symlink_to(outside, target_is_directory=True)

    result = resolve_import_roots(str(project), explicit_roots=["escape", "src"])

    assert result.roots == ["src"]
    assert result.dropped == 1


def test_a_lone_dot_means_the_whole_project(project):
    assert resolve_import_roots(str(project), explicit_roots=["."]).roots is None
    assert resolve_import_roots(str(project), explicit_roots=["src", "."]).roots == ["src"]  # only the lone form


def test_valid_and_invalid_roots_mix(project):
    result = resolve_import_roots(str(project), explicit_roots=["src", "../x", "tests"])
    assert result.roots == ["src", "tests"]
    assert result.dropped == 1


def _roots_json(project, document):
    path = project / ".via" / "js" / "roots.json"
    path.write_text(document if isinstance(document, str) else json.dumps(document))


def test_roots_json_coverage_include_becomes_roots(project):
    _roots_json(project, {"coverage_include": ["src/**"]})
    assert resolve_import_roots(str(project)).roots == ["src"]


@pytest.mark.parametrize("document", [
    {"a": {"b": {"c": {"coverage_include": ["src/**"]}}}},
    "not json",
    '{"coverage_include": ["src/**"]',
    '{"coverage_include": NaN}',
    [],
])
def test_an_unreadable_or_hintless_roots_json_is_not_a_hint(project, document):
    _roots_json(project, document)
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    assert resolve_import_roots(str(project)).roots is None

    assert import_js_contexts(str(project)) == EXIT_SUCCESS
    assert edges(project) == [("t.test.js::a", "add")]


@pytest.mark.parametrize("document", [
    {"coverage_include": ["../**"]},
    {"coverage_include": ["/etc/**"]},
    {"coverage_include": ["{a,b}/**"]},
    {"coverage_include": ["!src/**"]},
    {"coverage_include": ["a" * 10_000]},
    {"coverage_include": [5]},
    {"coverage_include": "src/**"},
    {"coverage_include": [["src/**"]]},
    {"coverage_include": ["src/**"] * 65},
])
def test_a_roots_json_whose_roots_are_all_unusable_fails_closed(project, document):
    _roots_json(project, document)
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    with pytest.raises(jsimp.BundleRejected, match="no usable source root"):
        resolve_import_roots(str(project))

    assert import_js_contexts(str(project)) == EXIT_ERROR
    assert edges(project) == []


def test_an_oversize_roots_json_is_ignored_with_a_note(project, monkeypatch):
    _roots_json(project, {"coverage_include": ["src/**"]})
    monkeypatch.setattr(jsimp, "MAX_ROOTS_BYTES", 10)

    result = resolve_import_roots(str(project))

    assert result.roots is None
    assert result.dropped == 1
    assert "roots.json ignored" in result.notes[0]


def test_a_too_deep_roots_json_is_ignored(project):
    _roots_json(project, "[" * 10 + "]" * 10)

    result = resolve_import_roots(str(project))

    assert result.roots is None
    assert result.dropped == 1


def test_a_symlinked_roots_json_is_ignored(project, tmp_path):
    outside = tmp_path.parent / "roots_outside.json"
    outside.write_text('{"coverage_include": ["src/**"]}')
    (project / ".via" / "js" / "roots.json").symlink_to(outside)

    result = resolve_import_roots(str(project))

    assert result.roots is None
    assert result.dropped == 1


@pytest.mark.parametrize("value", [
    '["../x"]', '["/etc"]', '["a\\\\b"]', '"src"', '{"a": 1}', "not json", '[5]', '["src", 5]', "[" * 100,
    json.dumps(["src"] * 65), '["' + "a" * 2000 + '"]', '[NaN]', "[]",
])
def test_hostile_via_js_roots_are_rejected(project, value):
    with pytest.raises(jsimp.BundleRejected):
        resolve_import_roots(str(project), env={"VIA_JS_ROOTS": value})


def test_valid_via_js_roots_are_used_and_the_run_context_wins(project):
    assert resolve_import_roots(str(project), env={"VIA_JS_ROOTS": '["src"]'}).roots == ["src"]
    assert resolve_import_roots(str(project), env={"VIA_JS_ROOTS": '["."]'}).roots is None
    assert resolve_import_roots(str(project), explicit_roots=["tests"], env={"VIA_JS_ROOTS": '["src"]'}).roots == ["tests"]


def test_symlinked_via_js_roots_directory_outside_is_rejected(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside_roots")
    (project / "out").symlink_to(outside, target_is_directory=True)
    with pytest.raises(jsimp.BundleRejected, match="no usable source root"):
        resolve_import_roots(str(project), env={"VIA_JS_ROOTS": '["out"]'})


# --- Python test_runs.json shares the loader -------------------------------------------------------

PYTHON_BAD_RUNS = {
    "not json": "nope",
    "NaN": '{"a::b": {"status": "pass", "duration_seconds": NaN, "last_run_at": "t"}}',
    "list": "[]",
    "deep": "[" * 10_000,
}


@pytest.mark.parametrize("name", list(PYTHON_BAD_RUNS))
def test_a_bad_python_test_runs_file_is_ignored_with_a_warning_and_edges_still_import(tmp_path, capsys, name):
    src = tmp_path / "app.py"
    src.write_text("def f():\n    return 1\n")
    data = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    data.set_context("tests/test_app.py::test_f")
    data.add_lines({str(src): {2}})
    data.write()
    assert run_via(tmp_path, "index", ".").returncode == 0
    (tmp_path / ".via" / "test_runs.json").write_text(PYTHON_BAD_RUNS[name])

    assert cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage")) == EXIT_SUCCESS

    out = capsys.readouterr().out
    assert "Warning: test_runs.json ignored:" in out
    assert "Imported test run metadata: 0 tests" in out
    with db(tmp_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM symbol_references WHERE reference_type='covered-by'").fetchone()[0] == 1


def test_python_test_runs_json_symlink_is_not_followed(tmp_path, capsys):
    src = tmp_path / "app.py"
    src.write_text("def f():\n    return 1\n")
    data = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    data.set_context("tests/test_app.py::test_f")
    data.add_lines({str(src): {2}})
    data.write()
    run_via(tmp_path, "index", ".")
    real = tmp_path / "elsewhere.json"
    real.write_text('{"a::b": {"status": "pass", "duration_seconds": 1, "last_run_at": "t"}}')
    (tmp_path / ".via" / "test_runs.json").symlink_to(real)

    cov.import_contexts(str(tmp_path), str(tmp_path / ".coverage"))

    assert "symlinks are not followed" in capsys.readouterr().out
    with db(tmp_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM test_runs").fetchone()[0] == 0


# --- CLI ---------------------------------------------------------------------------------------------

def test_cli_import_contexts_language_javascript(project):
    put(project, [rec("t.test.js::a", {"src/math.js": [2]})])

    result = run_via(project, "coverage", "import-contexts", "--language", "javascript")

    assert result.returncode == 0, result.stderr
    assert "Imported JavaScript per-test covered-by relationships: 1 across 1 tests" in result.stdout
    assert edges(project) == [("t.test.js::a", "add")]


def test_cli_default_language_is_still_python(project):
    result = run_via(project, "coverage", "import-contexts", ".coverage")
    assert result.returncode == EXIT_ERROR
    assert "Coverage data file not found" in result.stdout


def test_cli_rejects_unknown_language(project):
    assert run_via(project, "coverage", "import-contexts", "--language", "cobol").returncode == 2


# --- real captures (node) -------------------------------------------------------------------------------

JS_ONLY_EDGES = {
    ("tests/math.test.ts::math > add > adds two numbers", "add"),
    ("tests/math.test.ts::math > add > works", "add"),
    ("tests/math.test.ts::math > add > works#2", "add"),
    ("tests/math.test.ts::math > add > adds 1 and 1", "add"),
    ("tests/math.test.ts::math > add > adds 2 and 3", "add"),
    ("tests/math.test.ts::math > clamp > clamps below the lower bound", "clamp"),
    ("tests/math.test.ts::math > clamp > deliberately fails", "clamp"),
    ("tests/Greeting.test.tsx::Greeting > greets Ada", "Greeting"),
    ("tests/Greeting.test.tsx::Greeting > greets Ada", "h"),
    ("tests/Greeting.test.tsx::Greeting > greets Grace", "Greeting"),
    ("tests/Greeting.test.tsx::Greeting > greets Grace", "h"),
    ("tests/Greeting.test.tsx::Greeting > creates an element for the component", "h"),
}


@needs_node
def test_real_js_only_run_imports_tests_edges_and_statuses(coverage_project, tmp_path, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    assert run_pipeline(str(project), no_python=True, output_path=str(tmp_path / "r.html")) == EXIT_SUCCESS

    assert set(edges(project)) == JS_ONLY_EDGES
    statuses = runs(project)
    assert len(statuses) == 11
    assert statuses["tests/math.test.ts::math > clamp > deliberately fails"][0] == "fail"
    assert statuses["tests/math.test.ts::math > clamp > clamps above the upper bound"][0] == "skip"
    assert sorted(s for s, _ in statuses.values()).count("pass") == 9
    assert "neverCalled" not in {s for _, s in edges(project)}


@needs_node
def test_real_mixed_run_keeps_python_data_intact(coverage_project, tmp_path, capsys):
    project = coverage_project("mixed")
    link_vitest_modules(project / "web")
    out = tmp_path / "mixed.html"

    rc = run_pipeline(str(project), output_path=str(out), pytest_args=["tests/", "-q"])

    text = capsys.readouterr().out
    assert rc == EXIT_SUCCESS
    assert len([line for line in text.splitlines() if re.match(r"^\[\d+/\d+\]", line)]) == 6
    assert "Imported JavaScript test run metadata: 11 tests" in text
    assert "Note: some JavaScript tests failed" in text
    assert list((project / ".via" / "js" / "cov").glob("*.json"))
    assert out.exists()
    py_runs, js_runs = runs(project, "python"), runs(project, "javascript")
    assert py_runs
    assert len(js_runs) == 11
    assert all(".py::" in t for t in py_runs)
    assert not any(".py::" in t for t in js_runs)
    all_edges = edges(project)
    assert {t for t, _ in all_edges if ".py::" in t}  # python edges present
    js_edges = {(t, s) for t, s in all_edges if ".py::" not in t}
    assert ("web/tests/math.test.ts::math > add > works", "add") in js_edges
    assert {s for _, s in js_edges} == {"add", "clamp", "Greeting", "h"}
    with db(project) as conn:
        langs = dict(conn.execute("SELECT language, COUNT(*) FROM symbols WHERE symbol_type = 'test' GROUP BY language"))
    assert langs.get("python", 0) > 0
    assert langs.get("javascript", 0) > 0

    # a second, JavaScript-less run (python only) must not touch the JavaScript rows
    js_before = runs(project, "javascript")
    assert run_pipeline(str(project), no_js=True, output_path=str(tmp_path / "m2.html"), pytest_args=["tests/", "-q"]) == EXIT_SUCCESS
    assert runs(project, "javascript") == js_before
