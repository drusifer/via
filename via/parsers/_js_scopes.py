"""
Module-pattern scope walker shared by the JS parser and the body-range analyzer (Sprint 30, ADR-30-1).

TLDR:
    Pure functions over a tree-sitter AST (no DB, no I/O, no recursion on tree depth). `iter_scope_symbols`
    yields every statement of every *module scope* (the program, and the body of each IIFE, UMD wrapper or
    factory and revealing-module IIFE) together with the NEW symbols that statement defines: function
    expressions assigned to a variable, object literals with function members, `exports.x = ...` /
    `module.exports = ...` assignments, and one nested level of functions inside an IIFE/UMD module. Both
    `javascript_parser` and `js_body_ranges` call it, so the keys the parser indexes and the keys the coverage
    linker looks up come from one definition and cannot drift.

    Everything is bounded (module constants below): scope depth, statements/members inspected per file,
    members per object, symbols per file, wrapper nodes peeled while recognising an IIFE, and name length.
    When a cap is reached the walker simply stops adding module-pattern symbols; it never raises.

Author: Drew Gutstein
------------------------------------------------------------------------------

License: GPL-3.0
"""

from collections import deque
from dataclasses import dataclass
from typing import Any, Iterator, List, NamedTuple, Optional, Tuple

MAX_SCOPE_DEPTH = 4  # IIFE inside IIFE inside ...
MAX_SCOPE_NODES = 100_000  # statements and members inspected per file
MAX_OBJECT_MEMBERS = 1_000  # members considered per object literal (and arguments per IIFE call)
MAX_MODULE_SYMBOLS = 10_000  # module-pattern symbols per file
MAX_UNWRAP = 8  # parentheses, `!`/`void`/`+`/`-`/`~` and `.call`/`.apply` peeled while recognising an IIFE
MAX_NAME_LENGTH = 256  # longer identifiers are skipped, never stored

FUNCTION_VALUES = frozenset({'function_expression', 'arrow_function'})
_VAR_DECLARATIONS = frozenset({'lexical_declaration', 'variable_declaration'})
_PEELED_OPERATORS = frozenset({'!', 'void', '+', '-', '~'})
_CALL_METHODS = frozenset({'call', 'apply'})


@dataclass(frozen=True)
class Member:
    """One function member of an object literal."""

    name: str
    node: Any  # the `method_definition` or `pair`, for the span
    function_node: Any  # the function-like node, for the body range


@dataclass(frozen=True)
class Descriptor:
    """A symbol the module-pattern rules add. `kind` is `function` or `object` (stored as a `class`)."""

    kind: str
    name: str
    parent: Optional[str]
    subtype: Optional[str]
    node: Any  # the declaration/statement whose span is the symbol's span
    function_node: Any = None  # functions: the function-like node (body range)
    members: Tuple[Member, ...] = ()  # objects: the function members


class ScopedStatement(NamedTuple):
    """A statement of a module scope."""

    node: Any
    in_module_pattern: bool  # inside an IIFE/UMD/revealing-module body (not the program scope)
    is_program: bool


class _Budget:
    """Per-file work and symbol counters."""

    def __init__(self) -> None:
        self.nodes = MAX_SCOPE_NODES
        self.symbols = MAX_MODULE_SYMBOLS

    @property
    def exhausted(self) -> bool:
        return self.nodes <= 0 or self.symbols <= 0

    def spend(self, count: int = 1) -> bool:
        """Charge *count* inspected nodes; False once the file budget is gone."""
        self.nodes -= count
        return self.nodes > 0

    def take_symbols(self, count: int) -> bool:
        if self.symbols < count:
            self.symbols = 0
            return False
        self.symbols -= count
        return True


def _name(node, content: bytes) -> Optional[str]:
    """Bounded identifier text, or None when the node is missing, empty or too long."""
    if node is None or node.end_byte - node.start_byte > MAX_NAME_LENGTH:
        return None
    return content[node.start_byte:node.end_byte].decode('utf-8', errors='replace') or None


