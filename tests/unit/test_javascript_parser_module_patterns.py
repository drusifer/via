"""Sprint 30 (ADR-30-1): JS module-pattern symbols (IIFE, UMD, object literals, export assignments)."""

import time

import pytest

from via.parsers import _js_scopes
from via.parsers.javascript_parser import JavaScriptParser

_PARSER = JavaScriptParser()


def parse(source, path="m.js"):
    return _PARSER.parse(path, source.encode())


def functions(result):
    """{(name, parent, subtype)} of every function symbol."""
    return {(f.name, getattr(f, "parent_name", None), f.symbol_subtype) for f in result.functions}


def objects(result):
    """{name: sorted method names} of every object-literal entity."""
    return {c.name: sorted(m.name for m in c.methods) for c in result.classes if c.symbol_subtype == "object_literal"}


def names(result):
    return {f.name for f in result.functions}


# --- A1: every positive row of the closed list --------------------------------------------------------------

FUNCTION_EXPRESSIONS = [
    ("const f = function () { return 1; };", {("f", None, "function_expression")}),
    ("let f = function g() { return 1; };", {("f", None, "function_expression")}),
    ("var f = async function () { return 1; };", {("f", None, "function_expression")}),
    ("export const f = function () { return 1; };", {("f", None, "function_expression")}),
    ("const f = () => 1;", {("f", None, "arrow_function")}),  # unchanged
    ("function f() { return 1; }", {("f", None, None)}),  # unchanged
    ("export function f() { return 1; }", {("f", None, None)}),  # unchanged
]


@pytest.mark.parametrize("source,expected", FUNCTION_EXPRESSIONS)
def test_function_expressions_and_existing_shapes(source, expected):
    assert functions(parse(source)) == expected


def test_the_grammar_names_function_expressions_function_expression():
    """Pins the grammar fact the extractor relies on (tree-sitter-javascript 0.25)."""
    tree = _PARSER.get_tree_sitter_parser("m.js").parse(b"const f = function () {};")
    declarator = tree.root_node.children[0].children[1]

    assert declarator.child_by_field_name("value").type == "function_expression"


OBJECTS = [
    ("const api = { m() { return 1; }, n: function () { return 2; }, o: () => 3, p: 5, q: { x() { return 4; } } };",
     {"api": ["m", "n", "o"]}),
    ("module.exports = { m() { return 1; } };", {"module.exports": ["m"]}),
    ("export default { m() { return 1; } };", {"default": ["m"]}),
    ("root.Api = { m() { return 1; } };", {"Api": ["m"]}),
    ("exports.Api = { m() { return 1; }, async n() {} };", {"Api": ["m", "n"]}),
    ("export const api = { m() { return 1; } };", {"api": ["m"]}),
]


@pytest.mark.parametrize("source,expected", OBJECTS)
def test_object_literals_become_entities_with_their_function_members(source, expected):
    result = parse(source)

    assert objects(result) == expected
    assert not result.globals


def test_object_entities_are_classes_with_subtype_and_method_spans():
    result = parse("const api = {\n  m() {\n    return 1;\n  },\n  p: 5,\n};\n")
    entity = result.classes[0]

    assert (entity.name, entity.symbol_subtype) == ("api", "object_literal")
    assert (entity.line_start, entity.line_end) == (1, 6)
    assert [(m.name, m.line_start, m.line_end) for m in entity.methods] == [("m", 2, 4)]


EXPORT_ASSIGNMENTS = [
    ("exports.f = function () { return 1; };", {("f", None, "function_expression")}),
    ("exports.f = () => 1;", {("f", None, "arrow_function")}),
    ("module.exports.f = function () { return 1; };", {("f", None, "function_expression")}),
    ("root.f = function () { return 1; };", {("f", None, "function_expression")}),
    ("window.f = () => 1;", {("f", None, "arrow_function")}),
    ("this.f = function () { return 1; };", {("f", None, "function_expression")}),
    ("module.exports = function named() { return 1; };", {("named", None, "function_expression")}),
    ("module.exports = function () { return 1; };", {("module.exports", None, "function_expression")}),
    ("module.exports = () => 1;", {("module.exports", None, "arrow_function")}),
]


