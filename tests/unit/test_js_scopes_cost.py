"""Sprint 30 fix 2 (P30-1, P30-2, P30-3, P30-7): the module-pattern walker is linear and keeps one identity per name.

P30-1: `_js_scopes` used to index children with `named_child(i)` inside loops (O(n^2) if the tree-sitter
node walks siblings from the start). The cost tests below run the hostile shapes Switch listed through
`parse` and `js_body_ranges` and bound the walker's own cost *relative to a bare tree-sitter parse of the
same bytes* (so a slow box does not flake) with a generous floor. A source-level guard pins that no index
access is left.

P30-2: two IIFEs that each declare `function init() {}` give one symbol and one body range (first wins).
"""

import inspect
import time

import pytest

from via.commands.js_body_ranges import js_body_ranges
from via.parsers import _js_scopes
from via.parsers.javascript_parser import JavaScriptParser

_PARSER = JavaScriptParser()

# Walker cost may be at most this many times a bare grammar parse of the same bytes, plus a floor for noise.
RELATIVE_BOUND = 6
FLOOR_SECONDS = 5.0


def _parse_seconds(source: str):
    content = source.encode()
    started = time.perf_counter()
    _PARSER.get_tree_sitter_parser("m.js").parse(content)
    return content, time.perf_counter() - started


def _assert_walker_is_linear(source: str, tmp_path):
    """`parse` and `js_body_ranges` each cost about one grammar parse, not a quadratic number of sibling steps."""
    content, bare = _parse_seconds(source)
    assert len(content) < 10 * 1024 * 1024  # inside the 10 MiB index limit
    limit = bare * RELATIVE_BOUND + FLOOR_SECONDS

    started = time.perf_counter()
    result = _PARSER.parse("m.js", content)
    parse_elapsed = time.perf_counter() - started
    assert result.parse_error is None
    assert parse_elapsed < limit

    path = tmp_path / "m.js"
    path.write_bytes(content)
    started = time.perf_counter()
    ranges = js_body_ranges(path, content)
    assert time.perf_counter() - started < limit
    return result, ranges


def test_no_index_access_is_left_in_the_walker():
    assert "named_child(" not in inspect.getsource(_js_scopes).replace("named_children", "")


def test_a_100k_statement_function_body_inside_an_iife_is_linear(tmp_path):
    source = "(function () { function big() {" + "x = 1;" * 100_000 + "} })();"

    result, ranges = _assert_walker_is_linear(source, tmp_path)

    assert {f.name for f in result.functions} == {"big"}
    assert ("big", "function", None) in ranges


def test_a_100k_statement_function_body_of_declarations_is_linear(tmp_path):
    """Same shape but every statement is a nested function-looking const, so the loop does real work per child."""
    source = "(function () { function big() {" + "var a = 1;" * 100_000 + "} })();"

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert {f.name for f in result.functions} == {"big"}


def test_iife_statements_with_a_thousand_arguments_each_are_linear(tmp_path):
    statement = "(function () {})(" + ",".join(["a"] * 1_000) + ");\n"
    source = statement * 600

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert isinstance(result.functions, list)


def test_iife_statements_with_a_thousand_function_arguments_each_are_linear(tmp_path):
    statement = "(function () {})(" + ",".join(["function(){}"] * 1_000) + ");\n"
    source = statement * 150

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert isinstance(result.functions, list)


def test_thousand_member_object_literals_repeated_are_linear(tmp_path):
    source = "".join("const o%d = {%s};\n" % (n, ",".join("k%d: 1" % i for i in range(1_000))) for n in range(300))

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert result.classes == []  # no function members: no object entities


def test_thousand_method_object_literals_repeated_are_linear(tmp_path):
    source = "".join("const o%d = {%s};\n" % (n, ",".join("m%d() {}" % i for i in range(1_000))) for n in range(8))  # 8 x 1,001 symbols, under the 10,000 symbol cap

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert len(result.classes) == 8
    assert all(len(c.methods) == _js_scopes.MAX_OBJECT_MEMBERS for c in result.classes)


def test_a_declaration_with_thousands_of_declarators_is_bounded(tmp_path):
    source = "(function () { var " + ",".join("v%d = function () {}" % i for i in range(5_000)) + "; })();"

    result, _ = _assert_walker_is_linear(source, tmp_path)

    assert isinstance(result.functions, list)


# --- the bounded child iterator ------------------------------------------------------------------------------------

def _root(source: str):
    return _PARSER.get_tree_sitter_parser("m.js").parse(source.encode()).root_node


def test_the_child_iterator_yields_named_children_in_order_up_to_the_cap():
    obj = _root("o = {a: 1, b: 2, c: 3, d: 4};").children[0].children[0].child_by_field_name("right")

    assert [c.type for c in _js_scopes._named_children(obj, 3)] == ["pair"] * 3
    assert len(list(_js_scopes._named_children(obj, 100))) == 4
    assert list(_js_scopes._named_children(obj, 0)) == []