def _named_children(node, limit: int) -> Iterator[Any]:
    """Up to *limit* named children of *node*, in order, from one tree cursor (linear, lazy, bounded).

    Fetching a child by index can walk the siblings from the start on every call, which makes an index loop
    quadratic on a long list (P30-1), and `named_children` materializes the whole list. This visits each
    sibling once and stops at *limit* named children or `2 * limit + 2` siblings (anonymous tokens such as
    `,` sit between the named children of an argument list or object), whichever comes first.
    """
    if limit <= 0:
        return
    cursor = node.walk()
    if not cursor.goto_first_child():
        return
    yielded = visited = 0
    max_visits = 2 * limit + 2
    while True:
        child = cursor.node
        visited += 1
        if child.is_named:
            yield child
            yielded += 1
            if yielded >= limit:
                return
        if visited >= max_visits or not cursor.goto_next_sibling():
            return


def _first_named(node):
    for child in _named_children(node, MAX_OBJECT_MEMBERS):
        if child.type != 'comment':
            return child
    return None


def _peel(node):
    """Strip at most MAX_UNWRAP parentheses / unary wrappers; None when still wrapped after that."""
    for _ in range(MAX_UNWRAP + 1):
        if node is None:
            return None
        if node.type == 'parenthesized_expression':
            node = _first_named(node)
        elif node.type == 'unary_expression':
            operator = node.child_by_field_name('operator')
            if operator is None or operator.type not in _PEELED_OPERATORS:
                return node
            node = node.child_by_field_name('argument')
        else:
            return node
    return None


# --- scope discovery -----------------------------------------------------------------------------------------

def _iife_function(call, content: bytes):
    """The function-like node a call expression invokes immediately (`f()`, `f.call(x)`, `f.apply(x)`), or None."""
    function = _peel(call.child_by_field_name('function'))
    if function is not None and function.type == 'member_expression':
        if _name(function.child_by_field_name('property'), content) in _CALL_METHODS:
            function = _peel(function.child_by_field_name('object'))
    if function is None or function.type not in FUNCTION_VALUES:
        return None
    body = function.child_by_field_name('body')
    return function if body is not None and body.type == 'statement_block' else None


def _candidate_expressions(statement) -> List[Any]:
    """Expressions of a statement that may be an (immediately invoked) module wrapper."""
    node = statement
    if node.type == 'export_statement':
        value = node.child_by_field_name('value')
        node = value if value is not None else node.child_by_field_name('declaration')
        if node is None:
            return []
        if node.type not in _VAR_DECLARATIONS:
            return [node]
    if node.type == 'expression_statement':
        expression = _first_named(node)
        if expression is not None and expression.type == 'assignment_expression':
            return [expression.child_by_field_name('right')]
        return [expression]
    if node.type in _VAR_DECLARATIONS:
        values = []
        for declarator in _named_children(node, MAX_OBJECT_MEMBERS):
            if declarator.type == 'variable_declarator':
                values.append(declarator.child_by_field_name('value'))
        return values
    return []


def _scope_bodies(statement, content: bytes) -> List[Any]:
    """Statement-block bodies a statement turns into module scopes: an IIFE's body and, for UMD, its factory arguments."""
    bodies: List[Any] = []
    for expression in _candidate_expressions(statement):
        call = _peel(expression)
        if call is None or call.type != 'call_expression':
            continue
        function = _iife_function(call, content)
        if function is None:
            continue
        bodies.append(function.child_by_field_name('body'))
        arguments = call.child_by_field_name('arguments')
        for argument in _named_children(arguments, MAX_OBJECT_MEMBERS) if arguments is not None else ():
            body = argument.child_by_field_name('body') if argument.type in FUNCTION_VALUES else None
            if body is not None and body.type == 'statement_block':
                bodies.append(body)
    return bodies


def iter_module_scopes(root_node, content: bytes, budget: Optional[_Budget] = None) -> Iterator[ScopedStatement]:
    """Yield every statement of the program, then of each discovered module scope (breadth first, bounded).

    Program statements are always yielded (the caller's ordinary extraction must see all of them); statements of
    module-pattern scopes stop once the file budget is spent.
    """
    budget = budget or _Budget()
    pending = deque([(root_node.children, False, 0)])
    while pending:
        statements, in_pattern, depth = pending.popleft()
        for statement in statements:
            if in_pattern and budget.exhausted:
                break
            budget.spend()
            yield ScopedStatement(statement, in_pattern, not in_pattern)
            if depth < MAX_SCOPE_DEPTH and not budget.exhausted:
                for body in _scope_bodies(statement, content):
                    if not budget.spend():
                        break
                    pending.append((_named_children(body, MAX_SCOPE_NODES), True, depth + 1))