@pytest.mark.parametrize("source,expected", EXPORT_ASSIGNMENTS)
def test_export_assignments(source, expected):
    assert functions(parse(source)) == expected


IIFES = [
    "(function () { function a() { return 1; } })();",
    "(function () { function a() { return 1; } }());",
    "(function () { function a() { return 1; } }).call(this);",
    "(function () { function a() { return 1; } }).apply(this, []);",
    "!function () { function a() { return 1; } }();",
    "void function () { function a() { return 1; } }();",
    "(() => { function a() { return 1; } })();",
    "(async () => { function a() { return 1; } })();",
    "(function () { function a() { return 1; } })(window);",
]


@pytest.mark.parametrize("source", IIFES)
def test_iife_bodies_are_module_scopes(source):
    result = parse(source)

    assert functions(result) == {("a", None, None)}
    assert not result.globals


def test_an_iife_is_not_a_symbol_itself():
    assert names(parse("(function () { var x = 1; })();")) == set()


def test_umd_wrapper_and_factory_are_both_module_scopes():
    source = (
        "(function (root, factory) {\n"
        "  function register() { return 1; }\n"
        "  root.lib = factory();\n"
        "}(this, function () {\n"
        "  function inner() { return 2; }\n"
        "  return { inner: inner };\n"
        "}));\n"
    )

    assert names(parse(source)) == {"register", "inner"}


def test_umd_with_an_arrow_factory_argument():
    source = "(function (f) { f(); })(() => { function inner() { return 2; } });"

    assert names(parse(source)) == {"inner"}


REVEALING = [
    "const M = (function () { function a() { return 1; } return { a: a }; })();",
    "module.exports = (function () { function a() { return 1; } return { a: a }; })();",
    "root.M = (function () { function a() { return 1; } return { a: a }; })();",
]


@pytest.mark.parametrize("source", REVEALING)
def test_revealing_module_body_is_a_scope(source):
    assert "a" in names(parse(source))


def test_a_revealing_module_binding_stays_a_global():
    result = parse("const M = (function () { return 1; })();")

    assert [g.name for g in result.globals] == ["M"]
    assert not result.functions


# --- one nested level, only inside an IIFE / UMD scope ---------------------------------------------------------

NESTED = (
    "(function () {\n"
    "  function initReport() {\n"
    "    function renderHeader() { return 1; }\n"
    "    const renderBody = () => 2;\n"
    "    const renderFoot = function () { return 3; };\n"
    "    function deeper() { function tooDeep() { return 4; } }\n"
    "    items.forEach(function () { return 5; });\n"
    "  }\n"
    "  const second = () => { const inside = () => 1; };\n"
    "})();\n"
)


def test_one_nested_level_inside_an_iife_with_the_enclosing_function_as_parent():
    result = parse(NESTED)

    assert functions(result) == {
        ("initReport", None, None), ("renderHeader", "initReport", None),
        ("renderBody", "initReport", "arrow_function"), ("renderFoot", "initReport", "function_expression"),
        ("deeper", "initReport", None),
        ("second", None, "arrow_function"), ("inside", "second", "arrow_function"),
    }


def test_ordinary_modules_keep_nested_functions_out_of_the_index():
    result = parse("function outer() {\n  function inner() { return 1; }\n  const arrow = () => 2;\n}\n")

    assert functions(result) == {("outer", None, None)}


def test_an_iife_inside_a_plain_function_body_is_not_a_module_scope():
    result = parse("function outer() {\n  (function () { function hidden() { return 1; } })();\n}\n")

    assert names(result) == {"outer"}


# --- negative table --------------------------------------------------------------------------------------------

