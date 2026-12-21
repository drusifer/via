"""Task 1.0 / ADR-29-9: TSX grammar routing and visible parse warnings."""

import os
import subprocess
import sys

import pytest

from via.core.parse_warnings import format_parse_warnings, parse_warning_message
from via.parsers.javascript_parser import JavaScriptParser

TSX = b"""import React from 'react';
interface Props { name: string; items: Array<number>; }
export function Card<T>({ name, items }: Props) {
  const label = <span className="x">{name}</span>;
  return <><div>{label}</div></>;
}
export const Badge = (p: Props) => <b>{p.name}</b>;
"""
GOOD_TS = b"export function f(x: unknown) { const y = <number>x; return y; }\n"


@pytest.fixture
def parser():
    return JavaScriptParser()


def test_tsx_component_parses_clean_with_symbols(parser):
    r = parser.parse("Card.tsx", TSX)
    assert r.parse_error is None
    assert r.language == "typescript"
    assert {"Card", "Badge"} <= {f.name for f in r.functions}


def test_same_jsx_as_ts_reports_error(parser):
    assert parser.parse("Card.ts", TSX).parse_error is not None


def test_ts_angle_bracket_assertion_parses_clean(parser):
    r = parser.parse("a.ts", GOOD_TS)
    assert r.parse_error is None
    assert [f.name for f in r.functions] == ["f"]


def test_tsx_rejects_angle_bracket_assertion_documenting_why_ts_stays(parser):
    assert parser.parse("a.tsx", GOOD_TS).parse_error is not None


@pytest.mark.parametrize("ext", [".mts", ".cts"])
def test_other_ts_extensions_use_ts_grammar(parser, ext):
    assert parser.parse("a" + ext, GOOD_TS).parse_error is None


def test_jsx_parses_clean(parser):
    r = parser.parse("a.jsx", b"export function A() { return <div>{1}</div>; }\n")
    assert r.parse_error is None
    assert r.language == "javascript"
    assert [f.name for f in r.functions] == ["A"]


def test_tsx_real_syntax_error_sets_error_line_and_keeps_symbols(parser):
    r = parser.parse("b.tsx", b"export function ok() { return 1; }\n\nconst x = (;\n")
    assert r.parse_error
    assert r.parse_error_line == 3
    assert [f.name for f in r.functions] == ["ok"]


def test_extension_only_routing_ignores_content(parser):
    assert parser._language_for_path("x.ts") == "typescript"
    assert parser.parse("x.ts", TSX).parse_error is not None  # TSX-looking content, TS grammar
    assert parser._language_for_path("X.TSX") == "tsx"


def test_parser_caches_are_per_grammar_singletons(parser):
    got = {k: parser._get_parser(k) for k in ("javascript", "typescript", "tsx")}
    assert len({id(v[0]) for v in got.values()}) == 3
    for k, v in got.items():
        assert JavaScriptParser()._get_parser(k)[0] is v[0]


def test_unknown_grammar_key_raises(parser):
    with pytest.raises(ValueError):
        parser._get_parser("dart")


def test_get_tree_sitter_parser_routes_by_extension(parser):
    assert parser.get_tree_sitter_parser("a.test.tsx") is parser._get_parser("tsx")[0]
    assert parser.get_tree_sitter_parser("a.test.ts") is parser._get_parser("typescript")[0]
    assert parser.get_tree_sitter_parser("a.js") is parser._get_parser("javascript")[0]


@pytest.mark.parametrize("src", [
    b"const f = () => g(1);\ndescribe('a', () => { it('b', function () { expect(1).toBe(1); }); });\n"
    b"const s = `t`; const u = 'v'; function h() { return foo.bar; }\n",
])
@pytest.mark.parametrize("name", ["a.js", "a.ts", "a.tsx"])
def test_node_type_parity_across_grammars(parser, src, name):
    tree = parser.get_tree_sitter_parser(name).parse(src)
    seen, stack = set(), [tree.root_node]
    while stack:
        n = stack.pop()
        seen.add(n.type)
        stack.extend(n.children)
    assert {"call_expression", "member_expression", "identifier", "arrow_function",
            "statement_block", "string", "template_string"} <= seen
    assert not tree.root_node.has_error


# ---- Parse warnings output contract ----

def test_no_warnings_prints_nothing():
    assert format_parse_warnings([]) == []


def test_warning_block_format_and_cap():
    items = [(f"f{i}.tsx", "syntax error near line 2") for i in range(23)]
    lines = format_parse_warnings(items)
    assert lines[0] == "Parse warnings: 23 file(s)"
    assert lines[1] == "  f0.tsx: syntax error near line 2"
    assert len(lines) == 1 + 20 + 1
    assert lines[-1] == "  +3 more"


def test_exactly_20_has_no_more_line():
    lines = format_parse_warnings([(f"f{i}.ts", "m") for i in range(20)])
    assert len(lines) == 21 and not lines[-1].startswith("  +")


def test_messages_are_user_readable():
    assert parse_warning_message("Syntax errors detected; partial parse returned", 7) == "syntax error near line 7"
    assert parse_warning_message("File exceeds 10MB parse limit", None) == "file too large to parse"
    assert parse_warning_message("tree-sitter parse failed: boom\x1b", None) == "could not be parsed"


@pytest.mark.parametrize("name", ["a\x1b[31mb.ts", "x\ry.ts", "‮.ts"])
def test_hostile_paths_are_escaped(name):
    out = "\n".join(format_parse_warnings([(name, "syntax error near line 1")]))
    assert "\x1b" not in out and "\r" not in out and "‮" not in out
    assert out.count("\n") == 1