# --- symbol descriptions -------------------------------------------------------------------------------------

def _object_members(obj, content: bytes, budget: _Budget) -> Tuple[Member, ...]:
    """Function members of an object literal (methods, `k: function`, `k: () =>`), first name wins, bounded."""
    members: List[Member] = []
    seen = set()
    for member in _named_children(obj, MAX_OBJECT_MEMBERS):
        if not budget.spend():
            break
        if member.type == 'method_definition':
            key, function = member.child_by_field_name('name'), member
        elif member.type == 'pair':
            key, function = member.child_by_field_name('key'), member.child_by_field_name('value')
            if function is None or function.type not in FUNCTION_VALUES:
                continue
        else:
            continue
        if key is None or key.type != 'property_identifier':
            continue
        name = _name(key, content)
        if name is not None and name not in seen:
            seen.add(name)
            members.append(Member(name, member, function))
    return tuple(members)


def _has_function_member(obj, content: bytes) -> bool:
    for member in _named_children(obj, MAX_OBJECT_MEMBERS):
        if member.type == 'method_definition' and _name(member.child_by_field_name('name'), content):
            return True
        if member.type == 'pair':
            value = member.child_by_field_name('value')
            if value is not None and value.type in FUNCTION_VALUES and _name(member.child_by_field_name('key'), content):
                return True
    return False


def is_module_pattern_declarator(declarator, content: bytes) -> bool:
    """True when a `name = value` declarator is a new-path symbol (function expression, or object with function members).

    The parser uses it to stop recording such a declarator as a plain global.
    """
    name_node = declarator.child_by_field_name('name')
    value = declarator.child_by_field_name('value')
    if name_node is None or value is None or name_node.type != 'identifier' or _name(name_node, content) is None:
        return False
    return value.type == 'function_expression' or (value.type == 'object' and _has_function_member(value, content))


def _function_descriptor(name, parent, node, function_node) -> Descriptor:
    subtype = function_node.type if function_node.type in FUNCTION_VALUES else None
    return Descriptor('function', name, parent, subtype, node, function_node)


def _nested_declarator(declarator, outer: str, content: bytes, statement) -> Optional[Descriptor]:
    """`name = function/arrow` declarator of a nested statement as a descriptor; None for anything else (or a missing name)."""
    if declarator.type != 'variable_declarator':
        return None
    value = declarator.child_by_field_name('value')
    name_node = declarator.child_by_field_name('name')
    if value is None or value.type not in FUNCTION_VALUES or name_node is None or name_node.type != 'identifier':
        return None
    name = _name(name_node, content)
    return _function_descriptor(name, outer, statement, value) if name else None


def _nested(function_node, outer: str, content: bytes, budget: _Budget) -> List[Descriptor]:
    """One level of functions that are direct statements of a function symbol's block body (IIFE/UMD scopes only)."""
    body = function_node.child_by_field_name('body')
    found: List[Descriptor] = []
    if body is None or body.type != 'statement_block':
        return found
    for statement in _named_children(body, MAX_SCOPE_NODES):
        if not budget.spend():
            break
        if statement.type == 'function_declaration':
            name = _name(statement.child_by_field_name('name'), content)
            if name:
                found.append(Descriptor('function', name, outer, None, statement, statement))
        elif statement.type in _VAR_DECLARATIONS:
            for declarator in _named_children(statement, MAX_OBJECT_MEMBERS):
                descriptor = _nested_declarator(declarator, outer, content, statement)
                if descriptor is not None:
                    found.append(descriptor)
    return found


def _function_with_nested(name, node, function_node, in_pattern, content, budget, outer_is_new=True) -> List[Descriptor]:
    found = [_function_descriptor(name, None, node, function_node)] if outer_is_new else []
    if in_pattern:
        found.extend(_nested(function_node, name, content, budget))
    return found


def _object_descriptor(name, node, obj, content, budget) -> List[Descriptor]:
    members = _object_members(obj, content, budget)
    return [Descriptor('object', name, None, 'object_literal', node, members=members)] if members else []


