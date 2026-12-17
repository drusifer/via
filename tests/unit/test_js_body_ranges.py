"""Task 3.1 / ADR-29-2: `_js_body_ranges` tightens V8 line sets to symbol body ranges."""

import pytest

from via.commands.coverage import _body_ranges, _python_body_ranges
from via.commands.js_body_ranges import js_body_ranges as _js_body_ranges

JS = """\
'use strict';
import x from './x';

export function declared(a) {
  // comment
  const b = a + 1;
  return b;
}

function bare(a) {
  return a;
}

export const arrowBlock = (a) => {
  'use strict';
  if (a) {
    return 1;
  }
  return 2;
};

const arrowExpr = (a) =>
  a + 1;

const fnExpr = function (a) {
  return a;
};

const emptyFn = () => {};

class Widget {
  constructor(v) {
    this.v = v;
  }

  render() {
    return this.v;
  }

  static make() {
    return new Widget(1);
  }

  get size() {
    return 1;
  }

  field = () => 1;
}

export default class Other {
  go() {
    return 1;
  }
}

const plain = 5;
items.forEach((item) => {
  callback(item);
});
"""


@pytest.fixture
def ranges(tmp_path):
    path = tmp_path / "mod.js"
    path.write_text(JS)
    return _js_body_ranges(path)


def test_declaration_exported_and_bare_use_first_to_last_statement(ranges):
    assert ranges[("declared", "function", None)] == (6, 7)  # comment, header and `}` excluded
    assert ranges[("bare", "function", None)] == (11, 11)


def test_arrow_with_block_body_skips_directive_header_and_brace(ranges):
    assert ranges[("arrowBlock", "function", None)] == (16, 19)


def test_arrow_expression_body_uses_the_expression_lines(ranges):
    assert ranges[("arrowExpr", "function", None)] == (22, 23)


def test_function_expression_assigned_to_a_const_is_a_symbol(ranges):
    assert ranges[("fnExpr", "function", None)] == (26, 26)


def test_empty_body_has_no_range_and_falls_back_to_the_parser_span(ranges):
    assert ("emptyFn", "function", None) not in ranges


def test_class_methods_static_and_accessors(ranges):
    assert ranges[("constructor", "method", "Widget")] == (33, 33)
    assert ranges[("render", "method", "Widget")] == (37, 37)
    assert ranges[("make", "method", "Widget")] == (41, 41)
    assert ranges[("size", "method", "Widget")] == (45, 45)
    assert ranges[("go", "method", "Other")] == (53, 53)


def test_callbacks_class_fields_and_const_globals_are_not_symbols(ranges):
    names = {key[0] for key in ranges}
    assert not names & {"field", "plain", "item", "callback", "forEach"}


def test_header_directive_and_closing_brace_lines_are_outside_every_range(ranges):
    headers = {4, 8, 10, 12, 14, 15, 20, 25, 27, 29, 32, 34, 36, 38, 40, 42, 44, 46, 52, 54}
    covered = {line for start, end in ranges.values() for line in range(start, end + 1)}

    assert covered
    assert not headers & covered


def test_ts_with_types_and_overloads(tmp_path):
    path = tmp_path / "m.ts"
    path.write_text(
        "export function f(a: number): number;\n"
        "export function f(a: string): string;\n"
        "export function f(a: any): any {\n"
        "  return a;\n"
        "}\n"
        "export interface I { x: number }\n"
        "export const g = (a: number): number => a * 2;\n"
        "export class C<T> {\n"
        "  private v: T;\n"
        "  get(): T {\n"
        "    return this.v;\n"
        "  }\n"
        "}\n"
    )
    ranges = _js_body_ranges(path)
    assert ranges[("f", "function", None)] == (4, 4)
    assert ranges[("g", "function", None)] == (7, 7)
    assert ranges[("get", "method", "C")] == (11, 11)