def test_total_output_bounded():
    items = [("p" * 5000, "m" * 5000)] * 50
    assert len("\n".join(format_parse_warnings(items))) <= 8 * 1024


# ---- End to end: mixed .ts/.tsx/.jsx in one index run ----

def _run_index(root):
    return subprocess.run(
        [sys.executable, "-m", "via", "index", str(root)],
        capture_output=True, text=True, cwd=str(root), timeout=120,
    )


def test_mixed_index_run_warns_only_for_broken_file(tmp_path):
    (tmp_path / "ok.ts").write_bytes(GOOD_TS)
    (tmp_path / "Card.tsx").write_bytes(TSX)
    (tmp_path / "a.jsx").write_bytes(b"export const A = () => <div/>;\n")
    (tmp_path / "bad.tsx").write_bytes(b"const x = (;\n")
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Parse warnings: 1 file(s)" in r.stdout
    assert "  bad.tsx: syntax error near line 1" in r.stdout
    assert "Card.tsx:" not in r.stdout and "ok.ts:" not in r.stdout


def test_clean_index_run_prints_no_warning_block(tmp_path):
    (tmp_path / "Card.tsx").write_bytes(TSX)
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Parse warnings" not in r.stdout


def test_hostile_filename_escaped_in_index_output(tmp_path):
    name = "a\x1b[31mb.tsx"
    (tmp_path / name).write_bytes(b"const x = (;\n")
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "\x1b[31m" not in r.stdout
    assert "a\\x1b[31mb.tsx: syntax error near line 1" in r.stdout


# ---- C26 / S8: deep trees never raise RecursionError nor drop a file silently ----

def _deep_source(ext, depth):
    # The function body exercises the deep walkers; the exported global has no initializer walk.
    body = ("<div>" * depth + "x" + "</div>" * depth if ext in (".jsx", ".tsx")
            else "[" * depth + "1" + "]" * depth)
    return (f"export function deep() {{ fetch('/a'); return {body}; }}\n"
            "export const top = [1];\n").encode()


@pytest.mark.parametrize("depth", [5000, 50000])
@pytest.mark.parametrize("ext", [".js", ".jsx", ".tsx", ".ts"])
def test_deep_nesting_does_not_raise_recursion_error(parser, ext, depth):
    r = parser.parse("deep" + ext, _deep_source(ext, depth))
    # Either parsed (symbols present) or reported with a parse_error; never an exception.
    assert r.parse_error is not None or "deep" in {f.name for f in r.functions}


@pytest.mark.parametrize("ext", [".js", ".jsx", ".tsx"])
def test_deep_valid_file_is_parsed_and_not_failed(tmp_path, ext):
    (tmp_path / ("deep" + ext)).write_bytes(_deep_source(ext, 5000))
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Failed files:            0" in r.stdout
    assert "RecursionError" not in r.stdout + r.stderr


def test_unparseable_deep_file_is_reported_not_dropped(tmp_path):
    src = b"const x = " + b"[" * 50000 + b";\n"
    (tmp_path / "deep.tsx").write_bytes(src)
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Failed files:            0" in r.stdout
    assert "Parse warnings: 1 file(s)" in r.stdout
    assert "  deep.tsx: syntax error near line 1" in r.stdout


# ---- UAT D1-D3: recovered symbols kept, logs escaped, warnings survive incremental runs ----

def _symbol_names(root):
    import sqlite3
    db = sqlite3.connect(root / ".via" / "index.db")
    try:
        return {r[0] for r in db.execute("SELECT symbol_name FROM symbols")}
    finally:
        db.close()


def test_recovered_symbols_of_a_broken_file_are_stored_and_still_warned(tmp_path):
    (tmp_path / "broken.tsx").write_bytes(b"export function ok() { return 1; }\nconst x = (;\n")
    r = _run_index(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "  broken.tsx: syntax error near line 2" in r.stdout
    assert "ok" in _symbol_names(tmp_path)


def test_parse_warning_survives_incremental_reindex(tmp_path):
    (tmp_path / "broken.tsx").write_bytes(b"const x = (;\n")
    assert "Parse warnings: 1 file(s)" in _run_index(tmp_path).stdout
    again = _run_index(tmp_path)  # file unchanged: skipped, warning must persist
    assert "Parse warnings: 1 file(s)" in again.stdout
    (tmp_path / "broken.tsx").write_bytes(b"const x = 1;\n")
    os.utime(tmp_path / "broken.tsx", (9999999999, 9999999999))
    assert "Parse warnings" not in _run_index(tmp_path).stdout  # fixed file clears it


@pytest.mark.parametrize("name", ["a\x1b[31mb.tsx", "x\ry.tsx", "‮.tsx"])
def test_hostile_filename_is_escaped_in_logs_too(tmp_path, name):
    (tmp_path / name).write_bytes(b"const x = (;\n")
    r = subprocess.run(
        [sys.executable, "-m", "via", "-v", "index", str(tmp_path)],
        capture_output=True, text=True, cwd=str(tmp_path), timeout=120,
    )
    combined = r.stdout + r.stderr
    assert r.returncode == 0, combined
    for raw in ("\x1b", "\r", "‮"):
        assert raw not in combined.replace("\r\n", "\n").replace("\rDiscovering", "").replace("\rIndexing", "")
    assert "Parse error in" in r.stderr
