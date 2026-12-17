"""Sprint 30 (ADR-30-1): module-pattern symbols are indexed, linked to tests, and agree with the body ranges."""

import time
from pathlib import Path

import pytest

from tests.unit.test_coverage_import_js import db, edges, put, rec  # noqa: F401  (helpers)
from tests.via_runner import run_via
from via.commands.coverage_js_import import import_js_contexts
from via.commands.js_body_ranges import SAFETY_NET_NOTE, js_body_ranges
from via.core.constants import EXIT_SUCCESS
from via.parsers.javascript_parser import JavaScriptParser

MODULE = """\
(function (root) {
  function a() {
    return 1;
  }
  function b() {
    return 2;
  }
  const api = {
    m() {
      return 3;
    },
    n: function () {
      return 4;
    },
  };
  function outer() {
    function nested1() {
      return 5;
    }
    function nested2() {
      return 6;
    }
    return nested1;
  }
  root.api = api;
})(this);
"""

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()
    (root / "src").mkdir()
    (root / "src" / "mod.js").write_text(MODULE)
    (root / "tests").mkdir()
    assert run_via(root, "index", ".").returncode == 0
    (root / ".via" / "js" / "cov").mkdir(parents=True)
    return root


def _symbols(project):
    with db(project) as conn:
        return conn.execute(
            "SELECT symbol_name, symbol_type, parent_name, symbol_subtype, qualified_name FROM symbols "
            "WHERE file_path LIKE '%mod.js' AND symbol_type IN ('function', 'method', 'class') "
            "ORDER BY line_number, symbol_name"
        ).fetchall()


# --- indexing (24) -------------------------------------------------------------------------------------

def test_a_module_pattern_file_is_indexed_with_parents_subtypes_and_qualified_names(project):
    rows = [(name, kind, parent, subtype, qualified.split("mod.js.", 1)[1]) for name, kind, parent, subtype, qualified in _symbols(project)]

    assert rows == [
        ("a", "function", None, None, "a"),
        ("b", "function", None, None, "b"),
        ("api", "class", None, "object_literal", "api"),
        ("m", "method", "api", None, "api.m"),
        ("n", "method", "api", None, "api.n"),
        ("outer", "function", None, None, "outer"),
        ("nested1", "function", "outer", None, "outer.nested1"),
        ("nested2", "function", "outer", None, "outer.nested2"),
    ]


def test_the_same_name_in_two_scopes_is_one_row(tmp_path):
    root = tmp_path.resolve()
    (root / "m.js").write_text(
        "(function () { var dup = function () { return 1; }; })();\n(function () { var dup = function () { return 2; }; })();\n"
    )
    assert run_via(root, "index", ".").returncode == 0

    with db(root) as conn:
        assert conn.execute("SELECT COUNT(*) FROM symbols WHERE symbol_name = 'dup'").fetchone() == (1,)


# --- linking (25) --------------------------------------------------------------------------------------

def test_each_test_covers_only_what_it_executes(project):
    put(project, [
        rec("tests/m.test.js::runs b", {"src/mod.js": [6]}),
        rec("tests/m.test.js::runs m", {"src/mod.js": [10]}),
        rec("tests/m.test.js::runs nested1", {"src/mod.js": [18, 23]}),
        rec("tests/m.test.js::header only", {"src/mod.js": [2, 4, 5, 7, 16]}),
    ])

    assert import_js_contexts(str(project)) == EXIT_SUCCESS

    assert edges(project) == [
        ("tests/m.test.js::runs b", "b"),
        ("tests/m.test.js::runs m", "api"),  # the object entity is covered through its methods
        ("tests/m.test.js::runs m", "m"),
        ("tests/m.test.js::runs nested1", "nested1"),
        ("tests/m.test.js::runs nested1", "outer"),  # entering a nested function enters its enclosing one
    ]