def test_the_child_iterator_matches_named_children_for_every_node_of_a_sample():
    root = _root("(function (a, b) { var x = {p: 1, q() {}}; /* c */ return [1, 2]; })(1, 2);")
    nodes, stack = [], [root]
    while stack:
        nodes.append(stack.pop())
        stack.extend(nodes[-1].children)

    assert len(nodes) > 10  # the sample really has nested nodes
    assert [[c.id for c in _js_scopes._named_children(n, 1_000)] for n in nodes] == [
        [c.id for c in n.named_children] for n in nodes]


def test_the_child_iterator_stops_at_the_cap():
    root = _root("x = [" + ",".join("1" for _ in range(50)) + "];")
    array = root.children[0].children[0].child_by_field_name("right")

    assert len(list(_js_scopes._named_children(array, 10))) == 10


# --- P30-2: one identity per name inside module scopes ---------------------------------------------------------

TWO_IIFES = (
    "(function () {\n"
    "  function init() {\n"
    "    return 1;\n"
    "  }\n"
    "})();\n"
    "var unrelated = 2;\n"
    "(function () {\n"
    "  function init() {\n"
    "    return 2;\n"
    "  }\n"
    "})();\n"
)


def test_two_iifes_declaring_the_same_function_give_one_symbol(tmp_path):
    result = _PARSER.parse("m.js", TWO_IIFES.encode())

    inits = [f for f in result.functions if f.name == "init"]
    assert len(inits) == 1
    assert inits[0].line_start == 2  # the first one wins


def test_two_iifes_declaring_the_same_function_keep_the_first_body_range(tmp_path):
    path = tmp_path / "m.js"
    path.write_text(TWO_IIFES)

    assert js_body_ranges(path)[("init", "function", None)] == (3, 3)  # not merged with lines 8-9


def test_duplicate_scope_arrow_consts_are_first_wins(tmp_path):
    source = "(function(){ const f = () => {\n return 1;\n}; })();\n(function(){ const f = () => {\n return 2;\n}; })();\n"
    path = tmp_path / "m.js"
    path.write_text(source)

    assert [f.line_start for f in _PARSER.parse(str(path), source.encode()).functions if f.name == "f"] == [1]
    assert js_body_ranges(path)[("f", "function", None)] == (2, 2)


def test_duplicate_scope_classes_are_first_wins(tmp_path):
    source = (
        "(function(){ class K {\n m() {\n return 1;\n }\n } })();\n"
        "(function(){ class K {\n m() {\n return 2;\n }\n } })();\n"
    )
    path = tmp_path / "m.js"
    path.write_text(source)

    assert len([c for c in _PARSER.parse(str(path), source.encode()).classes if c.name == "K"]) == 1
    assert js_body_ranges(path)[("m", "method", "K")] == (3, 3)


def test_a_top_level_function_claims_the_name_before_an_iife_declaration(tmp_path):
    source = "function init() {\n return 0;\n}\n(function(){ function init() {\n return 1;\n } })();\n"
    path = tmp_path / "m.js"
    path.write_text(source)

    assert len([f for f in _PARSER.parse(str(path), source.encode()).functions if f.name == "init"]) == 1
    assert js_body_ranges(path)[("init", "function", None)] == (2, 2)


def test_duplicate_top_level_functions_are_unchanged():
    result = _PARSER.parse("m.js", b"function a() {}\nfunction a() {}\n")

    assert [f.name for f in result.functions] == ["a", "a"]  # pre-existing behaviour, not part of this fix


def test_ten_thousand_duplicate_scope_functions_give_one_row():
    source = "(function () {" + "function init() {}" * 5_000 + "})();"

    result = _PARSER.parse("m.js", source.encode())

    assert len([f for f in result.functions if f.name == "init"]) == 1


# --- P30-3: an error-recovered declarator must not raise -------------------------------------------------------

@pytest.mark.parametrize(
    "source",
    [
        "(function () { function outer() { var = function () {}; var ; let = 5; const x = ; } })();",
        "(function () { function outer() { var [a, b] = function () {}; var {c} = () => 1; } })();",
        "(function () { function outer() { var 1 = function () {}; } })();",
    ],
)
def test_error_recovered_declarators_inside_a_nested_scope_do_not_raise(tmp_path, source):
    path = tmp_path / "m.js"
    path.write_text(source)

    assert isinstance(_PARSER.parse(str(path), source.encode()).functions, list)
    assert isinstance(js_body_ranges(path), dict)


def test_a_nested_declarator_without_a_name_node_is_skipped():
    class Value:
        type = "function_expression"

    class Declarator:
        type = "variable_declarator"

        def child_by_field_name(self, field):
            return None if field == "name" else Value()

    assert _js_scopes._nested_declarator(Declarator(), "outer", b"", object()) is None