def _describe_declaration(declaration, content: bytes, in_pattern: bool, budget: _Budget) -> List[Descriptor]:
    found: List[Descriptor] = []
    for declarator in _named_children(declaration, MAX_OBJECT_MEMBERS):
        if declarator.type != 'variable_declarator' or not budget.spend():
            continue
        name_node = declarator.child_by_field_name('name')
        value = declarator.child_by_field_name('value')
        if value is None or name_node is None or name_node.type != 'identifier':
            continue
        name = _name(name_node, content)
        if name is None:
            continue
        if value.type == 'function_expression':
            found.extend(_function_with_nested(name, declaration, value, in_pattern, content, budget))
        elif value.type == 'arrow_function':
            found.extend(_function_with_nested(name, declaration, value, in_pattern, content, budget, outer_is_new=False))
        elif value.type == 'object':
            found.extend(_object_descriptor(name, declaration, value, content, budget))
    return found


def _assignment_name(left, content: bytes) -> Optional[str]:
    """`exports.f`, `module.exports.f`, `root.f`, `this.f` -> `f`; `module.exports` -> `module.exports`; else None."""
    if left is None or left.type != 'member_expression':
        return None
    owner = left.child_by_field_name('object')
    prop = left.child_by_field_name('property')
    if owner is None or prop is None or prop.type != 'property_identifier':
        return None
    name = _name(prop, content)
    if owner.type in ('identifier', 'this'):
        return 'module.exports' if _name(owner, content) == 'module' and name == 'exports' else name
    if owner.type == 'member_expression':  # module.exports.f
        base = owner.child_by_field_name('object')
        base_prop = owner.child_by_field_name('property')
        if (
            base is not None and base_prop is not None
            and _name(base, content) == 'module' and _name(base_prop, content) == 'exports'
        ):
            return name
    return None


def _describe_assignment(statement, content: bytes, in_pattern: bool, budget: _Budget) -> List[Descriptor]:
    expression = _first_named(statement)
    if expression is None or expression.type != 'assignment_expression':
        return []
    left, right = expression.child_by_field_name('left'), expression.child_by_field_name('right')
    name = _assignment_name(left, content)
    if name is None or right is None:
        return []
    if right.type in FUNCTION_VALUES:
        if name == 'module.exports' and right.type == 'function_expression':
            name = _name(right.child_by_field_name('name'), content) or name
        return _function_with_nested(name, statement, right, in_pattern, content, budget)
    if right.type == 'object':
        return _object_descriptor(name, statement, right, content, budget)
    return []


def describe_module_pattern_symbols(statement, content: bytes, in_pattern: bool, budget: Optional[_Budget] = None) -> List[Descriptor]:
    """The new-path symbols one statement defines (a function expression, an object entity, an export assignment, nested level).

    Declarations the ordinary extractors already handle (`function f`, `const f = () => ...`, classes) are not
    repeated; only their nested level is described, and only when *in_pattern* (inside an IIFE/UMD scope).
    """
    budget = budget or _Budget()
    if budget.exhausted:
        return []
    target = statement
    if statement.type == 'export_statement':
        value = statement.child_by_field_name('value')
        if value is not None:
            found = _object_descriptor('default', statement, value, content, budget) if value.type == 'object' else []
            return _take(found, budget)
        target = statement.child_by_field_name('declaration')
        if target is None:
            return []
    if target.type in _VAR_DECLARATIONS:
        found = _describe_declaration(target, content, in_pattern, budget)
    elif target.type == 'function_declaration' and in_pattern:
        name = _name(target.child_by_field_name('name'), content)
        found = _nested(target, name, content, budget) if name else []
    elif target.type == 'expression_statement':
        found = _describe_assignment(target, content, in_pattern, budget)
    else:
        found = []
    return _take(found, budget)


def _take(found: List[Descriptor], budget: _Budget) -> List[Descriptor]:
    """Charge the symbol budget; cut the list where the per-file symbol cap is reached."""
    kept: List[Descriptor] = []
    for descriptor in found:
        if not budget.take_symbols(1 + len(descriptor.members)):
            break
        kept.append(descriptor)
    return kept


def iter_scope_symbols(root_node, content: bytes) -> Iterator[Tuple[ScopedStatement, List[Descriptor]]]:
    """Every statement of every module scope with the new-path symbols it defines (the one entry point both consumers use)."""
    budget = _Budget()
    for scoped in iter_module_scopes(root_node, content, budget):
        yield scoped, describe_module_pattern_symbols(scoped.node, content, scoped.in_module_pattern, budget)