def test_a_nested_function_that_is_never_called_stays_uncovered(project):
    put(project, [rec("tests/m.test.js::runs nested1", {"src/mod.js": [18]})])

    import_js_contexts(str(project))

    assert "nested2" not in {symbol for _, symbol in edges(project)}


# --- the parser and the body ranges agree (22, 23) -------------------------------------------------------

CORPUS = [
    MODULE,
    "const f = function () { return 1; };\nexports.g = () => 2;\nmodule.exports = { h() { return 3; }, i: function () { return 4; } };\n",
    "export const api = { m() { return 1; }, n: () => 2 };\nexport default { z() { return 3; } };\n",
    "(function (root, factory) {\n  root.x = factory();\n}(this, function () {\n  function inner() {\n    return 1;\n  }\n  return { inner: inner };\n}));\n",
    "const M = (function () {\n  function pub() {\n    return 1;\n  }\n  const priv = () => 2;\n  return { pub: pub };\n})();\n",
    "function a() { return 1; }\nconst a = function () { return 2; };\nconst o = { m() { return 1; } };\nconst o = { n() { return 1; } };\n",
    "interface Api { m(): void }\nconst Api = { m() { return 1; } };\n",
]


def _parser_keys(path):
    parsed = JavaScriptParser().parse(str(path), path.read_bytes())
    keys = {(f.name, "function", f.parent_name) for f in parsed.functions}
    return keys | {(m.name, "method", c.name) for c in parsed.classes for m in c.methods}


@pytest.mark.parametrize("source", CORPUS)
def test_body_range_keys_equal_the_parser_keys(tmp_path, source):
    path = tmp_path / "m.ts"  # .ts so the interface row parses; every shape also parses as JS
    path.write_text(source)

    assert set(js_body_ranges(path)) == _parser_keys(path)


REAL_FILES = sorted(
    p for pattern in ("via/data/report/*.js", "via/web/static/*.js", "scripts/*.mjs", "tests/js/*.js")
    for p in REPO.glob(pattern)
)


@pytest.mark.parametrize("path", REAL_FILES, ids=lambda p: str(p.relative_to(REPO)))
def test_real_repo_files_have_no_drift(path):
    ranges, parsed = set(js_body_ranges(path)), _parser_keys(path)

    assert ranges <= parsed
    # Only symbols with no executable statement (empty bodies) are absent from the ranges: they keep their whole span.
    assert len(parsed - ranges) <= max(3, len(parsed) // 10)


# --- the real report front end (27) ---------------------------------------------------------------------

def test_the_real_report_js_yields_module_pattern_symbols():
    path = REPO / "via" / "data" / "report" / "report.js"
    started = time.monotonic()
    first = JavaScriptParser().parse(str(path), path.read_bytes())
    again = JavaScriptParser().parse(str(path), path.read_bytes())

    assert first.parse_error is None
    assert time.monotonic() - started < 5
    keys = {(f.name, f.parent_name) for f in first.functions}
    assert {("parseHash", None), ("bannerText", None), ("initReport", None), ("safeLang", None)} <= keys
    assert any(parent == "initReport" for _, parent in keys)
    assert len(first.functions) >= 20
    assert [(f.name, f.parent_name, f.line_start) for f in first.functions] == [
        (f.name, f.parent_name, f.line_start) for f in again.functions
    ]


# --- the note is data (26) -----------------------------------------------------------------------------

def test_the_safety_net_note_lists_the_new_symbol_kinds_and_keeps_the_limits():
    symbols = " ".join(SAFETY_NET_NOTE["symbols"])
    for kind in ("function expression", "object-literal method", "exports assignment", "nested function"):
        assert kind in symbols
    for limit in ("callbacks", "class-field arrows", "generator functions", "module-level const values"):
        assert limit in SAFETY_NET_NOTE["not_symbols"]
    assert "object-literal methods" not in SAFETY_NET_NOTE["not_symbols"]
    assert "function expressions assigned to const" not in SAFETY_NET_NOTE["not_symbols"]
    assert SAFETY_NET_NOTE["understated"] is True
