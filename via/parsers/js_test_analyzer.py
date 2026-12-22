"""
JS/TS test-file assertion analyzer (Sprint 29 Task 5.2, ADR-29-3 / ADR-29-9).

TLDR:
    `analyze_test_file(path, source=None)` parses a Vitest/Jest-style test file with tree-sitter
    (grammar by file extension only, via `JavaScriptParser.get_tree_sitter_parser`) and returns
    `{(suite path, title template, occurrence): TestAstInfo(asserts, smells, detail,
    shared_helpers)}`: the JS analogue of `coverage_report._analyze_test_file_ast`. The rules are
    the ratified corpus in tests/fixtures/js_smells/README.md (`manifest.json` is the oracle).

    Pure function of (path, source): report-time only, no database, no index-time call, no regex
    scanning of source text (tree-sitter nodes only). Every tree walk is iterative with an
    explicit stack (C26), so a 10,000-deep file cannot raise RecursionError. A file with a
    syntax error yields no entries (the parse warning is reported by `via index`).
    `RuntimeIdResolver` / `resolve_runtime_id` (js_test_ids.py) map runner ids back to entries.

    Bounded work (Sprint 29 Task 5.4, SEC-P5-1/P5-2): a test file is untrusted input, so cost is
    capped by constants, never by file content (a cap hit means "no entry" or "not available"):

    - `MAX_FILE_BYTES` (2 MiB): a larger file yields `{}`. The file is opened with
      `O_NOFOLLOW | O_NONBLOCK`, must be a regular file (FIFO, device, directory: `OSError`), and
      at most the cap (plus one byte) is read.
    - `MAX_SCOPE_DEPTH` (256, the resolver's `MAX_SUITE_DEPTH`): a suite nested deeper is not
      entered, so a test below it gets no entry (it could never be matched to a runtime id anyway).
      This bounds every cost that scales with the scope chain (SEC-P5-5).
    - `MAX_PATH_ELEMENTS` (100,000): the sum of `suite depth + 1` over all keyed tests (path tuples
      are depth-sized); tests past the cap get no entry and the returned mapping is flagged
      `truncated` so the resolver never maps a dropped repeat onto the first occurrence.
    - Hook totals are computed once per scope (own hooks + the parent's cached totals).
    - `MAX_LABEL_DEPTH` (16) / `_LABEL_CHARS` (256): a `beforeAll`/`afterAll` label names its suite
      path up to this depth and length, else `(suite #N)` (still unique per scope).
    - `MAX_LABEL_ELEMENTS` (100,000): file-wide budget for retained shared-hook label sets (each
      scope's set holds its ancestors' labels); once spent, scopes keep their parent's set as is.
    - `MAX_HELPER_HOPS` (64): a helper name is looked up through at most this many scopes, names no
      scope defines are not looked up at all, and every `(scope, name)` answer is memoised.
    - Failure snippets decode at most `_SNIPPET_BYTES` (1024) bytes of a node.
"""

from __future__ import annotations

import os
import stat
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import AbstractSet, Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple, Union

from via.core.safe_display import safe_display

from .javascript_parser import JavaScriptParser
from .js_test_ids import MAX_SUITE_DEPTH, RuntimeIdResolver, resolve_runtime_id

__all__ = [
    'MAX_FILE_BYTES',
    'MAX_HELPER_HOPS',
    'MAX_LABEL_DEPTH',
    'MAX_LABEL_ELEMENTS',
    'MAX_PATH_ELEMENTS',
    'MAX_SCOPE_DEPTH',
    'QUERIED_NODE_TYPES',
    'RuntimeIdResolver',
    'TestAstInfo',
    'analyze_test_file',
    'resolve_runtime_id',
]

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_PATH_ELEMENTS = 100_000
MAX_SCOPE_DEPTH = MAX_SUITE_DEPTH  # a deeper suite path can never be matched by the resolver
MAX_LABEL_DEPTH = 16
MAX_LABEL_ELEMENTS = 100_000
MAX_HELPER_HOPS = 64
_LABEL_CHARS = 256
_LOOKUP_MEMO_LIMIT = 50_000
_DETAIL_LIMIT = 80
_SNIPPET_LIMIT = 60
_SNIPPET_BYTES = 1024  # a 60-character snippet never needs more source than this

# ---------------------------------------------------------------------------
# Node types (every name here must exist in the JS, TS and TSX grammars; ADR-29-9)
# ---------------------------------------------------------------------------

_FN_VALUE_TYPES = frozenset({'arrow_function', 'function_expression', 'generator_function'})
_FN_DECL_TYPES = frozenset({'function_declaration', 'generator_function_declaration'})
_IMPURE_TYPES = frozenset({
    'call_expression', 'new_expression', 'await_expression', 'update_expression',
    'assignment_expression', 'augmented_assignment_expression',
}) | _FN_VALUE_TYPES
_CONDITIONAL_TYPES = frozenset({'if_statement', 'switch_statement', 'while_statement', 'do_statement', 'for_statement'})
_LITERAL_TYPES = frozenset({'number', 'string', 'template_string', 'true', 'false', 'null', 'undefined'})
_OTHER_TYPES = frozenset({
    'arguments', 'array', 'catch_clause', 'comment', 'escape_sequence', 'expression_statement',
    'for_in_statement', 'identifier', 'member_expression', 'parenthesized_expression', 'program',
    'shorthand_property_identifier', 'spread_element', 'statement_block', 'string_fragment',
    'template_substitution', 'throw_statement', 'try_statement', 'variable_declarator',
})
QUERIED_NODE_TYPES = frozenset(
    _FN_VALUE_TYPES | _FN_DECL_TYPES | _IMPURE_TYPES | _CONDITIONAL_TYPES | _LITERAL_TYPES | _OTHER_TYPES
)

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

