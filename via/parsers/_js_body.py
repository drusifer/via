"""
JS/TS function-body AST analyzers.

TLDR:
    Private module providing _BodyAnalyzer ABC and three concrete subclasses
    (_CallBodyAnalyzer, _HttpCallBodyAnalyzer, _StringConstantBodyAnalyzer) that
    recursively walk a tree-sitter AST function body and collect code entities
    without crossing nested function boundaries (_FUNCTION_BOUNDARIES).
    Extracted from javascript_parser.py to keep that module focused on top-level
    dispatch. Only javascript_parser.py should import from this module.

Author: Drew Gutstein
------------------------------------------------------------------------------

License: GPL-3.0
"""

from abc import ABC, abstractmethod
from typing import Optional

from .base import CallEntity, StringConstantEntity


# ---------------------------------------------------------------------------
# Shared constants and helpers
# ---------------------------------------------------------------------------

# Node types that define a new function scope — we stop recursing into these
# when collecting entities for an outer function to prevent mis-attribution.
_FUNCTION_BOUNDARIES = frozenset({
    'function_declaration',
    'function',
    'arrow_function',
    'method_definition',
})


def _node_text(node, content: bytes) -> str:
    """Extract UTF-8 text for a tree-sitter node from raw content bytes."""
    return content[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _node_line_start(node) -> int:
    """Return the 1-indexed start line for a tree-sitter node."""
    return node.start_point[0] + 1


def _normalize_js_string(text: str) -> str:
    """Strip common JS string delimiters for matching/display."""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"', '`'):
        return text[1:-1]
    return text


def _get_callee_name(call_node, content: bytes) -> Optional[str]:
    """Return the callee name from a call_expression node, or None to skip."""
    func_node = call_node.child_by_field_name('function')
    if func_node is None:
        return None
    if func_node.type == 'identifier':
        return _node_text(func_node, content)
    if func_node.type == 'member_expression':
        return _node_text(func_node, content)
    return None


def _get_http_target(call_node, content: bytes) -> Optional[str]:
    """Return a static HTTP target URL/path for supported JS HTTP patterns."""
    func_node = call_node.child_by_field_name('function')
    args_node = call_node.child_by_field_name('arguments')
    if func_node is None or args_node is None:
        return None

    func_text = _node_text(func_node, content)
    named_args = [child for child in args_node.named_children]

    if func_text in ('fetch', 'axios', 'axios.get', 'axios.post', 'axios.put', 'axios.delete'):
        if not named_args:
            return None
        first = named_args[0]
        if first.type in ('string', 'template_string'):
            return _normalize_js_string(_node_text(first, content)) or None
    return None


# ---------------------------------------------------------------------------
# Body analyzer ABC and concrete subclasses
# ---------------------------------------------------------------------------

class _BodyAnalyzer(ABC):
    """Walk a JS/TS AST function body, collecting entities without crossing
    nested function boundaries.

    The walk is iterative (explicit stack, C26) so pathologically deep trees
    cannot raise RecursionError. Subclasses implement `_visit`, which records
    entities for one node and returns the child nodes to continue into, in
    document order. The shared entry point is collect().
    """

    def collect(
        self,
        root_node,
        content: bytes,
        *,
        caller_name: str,
        caller_type: str,
        caller_parent: Optional[str],
    ) -> list:
        """Walk *root_node* and return all collected entities."""
        out: list = []
        stack = [root_node]
        while stack:
            node = stack.pop()
            stack.extend(reversed(
                self._visit(node, content, caller_name, caller_type, caller_parent, out)
            ))
        return out

    @abstractmethod
    def _visit(
        self,
        node,
        content: bytes,
        caller_name: str,
        caller_type: str,
        caller_parent: Optional[str],
        out: list,
    ) -> list:
        """Record entities for *node*; return the children to visit next."""


def _call_entity(node, callee, caller_name, caller_type, caller_parent) -> CallEntity:
    return CallEntity(
        caller_name=caller_name,
        callee_name=callee,
        line_number=_node_line_start(node),
        byte_offset=node.start_byte,
        byte_length=node.end_byte - node.start_byte,
        caller_type=caller_type,
        caller_parent=caller_parent,
    )


def _call_args(node) -> list:
    args = node.child_by_field_name('arguments')
    return [args] if args else []


class _CallBodyAnalyzer(_BodyAnalyzer):
    """Collect all JS/TS function and method call expressions."""

    def _visit(self, node, content, caller_name, caller_type, caller_parent, out):
        if node.type == 'call_expression':
            callee = _get_callee_name(node, content)
            if callee:
                out.append(_call_entity(node, callee, caller_name, caller_type, caller_parent))
            return _call_args(node)  # chained calls and callbacks live in the arguments
        return [c for c in node.children
                if c.type == 'call_expression' or c.type not in _FUNCTION_BOUNDARIES]


class _HttpCallBodyAnalyzer(_BodyAnalyzer):
    """Collect HTTP call expressions (fetch, axios, XMLHttpRequest)."""

    def _visit(self, node, content, caller_name, caller_type, caller_parent, out):
        if node.type == 'call_expression':
            target = _get_http_target(node, content)
            if target:
                out.append(_call_entity(node, target, caller_name, caller_type, caller_parent))
            return _call_args(node)
        nxt = []
        for child in node.children:
            if child.type == 'call_expression':
                nxt.append(child)
            elif child.type == 'new_expression':
                ctor = child.child_by_field_name('constructor')
                if ctor and _node_text(ctor, content) == 'XMLHttpRequest':
                    nxt.append(child)
            elif child.type not in _FUNCTION_BOUNDARIES:
                nxt.append(child)
        return nxt


class _StringConstantBodyAnalyzer(_BodyAnalyzer):
    """Collect string literal constants within a function or method body."""

    def _visit(self, node, content, caller_name, caller_type, caller_parent, out):
        if node.type in ('string', 'template_string'):
            value = _normalize_js_string(_node_text(node, content))
            if value:
                out.append(StringConstantEntity(
                    value=value,
                    line_number=_node_line_start(node),
                    byte_offset=node.start_byte,
                    byte_length=node.end_byte - node.start_byte,
                    owner_name=caller_name,
                    owner_type=caller_type,
                    owner_parent=caller_parent,
                ))
            return []
        return [c for c in node.children
                if c.type in ('string', 'template_string') or c.type not in _FUNCTION_BOUNDARIES]
