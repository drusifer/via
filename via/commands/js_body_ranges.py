"""Executable body ranges of JavaScript/TypeScript symbols (Sprint 29, Task 3.1, ADR-29-2).

TLDR:
    V8 reports a function's header line and closing brace as executed whenever
    the function is merely defined or entered, and samples header lines
    inconsistently, so a raw per-test line set would mark a never-called
    function covered. `js_body_ranges` maps `(name, symbol_type, parent)` to the
    `(first, last)` lines of the statements inside each symbol; the linker
    matches line sets against that range instead of the whole span.

    What is a symbol (exactly what `JavaScriptParser` indexes, pinned by
    `tests/unit/test_js_body_ranges.py`):
      * top-level `function name() {}`, also under `export` / `export default`;
      * module-level `const|let|var name = <arrow function>` (block body:
        the statements; expression body: from the line the arrow starts on to
        the end of the expression, however many lines, so a one-line arrow is
        its own line);
      * classes and their methods, getters, setters, constructors and statics.
    What is not: `const f = function () {}` (the parser records a global),
    generator functions, anonymous default exports, object-literal methods,
    class-field arrows, callbacks and nested functions, namespaces, and TS
    abstract classes (not indexed by the parser, so their ranges are never
    used). Lines inside a non-symbol belong to the enclosing symbol or to
    nothing, so the symbol safety net understates JS coverage by design. A
    symbol with no statement in its body (empty or directive-only) keeps its
    whole span, so its header and closing-brace lines count.
"""

from pathlib import Path
from typing import Dict

from via.parsers.javascript_parser import JavaScriptParser

from .source_roots import JS_SOURCE_SUFFIXES

MAX_SOURCE_BYTES = 5 * 1024 * 1024
RangeKey = tuple[str, str, str | None]
_ARROW_VALUES = frozenset({'arrow_function'})
_CLASS_DECLARATIONS = frozenset({'class_declaration', 'abstract_class_declaration'})
_parser = JavaScriptParser()

# What the safety net can and cannot see in JS, for the report to show next to JS coverage numbers (Task 4.3 owns the copy).
SAFETY_NET_NOTE = {
    'symbols': ['function', 'arrow function assigned at module level', 'class', 'method'],
    'not_symbols': [
        'callbacks', 'nested functions', 'class-field arrows', 'object-literal methods',
        'function expressions assigned to const', 'generator functions', 'module-level const values',
    ],
    'understated': True,
}


def _first_row(node) -> int:
    return node.start_point[0] + 1


def _last_row(node) -> int:
    return node.end_point[0] + 1


def _text(node, content: bytes) -> str:
    return content[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _function_body_range(node) -> tuple[int, int] | None:
    """Executable lines of one function-like node, or None when it has no executable body."""
    body = node.child_by_field_name('body')
    if body is None:
        return None
    if body.type != 'statement_block':
        # The arrow's own first line is credited too: V8 attributes a function that starts mid-line to that
        # line, so `const f = (a) =>` is how a multi-line expression body is seen as executed.
        return (_first_row(node), _last_row(body))
    statements = [child for child in body.named_children if child.type != 'comment']
    while (
        statements
        and statements[0].type == 'expression_statement'
        and statements[0].named_children
        and statements[0].named_children[0].type == 'string'
    ):
        statements.pop(0)  # directive prologue
    if not statements:
        return None
    return (_first_row(statements[0]), _last_row(statements[-1]))


def _record(ranges: Dict[RangeKey, tuple[int, int]], key: RangeKey, span: tuple[int, int] | None) -> None:
    if span is None:
        return
    start, end = ranges.get(key, span)
    ranges[key] = (min(start, span[0]), max(end, span[1]))


def _class_ranges(node, content: bytes, ranges) -> None:
    name_node = node.child_by_field_name('name')
    body = node.child_by_field_name('body')
    if name_node is None or body is None:
        return
    class_name = _text(name_node, content)
    for member in body.named_children:
        method_name = member.child_by_field_name('name') if member.type == 'method_definition' else None
        if method_name is not None:
            _record(ranges, (_text(method_name, content), 'method', class_name), _function_body_range(member))


def _declaration_ranges(node, content: bytes, ranges) -> None:
    kind = node.type
    if kind == 'function_declaration':
        name_node = node.child_by_field_name('name')
        if name_node is not None:
            _record(ranges, (_text(name_node, content), 'function', None), _function_body_range(node))
    elif kind in _CLASS_DECLARATIONS:
        _class_ranges(node, content, ranges)
    elif kind in ('lexical_declaration', 'variable_declaration'):
        for declarator in node.named_children:
            name_node = declarator.child_by_field_name('name') if declarator.type == 'variable_declarator' else None
            value = declarator.child_by_field_name('value') if name_node is not None else None
            if value is not None and value.type in _ARROW_VALUES:
                _record(ranges, (_text(name_node, content), 'function', None), _function_body_range(value))


def js_body_ranges(abs_path: Path, content: bytes | None = None) -> Dict[RangeKey, tuple[int, int]]:
    """Map JS/TS `(name, symbol_type, parent)` -> executable body `(start, end)` lines; see the module docstring.

    *content* is the already-read (and size-checked) file; without it the file is read here.
    """
    if abs_path.suffix.lower() not in JS_SOURCE_SUFFIXES:
        return {}
    try:
        if content is None:
            if abs_path.stat().st_size > MAX_SOURCE_BYTES:
                return {}
            content = abs_path.read_bytes()
        tree = _parser.get_tree_sitter_parser(str(abs_path)).parse(content)
    except (OSError, ImportError, ValueError):
        return {}
    ranges: Dict[RangeKey, tuple[int, int]] = {}
    for node in tree.root_node.children:
        for declaration in node.children if node.type == 'export_statement' else (node,):
            _declaration_ranges(declaration, content, ranges)
    return ranges
