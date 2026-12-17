"""Executable body ranges of JavaScript/TypeScript symbols (Sprint 29, Task 3.1, ADR-29-2; Sprint 30, ADR-30-1).

TLDR:
    V8 reports a function's header line and closing brace as executed whenever
    the function is merely defined or entered, and samples header lines
    inconsistently, so a raw per-test line set would mark a never-called
    function covered. `js_body_ranges` maps `(name, symbol_type, parent)` to the
    `(first, last)` lines of the statements inside each symbol; the linker
    matches line sets against that range instead of the whole span.

    What is a symbol (exactly what `JavaScriptParser` indexes, pinned by
    `tests/unit/test_js_body_ranges.py` and `test_js_module_pattern_linking.py`):
      * top-level `function name() {}`, also under `export` / `export default`;
      * module-level `const|let|var name = <arrow function>` (block body:
        the statements; expression body: from the line the arrow starts on to
        the end of the expression, however many lines, so a one-line arrow is
        its own line);
      * classes and their methods, getters, setters, constructors and statics;
      * module patterns (`via/parsers/_js_scopes.py`, one shared walker): in the
        program and in the body of an IIFE, UMD wrapper/factory or revealing
        module, `const f = function () {}`, object literals with function
        members (the object is a `class`-typed entity, its members are methods),
        `exports.f = ...` / `module.exports = ...` assignments; and, inside an
        IIFE/UMD module only, one level of functions nested in a function symbol
        (`parent` is the enclosing function).
    What is not: generator functions, anonymous default exports, class-field
    arrows, callbacks, functions nested deeper than one level or outside an
    IIFE/UMD module, `X.prototype.m = function`, AMD `define()`, namespaces, and
    TS abstract classes (not indexed by the parser, so their ranges are never
    used). Lines inside a non-symbol belong to the enclosing symbol or to
    nothing, so the symbol safety net understates JS coverage by design. A
    symbol with no statement in its body (empty or directive-only) keeps its
    whole span, so its header and closing-brace lines count.
"""

from pathlib import Path
from typing import Dict

from via.parsers._js_scopes import Descriptor, iter_scope_symbols
from via.parsers.javascript_parser import JavaScriptParser

from .source_roots import JS_SOURCE_SUFFIXES

MAX_SOURCE_BYTES = 5 * 1024 * 1024
RangeKey = tuple[str, str, str | None]
_ARROW_VALUES = frozenset({'arrow_function'})
_CLASS_DECLARATIONS = frozenset({'class_declaration', 'abstract_class_declaration'})
_parser = JavaScriptParser()

# What the safety net can and cannot see in JS, for the report to show next to JS coverage numbers (Task 4.3 owns the copy).
SAFETY_NET_NOTE = {
    'symbols': [
        'function', 'arrow function assigned at module level', 'function expression assigned to a const',
        'class', 'method', 'object-literal method', 'exports assignment (exports.x = / module.exports =)',
        'nested function (one level, inside an IIFE/UMD module)',
    ],
    'not_symbols': [
        'callbacks', 'functions nested deeper than one level or outside an IIFE/UMD module', 'class-field arrows',
        'generator functions', 'module-level const values', 'X.prototype.m = function', 'AMD define()',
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


def _claim(claimed: set, key: tuple, program: bool) -> bool:
    """Record *key* as taken. Inside a module scope a name is first-wins (P30-2): False when it was already taken.

    Program-scope declarations keep the pre-existing behaviour (duplicates merge into one widened range).
    """
    if not program and key in claimed:
        return False
    claimed.add(key)
    return True


def _function_declaration_ranges(node, content: bytes, ranges, claimed: set, program: bool) -> None:
    name_node = node.child_by_field_name('name')
    if name_node is not None and _claim(claimed, ('function', _text(name_node, content), None), program):
        _record(ranges, (_text(name_node, content), 'function', None), _function_body_range(node))


def _variable_declaration_ranges(node, content: bytes, ranges, claimed: set, program: bool) -> None:
    for declarator in node.named_children:
        name_node = declarator.child_by_field_name('name') if declarator.type == 'variable_declarator' else None
        value = declarator.child_by_field_name('value') if name_node is not None else None
        if value is None or value.type not in _ARROW_VALUES:
            continue
        if _claim(claimed, ('function', _text(name_node, content), None), program):
            _record(ranges, (_text(name_node, content), 'function', None), _function_body_range(value))


def _declaration_ranges(node, content: bytes, ranges, claimed: set, program: bool) -> None:
    """Ranges (and identity claims, mirroring the parser's first-wins ledger) of one ordinary declaration."""
    kind = node.type
    if kind == 'function_declaration':
        _function_declaration_ranges(node, content, ranges, claimed, program)
    elif kind in _CLASS_DECLARATIONS:
        name_node = node.child_by_field_name('name')
        taken = kind == 'class_declaration' and name_node is not None and not _claim(
            claimed, ('class', _text(name_node, content), None), program
        )
        if not taken:
            _class_ranges(node, content, ranges)
    elif program and kind in ('interface_declaration', 'enum_declaration'):
        name_node = node.child_by_field_name('name')
        if name_node is not None:
            claimed.add(('class', _text(name_node, content), None))
    elif kind in ('lexical_declaration', 'variable_declaration'):
        _variable_declaration_ranges(node, content, ranges, claimed, program)


def _descriptor_ranges(descriptor: Descriptor, ranges, claimed: set) -> None:
    """Ranges of one module-pattern symbol: the same identity rule as the parser (`(kind, name, parent)`, first wins)."""
    if descriptor.kind == 'function':
        if ('function', descriptor.name, descriptor.parent) not in claimed:
            claimed.add(('function', descriptor.name, descriptor.parent))
            _record(ranges, (descriptor.name, 'function', descriptor.parent), _function_body_range(descriptor.function_node))
        return
    if ('class', descriptor.name, None) in claimed:
        return
    claimed.add(('class', descriptor.name, None))
    for member in descriptor.members:
        _record(ranges, (member.name, 'method', descriptor.name), _function_body_range(member.function_node))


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
    claimed: set = set()
    for scoped, descriptors in iter_scope_symbols(tree.root_node, content):
        node = scoped.node
        for declaration in node.children if node.type == 'export_statement' and scoped.is_program else (node,):
            _declaration_ranges(declaration, content, ranges, claimed, scoped.is_program)
        for descriptor in descriptors:
            _descriptor_ranges(descriptor, ranges, claimed)
    return ranges