_SUITE_ROOTS = frozenset({'describe', 'suite'})
_TEST_ROOTS = frozenset({'it', 'test'})
_HOOKS = frozenset({'beforeEach', 'afterEach', 'beforeAll', 'afterAll'})
_SHARED_HOOKS = frozenset({'beforeAll', 'afterAll'})
_PLAIN_MODIFIERS = frozenset({'skip', 'only', 'todo', 'concurrent', 'sequential', 'fails', 'shuffle'})
_CALL_MODIFIERS = frozenset({'each', 'for', 'skipIf', 'runIf'})
_TABLE_MODIFIERS = frozenset({'each', 'for'})
_ITERATION_METHODS = frozenset({'forEach', 'map', 'some', 'every', 'filter', 'reduce', 'flatMap'})
_CHAI_WORDS = frozenset({
    'to', 'be', 'been', 'is', 'that', 'which', 'and', 'has', 'have', 'with', 'at', 'of',
    'same', 'but', 'does', 'still', 'also',
})
_MOCK_MATCHERS = frozenset({
    'toHaveBeenCalled', 'toHaveBeenCalledTimes', 'toHaveBeenCalledWith', 'toHaveBeenLastCalledWith',
    'toHaveBeenNthCalledWith', 'toHaveBeenCalledOnce', 'toHaveBeenCalledExactlyOnceWith',
    'toHaveReturned', 'toHaveReturnedTimes', 'toHaveReturnedWith', 'toHaveLastReturnedWith',
    'toHaveNthReturnedWith', 'toBeCalled', 'toBeCalledTimes', 'toBeCalledWith', 'lastCalledWith',
    'nthCalledWith', 'toReturn', 'toReturnTimes', 'toReturnWith', 'lastReturnedWith', 'nthReturnedWith',
})
_THROW_MATCHERS = frozenset({'toThrow', 'toThrowError'})
_EQUALITY_MATCHERS = frozenset({'toBe', 'toEqual', 'toStrictEqual'})
_ORDER_MATCHERS = frozenset({'toBeLessThanOrEqual', 'toBeGreaterThanOrEqual'})
_SELF_COMPARE_MATCHERS = _EQUALITY_MATCHERS | _ORDER_MATCHERS
_HELPER_PREFIXES = ('assert', 'expect', 'verify', 'check')
_ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '0': '\0'}


@dataclass
class TestAstInfo:
    """Analysis of one test: the 4-tuple the report consumes, plus lookup metadata."""

    __test__ = False  # not a pytest collection target despite the Test* name

    asserts: int
    smells: List[str] = field(default_factory=list)
    detail: str = ''
    shared_helpers: AbstractSet[str] = field(default_factory=frozenset)
    # True when the title came from an `.each`/`.for` table of number literals only (`%s` then means a number).
    numeric_title: bool = False
    body_lines: Optional[Tuple[int, int]] = None

    def as_tuple(self) -> Tuple[int, List[str], str, Set[str]]:
        return self.asserts, list(self.smells), self.detail, set(self.shared_helpers)


Key = Tuple[Tuple[str, ...], str, int]


class _Entries(Dict[Key, TestAstInfo]):
    """The analysis mapping; `truncated` is True when a cap dropped a test that has a key (SEC-P5-4)."""

    truncated = False


Entries = Dict[Key, TestAstInfo]


# ---------------------------------------------------------------------------
# Small node helpers (all non-recursive)
# ---------------------------------------------------------------------------