NEGATIVE = [
    "items.forEach(function () { return 1; });",
    "X.prototype.m = function () { return 1; };",
    "function* gen() { yield 1; }",
    "const g = function* () { yield 1; };",
    "class C { field = () => 1; }",
    "module.exports = factory();",
    "export default function () { return 1; }",
    "define(['dep'], function (dep) { return dep; });",
    "const o = { p: 5, q: { x() { return 1; } } };",
    "a.b.c = function () { return 1; };",
    "exports.a = exports.b = function () { return 1; };",
    "obj['k'] = function () { return 1; };",
    "const { a } = { a() { return 1; } };",
]


@pytest.mark.parametrize("source", NEGATIVE)
def test_shapes_outside_the_closed_list_are_not_symbols(source):
    result = parse(source)

    assert not [f for f in result.functions if f.name not in ("C",)], result.functions
    assert not objects(result)


def test_an_object_with_no_function_member_stays_a_global():
    result = parse("const o = { p: 5, q: { x() { return 1; } } };")

    assert [g.name for g in result.globals] == ["o"]
    assert not result.classes


def test_nested_object_member_q_is_skipped_but_method_m_is_kept():
    assert objects(parse("const o = { m() { return 1; }, q: { x() { return 2; } } };")) == {"o": ["m"]}


# --- de-duplication ---------------------------------------------------------------------------------------------

def test_the_same_name_twice_in_one_scope_is_one_symbol():
    result = parse("const a = function () { return 1; };\nconst a = function () { return 2; };\n")

    assert [f.name for f in result.functions] == ["a"]
    assert result.functions[0].line_start == 1  # first wins


def test_the_same_name_across_scopes_is_one_symbol():
    result = parse("(function () { var a = function () { return 1; }; })();\n(function () { var a = function () { return 2; }; })();\n")

    assert [f.name for f in result.functions] == ["a"]


def test_duplicate_object_names_and_members_are_one_symbol_each():
    result = parse("const o = { m() {}, m() {} };\nconst o = { n() {} };\n")

    assert objects(result) == {"o": ["m"]}


def test_a_new_path_symbol_does_not_duplicate_an_existing_declaration():
    result = parse("function a() { return 1; }\nconst a = function () { return 2; };\n")

    assert [f.name for f in result.functions] == ["a"]


def test_existing_duplicate_top_level_declarations_are_untouched():
    result = parse("function a() { return 1; }\nfunction a() { return 2; }\n")

    assert [f.name for f in result.functions] == ["a", "a"]


# --- bounds (A2) ------------------------------------------------------------------------------------------------

def test_the_caps_are_pinned_constants():
    assert (_js_scopes.MAX_SCOPE_DEPTH, _js_scopes.MAX_SCOPE_NODES, _js_scopes.MAX_OBJECT_MEMBERS) == (4, 100_000, 1_000)
    assert (_js_scopes.MAX_MODULE_SYMBOLS, _js_scopes.MAX_UNWRAP, _js_scopes.MAX_NAME_LENGTH) == (10_000, 8, 256)


def test_iife_nesting_stops_at_the_depth_cap():
    depth = _js_scopes.MAX_SCOPE_DEPTH
    source = "".join("(function () { function f%d() { return 1; }\n" % i for i in range(depth + 2)) + "})();" * (depth + 2)

    assert names(parse(source)) == {f"f{i}" for i in range(depth)}


def test_many_sibling_iifes_stop_at_the_node_budget_with_a_result(monkeypatch):
    source = "".join(f"(function () {{ function f{i}() {{}} }})();\n" for i in range(5))

    # Five sibling statements and their bodies cost ten nodes before any body statement is visited.
    # Empty declarations add no extra node charge when the walker inspects them for nested symbols.
    monkeypatch.setattr(_js_scopes, "MAX_SCOPE_NODES", 12)
    result = parse(source)
    assert result.parse_error is None
    assert names(result) == {"f0", "f1"}

    monkeypatch.setattr(_js_scopes, "MAX_SCOPE_NODES", 13)
    result = parse(source)
    assert result.parse_error is None
    assert names(result) == {"f0", "f1", "f2"}