def test_tsx_uses_the_tsx_grammar(tmp_path):
    path = tmp_path / "view.tsx"
    path.write_text(
        "export const View = (p: { n: number }) => {\n"
        "  const el = <div>{p.n}</div>;\n"
        "  return el;\n"
        "};\n"
        "export function Plain() {\n"
        "  return <span />;\n"
        "}\n"
    )
    ranges = _js_body_ranges(path)
    assert ranges[("View", "function", None)] == (2, 3)
    assert ranges[("Plain", "function", None)] == (6, 6)


def test_jsx_file(tmp_path):
    path = tmp_path / "v.jsx"
    path.write_text("export function V() {\n  return <b>x</b>;\n}\n")
    assert _js_body_ranges(path)[("V", "function", None)] == (2, 2)


def test_syntax_error_returns_what_parsed_and_never_raises(tmp_path):
    path = tmp_path / "bad.js"
    path.write_text("function ok() {\n  return 1;\n}\nfunction broken( {\n")
    assert _js_body_ranges(path)[("ok", "function", None)] == (2, 2)


def test_unsupported_missing_and_oversized_files_are_empty(tmp_path, monkeypatch):
    other = tmp_path / "a.dart"
    other.write_text("void f() {}\n")
    assert _js_body_ranges(other) == {}
    assert _js_body_ranges(tmp_path / "missing.js") == {}
    big = tmp_path / "big.js"
    big.write_text("function f() { return 1; }\n")
    monkeypatch.setattr("via.commands.js_body_ranges.MAX_SOURCE_BYTES", 5)
    assert _js_body_ranges(big) == {}


def test_dispatch_is_per_extension(tmp_path):
    py = tmp_path / "m.py"
    py.write_text("def f():\n    return 1\n")
    js = tmp_path / "m.js"
    js.write_text("function f() {\n  return 1;\n}\n")
    assert _body_ranges(py) == _python_body_ranges(py) == {("f", "function", None): (2, 2)}
    assert _body_ranges(js) == {("f", "function", None): (2, 2)}
    assert _body_ranges(tmp_path / "m.md") == {}
    assert _body_ranges(tmp_path / "m.TS") == {}  # absent file: empty, not an error


def test_duplicate_accessor_names_merge_into_one_span(tmp_path):
    path = tmp_path / "a.js"
    path.write_text(
        "class A {\n  get v() {\n    return 1;\n  }\n  set v(x) {\n    this.x = x;\n  }\n}\n"
    )
    assert _js_body_ranges(path)[("v", "method", "A")] == (3, 6)


EXPRESSION_ARROWS = [
    ("single line", "const f = (a) => a * 3;\n", (1, 1)),
    ("expression on the next line", "const f = (a) =>\n  a * 3;\n", (1, 2)),
    ("expression over three lines", "export const f = (a: number) =>\n  a *\n  3;\n", (1, 3)),
    ("parenthesised", "const f = (a) => (\n  a + 1\n);\n", (1, 3)),
    ("object literal result", "const f = (a) => ({\n  a,\n});\n", (1, 3)),
    ("comment before the expression", "const f = (a) =>\n  // note\n  a * 3;\n", (1, 3)),
    ("typescript generic", "const f = <T,>(a: T) =>\n  a;\n", (1, 2)),
    ("async", "const f = async (a) =>\n  await a;\n", (1, 2)),
    ("let and var", "let f = (a) =>\n  a;\nvar g = (a) =>\n  a;\n", (1, 2)),
]


@pytest.mark.parametrize("label, source, expected", EXPRESSION_ARROWS, ids=[e[0] for e in EXPRESSION_ARROWS])
def test_expression_bodied_arrows_span_their_header_and_every_expression_line(tmp_path, label, source, expected):
    path = tmp_path / "m.ts"
    path.write_text(source)

    assert _js_body_ranges(path)[("f", "function", None)] == expected


def test_block_bodied_arrows_still_exclude_the_header(tmp_path):
    path = tmp_path / "m.ts"
    path.write_text("const f = (a) => {\n  return a;\n};\n")

    assert _js_body_ranges(path)[("f", "function", None)] == (2, 2)