def _text(node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _snippet(node, src: bytes) -> str:
    """Whitespace-collapsed source text, at most 60 characters (the raw detail part)."""
    window = src[node.start_byte:min(node.end_byte, node.start_byte + _SNIPPET_BYTES)]
    return ' '.join(window.decode('utf-8', errors='replace').split())[:_SNIPPET_LIMIT]


def _args(call) -> List[Any]:
    """Named argument nodes of a call (comments dropped); a tagged template yields no arguments."""
    arguments = call.child_by_field_name('arguments')
    if arguments is None or arguments.type != 'arguments':
        return []
    return [c for c in arguments.named_children if c.type != 'comment']


def _decode_escape(raw: str) -> str:
    """Value of one JS escape sequence (`\\n`, `\\'`, `\\u0041`, `\\x41`, `\\u{1F600}`)."""
    body = raw[1:]
    if body in _ESCAPES:
        return _ESCAPES[body]
    try:
        if body[:1] == 'x' and len(body) == 3:
            return chr(int(body[1:], 16))
        if body[:2] == 'u{' and body.endswith('}'):
            return chr(int(body[2:-1], 16))
        if body[:1] == 'u' and len(body) == 5:
            return chr(int(body[1:], 16))
    except (ValueError, OverflowError):
        return body
    return body


def _static_string(node, src: bytes) -> Optional[str]:
    """Value of a string literal or a substitution-free template literal, else None."""
    if node.type not in ('string', 'template_string'):
        return None
    parts: List[str] = []
    for child in node.named_children:
        if child.type == 'string_fragment':
            parts.append(_text(child, src))
        elif child.type == 'escape_sequence':
            parts.append(_decode_escape(_text(child, src)))
        elif child.type == 'template_substitution':
            return None
    return ''.join(parts)


def _is_numeric_table(table, src: bytes) -> bool:
    """True for `.each([1, 2, 3])`: a flat array holding only number literals."""
    if table is None or table.type != 'arguments':
        return False
    items = [c for c in table.named_children if c.type != 'comment']
    if len(items) != 1 or items[0].type != 'array':
        return False
    elements = [c for c in items[0].named_children if c.type != 'comment']
    return bool(elements) and all(e.type == 'number' for e in elements)


def _identifier_name(node, src: bytes) -> Optional[str]:
    return _text(node, src) if node is not None and node.type == 'identifier' else None


def _is_nonempty_array(node) -> bool:
    return (
        node is not None
        and node.type == 'array'
        and any(c.type not in ('spread_element', 'comment') for c in node.named_children)
    )


def _structurally_equal(left, right) -> bool:
    """Same node types and leaf text everywhere (iterative; a 10,000-deep chain is fine)."""
    stack = [(left, right)]
    while stack:
        a, b = stack.pop()
        if a.type != b.type or a.child_count != b.child_count:
            return False
        if a.child_count == 0:
            if a.text != b.text:
                return False
            continue
        stack.extend(zip(a.children, b.children))
    return True


def _is_pure(root) -> bool:
    """No call, `new`, `await`, update or assignment anywhere inside *root* (calls never self-compare)."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _IMPURE_TYPES:
            return False
        stack.extend(node.named_children)
    return True


def _unwrap(node):
    while node is not None and node.type == 'parenthesized_expression' and node.named_child_count == 1:
        node = node.named_children[0]
    return node


def _literal_truthiness(node, src: bytes) -> Optional[bool]:
    """Truthiness of a literal node; None when *node* is not a literal (or not decidable)."""
    node = _unwrap(node)
    if node is None:
        return None
    kind = node.type
    if kind == 'true':
        return True
    if kind in ('false', 'null', 'undefined'):
        return False
    if kind in ('string', 'template_string'):
        value = _static_string(node, src)
        return None if value is None else bool(value)
    if kind == 'number':
        try:
            return float(_text(node, src).replace('_', '')) != 0
        except ValueError:
            return None  # hex/octal/bigint forms: undecidable here, stay silent
    return None


def _literal_kind(node) -> Optional[str]:
    node = _unwrap(node)
    return None if node is None or node.type not in _LITERAL_TYPES else node.type


# ---------------------------------------------------------------------------
# expect(...) chains
# ---------------------------------------------------------------------------

@dataclass
class _Chain:
    outer: Any  # outermost chain node (what the statement actually evaluates)
    root_call: Any  # the `expect(...)` / `expectTypeOf(...)` call
    kind: str  # 'expect' | 'soft' | 'poll' | 'typeof'
    props: List[str]  # property names, outermost first: props[0] is the matcher for a call-terminated chain
    spine: List[Any]  # chain nodes, outermost first

    @property
    def terminal_call(self) -> bool:
        return self.outer.type == 'call_expression' and bool(self.props)

    @property
    def matcher(self) -> str:
        return self.props[0] if self.props else ''

    @property
    def modifiers(self) -> List[str]:
        return self.props[1:] if self.terminal_call else self.props


def _root_kind(fn, src: bytes) -> Optional[str]:
    """Chain-root kind when *fn* is the callee of `expect(...)`, `expect.soft(...)`, `expectTypeOf(...)`."""
    if fn.type == 'identifier':
        name = _text(fn, src)
        if name == 'expect':
            return 'expect'
        if name == 'expectTypeOf':
            return 'typeof'
        return None
    if fn.type == 'member_expression':
        obj, prop = fn.child_by_field_name('object'), fn.child_by_field_name('property')
        if _identifier_name(obj, src) == 'expect' and prop is not None:
            return {'soft': 'soft', 'poll': 'poll'}.get(_text(prop, src))
    return None


def _expect_chain(node, src: bytes, dead: Set[int]) -> Optional[_Chain]:
    """Walk down `.prop` / `(...)` links from *node* to an `expect(...)` root, or None.

    *dead* holds ids of nodes already known not to lead to an `expect` root, so the
    inner links of a long non-expect member chain are not re-walked (linear, not quadratic).
    """
    props: List[str] = []
    spine: List[Any] = []
    current = node
    while True:
        if current.id in dead:
            break
        if current.type == 'call_expression':
            fn = current.child_by_field_name('function')
            if fn is None:
                break
            spine.append(current)
            kind = _root_kind(fn, src)
            if kind is not None:
                return _Chain(node, current, kind, props, spine)
            current = fn
        elif current.type == 'member_expression':
            prop, obj = current.child_by_field_name('property'), current.child_by_field_name('object')
            if prop is None or obj is None:
                break
            props.append(_text(prop, src))
            spine.append(current)
            current = obj
        else:
            break
    dead.update(link.id for link in spine)
    return None


def _is_tautology(chain: _Chain, src: bytes) -> bool:
    """README 3.2: trivially true, never for negated/resolves chains, never when a side has a call."""
    if chain.kind not in ('expect', 'soft') or chain.modifiers or not chain.terminal_call:
        return False
    root_args = _args(chain.root_call)
    if not root_args:
        return False
    matcher_args = _args(chain.outer)
    if chain.matcher in _SELF_COMPARE_MATCHERS and len(matcher_args) == 1:
        return _is_self_compare(chain.matcher, root_args[0], matcher_args[0], src)
    return not matcher_args and _is_trivial_literal_check(chain.matcher, root_args[0], src)


def _is_self_compare(matcher: str, actual, expected, src: bytes) -> bool:
    """`expect(E).toBe(E)` with call-free identical sides, or `expect(x.length).toBeGreaterThanOrEqual(0)`."""
    if _structurally_equal(actual, expected) and _is_pure(actual):
        return True
    return matcher == 'toBeGreaterThanOrEqual' and _is_zero_length_check(actual, expected, src)


def _is_trivial_literal_check(matcher: str, actual, src: bytes) -> bool:
    """`expect(<literal>).toBeTruthy()` and friends where the literal makes the check trivially pass."""
    if matcher == 'toBeTruthy':
        return _literal_truthiness(actual, src) is True
    if matcher == 'toBeFalsy':
        return _literal_truthiness(actual, src) is False
    kind = _literal_kind(actual)
    if matcher == 'toBeNull':
        return kind == 'null'
    if matcher == 'toBeUndefined':
        return kind == 'undefined'
    return matcher == 'toBeDefined' and kind not in (None, 'undefined')


def _is_zero_length_check(actual, expected, src: bytes) -> bool:
    """`expect(<chain>.length).toBeGreaterThanOrEqual(0)`."""
    actual, expected = _unwrap(actual), _unwrap(expected)
    if expected.type != 'number' or _text(expected, src) != '0':
        return False
    if actual.type != 'member_expression':
        return False
    prop = actual.child_by_field_name('property')
    return prop is not None and _text(prop, src) == 'length' and _is_pure(actual)


def _is_broad_raises(chain: _Chain, src: bytes) -> bool:
    """`toThrow(Error)` / `toThrowError(Error)`: the base class only, never negated."""
    if not chain.terminal_call or chain.matcher not in _THROW_MATCHERS or 'not' in chain.modifiers:
        return False
    matcher_args = _args(chain.outer)
    return len(matcher_args) == 1 and _identifier_name(matcher_args[0], src) == 'Error'


def _is_not_throw(chain: _Chain) -> bool:
    return (
        chain.terminal_call
        and chain.matcher in _THROW_MATCHERS
        and 'not' in chain.modifiers
        and not _args(chain.outer)
    )


# ---------------------------------------------------------------------------
# Body walk: one test / hook / helper body
# ---------------------------------------------------------------------------

class _Counts:
    """What one body contributes: assertion counts and in-body smells (code, detail) in walk order."""

    __slots__ = ('total', 'top', 'mock', 'not_throw', 'smells', 'no_matcher')

    def __init__(self) -> None:
        self.total = 0  # counted assertion call sites
        self.top = 0  # ... of which not inside if/loop/catch/uninvoked callback
        self.mock = 0
        self.not_throw = 0
        self.smells: List[Tuple[str, str]] = []
        self.no_matcher = False


HelperLookup = Callable[[str], Optional[bool]]  # name -> True (asserting helper) | False (helper, no assertion) | None


def _prefix_helper(name: str) -> bool:
    """`assertX`, `expect_x`, `verify`, `checkFoo`: an unresolved name that reads like an assertion helper."""
    for prefix in _HELPER_PREFIXES:
        if name.startswith(prefix):
            rest = name[len(prefix):]
            if not rest or rest[0].isupper() or rest[0] == '_':
                return True
    return False


class _Locals(NamedTuple):
    names: Set[str]  # function names bound inside the body
    refs: Counter  # identifier text -> occurrences (a function bound once and never referenced is never invoked)
    throws: List[int]  # sorted start bytes of every `throw` (answers "does this catch rethrow?" without rescanning)


def _scan_locals(root, src: bytes) -> _Locals:
    names: Set[str] = set()
    refs: Counter = Counter()
    throws: List[int] = []
    stack = [root]
    while stack:
        node = stack.pop()
        kind = node.type
        if kind in ('identifier', 'shorthand_property_identifier'):
            refs[_text(node, src)] += 1
        elif kind == 'variable_declarator':
            value = node.child_by_field_name('value')
            name = _identifier_name(node.child_by_field_name('name'), src)
            if name and value is not None and value.type in _FN_VALUE_TYPES:
                names.add(name)
        elif kind in _FN_DECL_TYPES:
            name = _identifier_name(node.child_by_field_name('name'), src)
            if name:
                names.add(name)
        elif kind == 'throw_statement':
            throws.append(node.start_byte)
        stack.extend(node.named_children)
    throws.sort()
    return _Locals(names, refs, throws)


def _has_throw(handler, throws: List[int]) -> bool:
    index = bisect_left(throws, handler.start_byte)
    return index < len(throws) and throws[index] < handler.end_byte


def _push(stack: List[Any], nodes: Iterable[Any], cond: bool, swallow: bool, stmt: bool = False) -> None:
    """Push *nodes* so they pop in source order."""
    for child in reversed(list(nodes)):
        stack.append((child, cond, swallow, stmt))


def _callee_root(fn, src: bytes) -> Optional[str]:
    """Leftmost identifier of `a`, `a.b`, `a.b.c` callees."""
    while fn is not None and fn.type == 'member_expression':
        fn = fn.child_by_field_name('object')
    return _identifier_name(fn, src)


class _BodyWalker:
    """Walk one test/hook/helper body with an explicit stack (no recursion, C26).

    Each frame is `(node, cond, swallow, stmt)`: *cond* = inside if/loop/catch/uninvoked callback,
    *swallow* = inside a `try` whose catch never rethrows, *stmt* = value discarded (statement position).
    Node-type behaviour lives in the `_on_*` methods, selected by `_DISPATCH`.
    """

    def __init__(self, root, src: bytes, helper_lookup: HelperLookup) -> None:
        self.src = src
        self.helper_lookup = helper_lookup
        self.counts = _Counts()
        self.local_names, self.refs, self.throws = _scan_locals(root, src)
        self.dead: Set[int] = set()
        self.stack: List[Any] = [(root, False, False, root.type != 'statement_block')]

    def run(self) -> _Counts:
        while self.stack:
            node, cond, swallow, stmt = self.stack.pop()
            getattr(self, _DISPATCH.get(node.type, '_on_other'))(node, cond, swallow, stmt)
        return self.counts

    # ---- recording ----------------------------------------------------------

    def _count(self, cond: bool) -> None:
        self.counts.total += 1
        if not cond:
            self.counts.top += 1

    def _record_plain(self, node, cond: bool, swallow: bool) -> None:
        """An assertion that is not an `expect` chain (`assert(...)`, guards, helpers)."""
        self._count(cond)
        if swallow:
            self.counts.smells.append(('swallowed-assert', _snippet(node, self.src)))

    def _record_chain(self, node, chain: _Chain, cond: bool, swallow: bool) -> None:
        self._count(cond)
        if chain.terminal_call and chain.matcher in _MOCK_MATCHERS:
            self.counts.mock += 1
        if _is_not_throw(chain):
            self.counts.not_throw += 1
        snippet = _snippet(node, self.src)
        if _is_tautology(chain, self.src):
            self.counts.smells.append(('tautology', snippet))
        if _is_broad_raises(chain, self.src):
            self.counts.smells.append(('broad-raises', snippet))
        if swallow:
            self.counts.smells.append(('swallowed-assert', snippet))

    # ---- expect chains and calls --------------------------------------------

    def _try_chain(self, node, cond: bool, swallow: bool, stmt: bool) -> bool:
        """Handle *node* as an `expect(...)` chain; False when it is not one."""
        chain = _expect_chain(node, self.src, self.dead)
        if chain is None:
            return False
        if chain.terminal_call or any(p in _CHAI_WORDS for p in chain.props):
            self._record_chain(node, chain, cond, swallow)
        elif stmt:
            self.counts.no_matcher = True
            self.counts.smells.append(('no-matcher', _snippet(node, self.src)))
        for link in chain.spine:
            if link.type == 'call_expression':
                self._push_arguments(link, cond, swallow)
        return True

    def _push_arguments(self, call, cond: bool, swallow: bool) -> None:
        arguments = call.child_by_field_name('arguments')
        if arguments is not None:
            self.stack.append((arguments, cond, swallow, False))

    def _on_member(self, node, cond, swallow, stmt) -> None:
        if not self._try_chain(node, cond, swallow, stmt):
            self._on_other(node, cond, swallow, stmt)

    def _on_call(self, node, cond, swallow, stmt) -> None:
        if self._try_chain(node, cond, swallow, stmt):
            return
        fn = node.child_by_field_name('function')
        if fn is None:
            return
        if fn.type == 'member_expression' and self._on_member_call(node, fn, cond, swallow):
            return
        if fn.type == 'identifier':
            self._on_named_call(node, _text(fn, self.src), cond, swallow)
        _push(self.stack, node.named_children, cond, swallow)

    def _on_member_call(self, node, fn, cond: bool, swallow: bool) -> bool:
        """`expect.assertions(n)`, `assert.x(...)`, `xs.forEach(cb)`; True when the call was fully handled."""
        obj, prop = fn.child_by_field_name('object'), fn.child_by_field_name('property')
        prop_name = _text(prop, self.src) if prop is not None else ''
        is_guard = _identifier_name(obj, self.src) == 'expect' and prop_name in ('assertions', 'hasAssertions')
        if is_guard or _callee_root(fn, self.src) == 'assert':
            self._record_plain(node, cond, swallow)
            self._push_arguments(node, cond, swallow)
            return True
        if prop_name in _ITERATION_METHODS:
            self._push_iteration(node, fn, obj, cond, swallow)
            return True
        return False

    def _on_named_call(self, node, name: str, cond: bool, swallow: bool) -> None:
        """`assert(...)`, a local/imported helper, or an assertion-looking name."""
        if name in ('assert', 'assertType'):
            self._record_plain(node, cond, swallow)
        elif name not in self.local_names:
            resolved = self.helper_lookup(name)
            if resolved is True or (resolved is None and _prefix_helper(name)):
                self._record_plain(node, cond, swallow)

    def _push_iteration(self, call, fn, receiver, cond: bool, swallow: bool) -> None:
        """`xs.forEach(cb)`: the callback runs conditionally unless the receiver is a non-empty array literal."""
        callback_cond = cond or not _is_nonempty_array(receiver)
        arguments = call.child_by_field_name('arguments')
        if arguments is not None:
            for arg in reversed(arguments.named_children):
                self.stack.append((arg, callback_cond if arg.type in _FN_VALUE_TYPES else cond, swallow, False))
        self.stack.append((fn, cond, swallow, False))

    # ---- statements and functions -------------------------------------------

    def _on_statement(self, node, cond, swallow, stmt) -> None:
        _push(self.stack, node.named_children, cond, swallow, stmt=True)

    def _on_transparent(self, node, cond, swallow, stmt) -> None:
        """`await x` / `(x)`: statement position passes through."""
        _push(self.stack, node.named_children, cond, swallow, stmt=stmt)

    def _on_arrow(self, node, cond, swallow, stmt) -> None:
        body = node.child_by_field_name('body')
        if body is not None:
            self.stack.append((body, cond, swallow, body.type != 'statement_block'))

    def _on_conditional(self, node, cond, swallow, stmt) -> None:
        _push(self.stack, node.named_children, True, swallow)

    def _on_for_in(self, node, cond, swallow, stmt) -> None:
        """`for (x of xs)`: conditional unless the iterable is a non-empty array literal."""
        child_cond = cond or not _is_nonempty_array(node.child_by_field_name('right'))
        _push(self.stack, node.named_children, child_cond, swallow)

    def _on_try(self, node, cond, swallow, stmt) -> None:
        """The `try` body is swallowed when a catch exists that never throws; the catch body is conditional."""
        body = node.child_by_field_name('body')
        handler = node.child_by_field_name('handler')
        finalizer = node.child_by_field_name('finalizer')
        swallowed = swallow or (handler is not None and not _has_throw(handler, self.throws))
        if finalizer is not None:
            self.stack.append((finalizer, cond, swallow, False))
        if handler is not None:
            self.stack.append((handler, True, swallow, False))
        if body is not None:
            self.stack.append((body, cond, swallowed, False))

    def _never_invoked(self, name: Optional[str]) -> bool:
        """A function bound once and referenced nowhere else in the body (zero-false-positive: any use counts)."""
        return name is not None and self.refs[name] <= 1

    def _on_declarator(self, node, cond, swallow, stmt) -> None:
        value = node.child_by_field_name('value')
        name = _identifier_name(node.child_by_field_name('name'), self.src)
        if value is not None and value.type in _FN_VALUE_TYPES and name:
            self.stack.append((value, cond or self._never_invoked(name), swallow, False))
        else:
            _push(self.stack, node.named_children, cond, swallow)

    def _on_function_declaration(self, node, cond, swallow, stmt) -> None:
        body = node.child_by_field_name('body')
        name = _identifier_name(node.child_by_field_name('name'), self.src)
        if body is not None:
            self.stack.append((body, cond or self._never_invoked(name), swallow, False))

    def _on_other(self, node, cond, swallow, stmt) -> None:
        _push(self.stack, node.named_children, cond, swallow)


_DISPATCH: Dict[str, str] = {
    'call_expression': '_on_call',
    'member_expression': '_on_member',
    'expression_statement': '_on_statement',
    'await_expression': '_on_transparent',
    'parenthesized_expression': '_on_transparent',
    'arrow_function': '_on_arrow',
    'for_in_statement': '_on_for_in',
    'try_statement': '_on_try',
    'variable_declarator': '_on_declarator',
    **{kind: '_on_conditional' for kind in _CONDITIONAL_TYPES},
    **{kind: '_on_function_declaration' for kind in _FN_DECL_TYPES},
}


def _walk_body(root, src: bytes, helper_lookup: HelperLookup) -> _Counts:
    """Count assertions and collect smells in *root* (a function body or expression)."""
    return _BodyWalker(root, src, helper_lookup).run()


# ---------------------------------------------------------------------------
# File structure: suites, tests, hooks, helpers
# ---------------------------------------------------------------------------

class _Scope:
    __slots__ = ('parent', 'title', 'depth', 'seq', 'helpers', 'hooks', 'hook_totals', '_path')

    def __init__(self, parent: Optional['_Scope'], title: Optional[str], seq: int = 0) -> None:
        self.parent = parent
        self.title = title
        self.depth = 0 if parent is None else parent.depth + 1
        self.seq = seq  # creation order in the file: a stable, unique name for deep scopes
        self.hook_totals: Optional[Tuple[Tuple[int, int, int, int], AbstractSet[str]]] = None
        self.helpers: Dict[str, Any] = {}  # name -> helper body node
        self.hooks: List[Tuple[str, Any]] = []  # (hook name, body node)
        self._path: Optional[Tuple[str, ...]] = () if parent is None else None

    def path(self) -> Tuple[str, ...]:
        if self._path is None:
            titles: List[str] = []
            scope: Optional[_Scope] = self
            while scope is not None and scope.title is not None:
                titles.append(scope.title)
                scope = scope.parent
            self._path = tuple(reversed(titles))
        return self._path


@dataclass
class _TestCase:
    scope: _Scope
    title: str
    body: Any
    numeric_title: bool


def _member_props(fn, src: bytes) -> Optional[Tuple[Any, List[str]]]:
    """Split `a.b.c` into its root node and property names, outermost first (`['c', 'b']`)."""
    props: List[str] = []
    while fn.type == 'member_expression':
        prop, obj = fn.child_by_field_name('property'), fn.child_by_field_name('object')
        if prop is None or obj is None:
            return None
        props.append(_text(prop, src))
        fn = obj
    return fn, props


def _callee_shape(fn, src: bytes) -> Optional[Tuple[str, str, Optional[Any]]]:
    """Classify a call's callee: `(role, root name, each-table arguments)` or None.

    role is 'suite', 'test' or 'hook'. Handles `it(...)`, `it.skip(...)`, `it.each(t)(...)`,
    `it.skipIf(c)(...)`, `describe.for(t)(...)` and tagged-template `it.each`...``(...)`.
    """
    call_form = fn.type == 'call_expression'
    table = fn.child_by_field_name('arguments') if call_form else None
    if call_form:
        fn = fn.child_by_field_name('function')
        if fn is None:
            return None
    split = _member_props(fn, src)
    name = _identifier_name(split[0], src) if split else None
    if split is None or name is None:
        return None
    props = split[1]
    if not call_form and name == 'test' and props == ['describe']:
        return 'suite', 'describe', None  # Playwright's named suite form
    if call_form:
        if not props or props[0] not in _CALL_MODIFIERS or any(p not in _PLAIN_MODIFIERS for p in props[1:]):
            return None
        each_table = table if props[0] in _TABLE_MODIFIERS else None
    elif any(p not in _PLAIN_MODIFIERS for p in props):
        return None
    else:
        each_table = None
    return _role_of(name, props, each_table)


def _role_of(name: str, props: List[str], each_table) -> Optional[Tuple[str, str, Optional[Any]]]:
    if name in _HOOKS:
        return ('hook', name, None) if not props else None
    if name in _SUITE_ROOTS:
        return 'suite', name, each_table
    if name in _TEST_ROOTS:
        return 'test', name, each_table
    return None


def _callback(args: List[Any]) -> Optional[Any]:
    """The last function-typed argument's body (so `(title, fn, 1000)` and `(title, {opts}, fn)` both work)."""
    for arg in reversed(args):
        if arg.type in _FN_VALUE_TYPES:
            return arg.child_by_field_name('body')
    return None


class _FileAnalysis:
    def __init__(self, src: bytes) -> None:
        self.src = src
        self._helper_asserts: Dict[Tuple[int, int], bool] = {}
        self._hook_counts: Dict[Tuple[int, int], _Counts] = {}
        self._scopes = 1
        self._path_budget = MAX_PATH_ELEMENTS
        self._label_budget = MAX_LABEL_ELEMENTS
        self._helper_names: Set[str] = set()  # every helper name any scope defines (others are never looked up)
        self._lookups: Dict[Tuple[_Scope, str], Optional[bool]] = {}
        self.truncated = False

    # ---- discovery ----------------------------------------------------------

    def discover(self, root) -> List[_TestCase]:
        src = self.src
        tests: List[_TestCase] = []
        stack: List[Tuple[Any, _Scope]] = [(root, _Scope(None, None))]
        while stack:
            node, scope = stack.pop()
            kind = node.type
            if kind == 'call_expression':
                if self._discover_call(node, scope, tests, stack):
                    continue
            elif kind in _FN_DECL_TYPES:
                name = _identifier_name(node.child_by_field_name('name'), src)
                body = node.child_by_field_name('body')
                if name and body is not None:
                    scope.helpers[name] = body
                    self._helper_names.add(name)
                continue
            elif kind == 'variable_declarator':
                value = node.child_by_field_name('value')
                name = _identifier_name(node.child_by_field_name('name'), src)
                if value is not None and value.type in _FN_VALUE_TYPES and name:
                    body = value.child_by_field_name('body')
                    if body is not None:
                        scope.helpers[name] = body
                        self._helper_names.add(name)
                    continue
            for child in reversed(node.named_children):
                stack.append((child, scope))
        return tests

    def _discover_call(self, node, scope: _Scope, tests: List[_TestCase], stack: List[Tuple[Any, _Scope]]) -> bool:
        """Register a describe/test/hook call; True when the call (and its subtree) was handled."""
        fn = node.child_by_field_name('function')
        shape = _callee_shape(fn, self.src) if fn is not None else None
        if shape is None:
            return False
        role, name, table = shape
        args = _args(node)
        if role == 'hook':
            body = _callback(args[:1] or [])
            if body is not None:
                scope.hooks.append((name, body))
            return True
        title = _static_string(args[0], self.src) if args else None
        body = _callback(args[1:])
        if title is None or body is None:
            return True  # dynamic title / todo / named callback: no entry, nothing inside is keyable
        if role == 'suite':
            if scope.depth + 1 <= MAX_SCOPE_DEPTH:  # past the cap nothing below is keyable: do not enter
                self._scopes += 1
                stack.append((body, _Scope(scope, title, self._scopes)))
        elif scope.depth + 1 <= self._path_budget:
            self._path_budget -= scope.depth + 1
            tests.append(_TestCase(scope, title, body, _is_numeric_table(table, self.src)))
        else:
            self.truncated = True
        return True

    # ---- per-test analysis --------------------------------------------------

    def _lookup_for(self, scope: _Scope) -> HelperLookup:
        def lookup(name: str) -> Optional[bool]:
            if name not in self._helper_names:
                return None
            key = (scope, name)
            if key in self._lookups:
                return self._lookups[key]
            found: Optional[bool] = None
            current: Optional[_Scope] = scope
            for _ in range(MAX_HELPER_HOPS):
                if current is None:
                    break
                body = current.helpers.get(name)
                if body is not None:
                    found = self._helper_has_assertion(body)
                    break
                current = current.parent
            if len(self._lookups) < _LOOKUP_MEMO_LIMIT:
                self._lookups[key] = found
            return found
        return lookup

    def _helper_has_assertion(self, body) -> bool:
        key = (body.start_byte, body.end_byte)
        known = self._helper_asserts.get(key)
        if known is None:
            known = self._helper_asserts[key] = _walk_body(body, self.src, lambda name: None).total > 0
        return known

    def _hook_result(self, scope: _Scope, body) -> _Counts:
        key = (body.start_byte, body.end_byte)
        found = self._hook_counts.get(key)
        if found is None:
            found = self._hook_counts[key] = _walk_body(body, self.src, self._lookup_for(scope))
        return found

    def _scope_hooks(self, scope: _Scope) -> Tuple[Tuple[int, int, int, int], AbstractSet[str]]:
        """Hook assertion totals and `beforeAll`/`afterAll` labels that apply inside *scope* (own + ancestors').

        Cached per scope and built from the nearest cached ancestor, so a scope with thousands of hooks
        is summed once, not once per test.
        """
        pending: List[_Scope] = []
        current: Optional[_Scope] = scope
        while current is not None and current.hook_totals is None:
            pending.append(current)
            current = current.parent
        counts, shared = (0, 0, 0, 0), frozenset()
        if current is not None and current.hook_totals is not None:
            counts, shared = current.hook_totals
        for item in reversed(pending):
            counts, shared = self._extend_hooks(item, counts, shared)
            item.hook_totals = (counts, shared)
        return counts, shared

    def _extend_hooks(self, scope: _Scope, counts: Tuple[int, int, int, int], shared: AbstractSet[str]):
        total, top, mock, not_throw = counts
        labels: Set[str] = set()
        seen: Counter = Counter()
        where: Optional[str] = None
        for hook_name, body in scope.hooks:
            hook = self._hook_result(scope, body)
            total += hook.total
            top += hook.top
            mock += hook.mock
            not_throw += hook.not_throw
            if hook_name in _SHARED_HOOKS:
                if where is None:
                    where = self._scope_label(scope)
                seen[hook_name] += 1
                labels.add(f'{hook_name}@{where}' + ('' if seen[hook_name] == 1 else f'#{seen[hook_name]}'))
        if labels and len(shared) + len(labels) <= self._label_budget:
            shared = frozenset(shared | labels)
            self._label_budget -= len(shared)
        return (total, top, mock, not_throw), shared

    @staticmethod
    def _scope_label(scope: _Scope) -> str:
        if scope.depth == 0:
            return '(file)'
        if scope.depth > MAX_LABEL_DEPTH:
            return f'(suite #{scope.seq})'
        label = ' > '.join(scope.path())
        return label if len(label) <= _LABEL_CHARS else f'(suite #{scope.seq})'

    def analyze(self, case: _TestCase) -> TestAstInfo:
        own = _walk_body(case.body, self.src, self._lookup_for(case.scope))
        (hook_total, hook_top, hook_mock, hook_not_throw), shared = self._scope_hooks(case.scope)
        total, top = own.total + hook_total, own.top + hook_top
        mock, not_throw = own.mock + hook_mock, own.not_throw + hook_not_throw
        smells = list(own.smells)
        if total == 0:
            if not own.no_matcher:
                smells.append(('no-asserts', '0 assertions, expects or assert helpers'))
        else:
            smells.extend(_summary_smells(total, top, mock, not_throw))
        codes: List[str] = []
        details: List[str] = []
        for code, detail in smells:
            if code not in codes:
                codes.append(code)
                details.append(detail)
        return TestAstInfo(
            asserts=total,
            smells=codes,
            detail=safe_display('; '.join(details), _DETAIL_LIMIT) if details else '',
            shared_helpers=shared,
            numeric_title=case.numeric_title,
        )


def _summary_smells(total: int, top: int, mock: int, not_throw: int) -> List[Tuple[str, str]]:
    """Smells decided by the totals, in README 2 order: conditional-only, mock-only-asserts, not-throw-only."""
    found: List[Tuple[str, str]] = []
    if top == 0:
        found.append(('conditional-only', f'all {total} assertion(s) inside if/loop/catch/uninvoked callback'))
    if mock == total:
        found.append(('mock-only-asserts', f'{mock} mock assert(s) only (no value checks)'))
    if not_throw == total:
        found.append(('not-throw-only', f'{not_throw} .not.toThrow() assert(s) only (nothing is checked)'))
    return found


def _read_regular_file(path: str) -> bytes:
    """At most `MAX_FILE_BYTES + 1` bytes of a regular file; never follows a link or blocks on a FIFO (P5-2)."""
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f'not a regular file: {path}')
        chunks: List[bytes] = []
        remaining = MAX_FILE_BYTES + 1
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 1 << 20))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b''.join(chunks)
    finally:
        os.close(fd)


def analyze_test_file(path: Union[str, Path], source: Union[str, bytes, None] = None) -> Entries:
    """Analyze one JS/TS test file.

    Returns `{(suite path, title template, occurrence): TestAstInfo}` (occurrence counts repeats of the
    same suite path and title from 1). A file with a syntax error, no tests, or over `MAX_FILE_BYTES` yields `{}`.
    Raises OSError when *source* is None and the file cannot be read or is not a regular file (the caller
    decides what that means).
    """
    path_str = str(path)
    if source is None:
        data = _read_regular_file(path_str)
    elif isinstance(source, str):
        data = source.encode('utf-8')
    else:
        data = bytes(source)
    if len(data) > MAX_FILE_BYTES:
        return {}
    tree = JavaScriptParser().get_tree_sitter_parser(path_str).parse(data)
    if tree.root_node.has_error:
        return {}
    analysis = _FileAnalysis(data)
    entries = _Entries()
    seen: Counter = Counter()
    for case in analysis.discover(tree.root_node):
        suite_path = case.scope.path()
        seen[(suite_path, case.title)] += 1
        info = analysis.analyze(case)
        info.body_lines = (case.body.start_point.row + 1, case.body.end_point.row + 1)
        entries[(suite_path, case.title, seen[(suite_path, case.title)])] = info
    entries.truncated = analysis.truncated
    return entries