def test_wide_sibling_iife_traversal_stays_bounded():
    # Preserve the large queue of sibling bodies with the normal production caps.
    source = "".join("(function () { function f%d() { return 1; } })();\n" % i for i in range(40_000))
    started = time.monotonic()

    result = parse(source)

    assert 0 < len(result.functions) < 40_000
    assert result.parse_error is None
    assert time.monotonic() - started < 10


def test_a_100k_statement_file_stops_adding_module_symbols_but_keeps_top_level_ones():
    source = "function head() {}\n" + "var x = 1;\n" * 100_500 + "const late = function () { return 1; };\nfunction tail() {}\n"
    started = time.monotonic()

    result = parse(source)

    assert {"head", "tail"} <= names(result)
    assert "late" not in names(result)  # past MAX_SCOPE_NODES: no module-pattern symbols are added
    assert time.monotonic() - started < 10


def test_an_object_with_thousands_of_members_yields_at_most_the_member_cap():
    source = "const o = {" + ",".join("m%d() { return 1; }" % i for i in range(5_000)) + "};"
    started = time.monotonic()

    result = parse(source)

    assert len(objects(result)["o"]) == _js_scopes.MAX_OBJECT_MEMBERS
    assert time.monotonic() - started < 10


def test_symbols_per_file_are_capped():
    source = "".join("const f%d = function () { return 1; };\n" % i for i in range(_js_scopes.MAX_MODULE_SYMBOLS + 500))

    assert len(parse(source).functions) == _js_scopes.MAX_MODULE_SYMBOLS


def test_deeply_wrapped_iifes_do_not_recurse():
    source = "(" * 10_000 + "function () { function a() { return 1; } }" + ")" * 10_000 + "();"
    started = time.monotonic()

    result = parse(source)

    assert isinstance(result.functions, list)  # no RecursionError, whether or not the file parses cleanly
    assert time.monotonic() - started < 10  # P30-7: a bounded peel, not a deep walk


def test_ten_thousand_nested_bang_iifes_do_not_recurse():
    source = "!function () {" * 10_000 + "}();" * 10_000
    started = time.monotonic()

    assert isinstance(parse(source).functions, list)
    assert time.monotonic() - started < 10  # P30-7


def test_over_long_names_are_skipped():
    long_name = "a" * (_js_scopes.MAX_NAME_LENGTH + 1)
    result = parse(f"const {long_name} = function () {{ return 1; }};\nconst ok = function () {{ return 2; }};\n")

    assert names(result) == {"ok"}


# --- partial parse ----------------------------------------------------------------------------------------------

def test_a_syntax_error_inside_an_iife_keeps_the_symbols_outside_it():
    source = "function before() { return 1; }\n(function () { function broken( { }\n})();\nconst after = function () { return 2; };\n"

    result = parse(source)

    assert result.parse_error
    assert {"before", "after"} <= names(result)


def test_a_syntax_error_inside_an_object_literal_does_not_crash():
    source = "const o = { m() { return 1; }, n( };\nconst other = function () { return 2; };\n"

    result = parse(source)

    assert result.parse_error
    assert "other" in names(result)


# --- routing ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["m.js", "m.cjs", "m.mjs", "m.ts", "m.mts"])
def test_the_same_shapes_parse_in_every_script_extension(path):
    result = parse("(function () { function a() { return 1; } })();\nmodule.exports = { m() { return 1; } };\n", path)

    assert names(result) == {"a"} and objects(result) == {"module.exports": ["m"]}


def test_a_tsx_component_file_is_unchanged():
    result = parse("export function App() { return <div />; }\nexport const B = () => <b />;\n", "App.tsx")

    assert functions(result) == {("App", None, None), ("B", None, "arrow_function")}
