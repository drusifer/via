"""
Runtime test-id resolution for the JS assertion analyzer (Sprint 29 Task 5.2, README 3.6).

TLDR:
    The analyzer keys each test by `(suite path, title template, occurrence)` straight from the
    source (`it.each` titles keep their `%s` / `$name` placeholders). The runner reports the
    *expanded* title (`path::suite > ... > title`, `#n` for repeats). `RuntimeIdResolver` maps a
    runtime id back to the analyzed entry: an exact title first, else the template with the most
    literal characters, and a tie is ambiguous (no entry; never guess).

    Matching is a small iterative dynamic program over tokens (literal / any / number), not a
    regular expression: titles come from untrusted test files, so there is no backtracking to
    abuse, and the analyzer family stays regex-free.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SEPARATOR = ' > '
# A runtime id longer than this is never matched (bounded work on hostile input).
MAX_RUNTIME_ID = 4096
_MAX_NUMBER_CHARS = 32
_NUMBER_CHARS = frozenset('0123456789.+-eE')
_FORMAT_NUMERIC = frozenset('dif#')  # %d %i %f and %# are numbers
_FORMAT_SLOTS = frozenset('sdifjoO#$c')

# A token is ('lit', text) | ('any', '') | ('num', '').
Token = Tuple[str, str]
Key = Tuple[Tuple[str, ...], str, int]


def _is_number_text(text: str) -> bool:
    if text in ('NaN', 'Infinity', '-Infinity'):
        return True
    if not text or not set(text) <= _NUMBER_CHARS:
        return False
    try:
        float(text)
    except ValueError:
        return False
    return True


def _dollar_placeholder_end(template: str, i: int) -> int:
    """End index of a `$name` / `$a.b` / `$#` placeholder starting at *i*, or *i* when it is not one."""
    n = len(template)
    nxt = template[i + 1] if i + 1 < n else ''
    if nxt == '#':
        return i + 2
    if not (nxt.isalpha() or nxt == '_'):
        return i
    j = i + 1
    while j < n and (template[j].isalnum() or template[j] == '_'):
        j += 1
    while j + 1 < n and template[j] == '.' and (template[j + 1].isalnum() or template[j + 1] == '_'):
        j += 1
        while j < n and (template[j].isalnum() or template[j] == '_'):
            j += 1
    return j


def tokenize_template(template: str, numeric_s: bool = False) -> Tuple[List[Token], int, bool]:
    """Split one title template into tokens; return `(tokens, literal_char_count, has_placeholder)`.

    Placeholders: `%s %d %i %f %j %o %O %# %c` (`%%` is a literal percent sign) and
    `$name`, `$a.b`, `$#`. `%d %i %f %#` only match a number; `%s` does too when *numeric_s*
    (the `.each` table holds only number literals); everything else matches any text.
    """
    tokens: List[Token] = []
    literal = ''
    count = 0
    i, n = 0, len(template)
    while i < n:
        ch = template[i]
        nxt = template[i + 1] if i + 1 < n else ''
        placeholder: Optional[Token] = None
        end = i + 1
        if ch == '%' and nxt == '%':
            literal, count, i = literal + '%', count + 1, i + 2
            continue
        if ch == '%' and nxt in _FORMAT_SLOTS:
            placeholder = ('num' if nxt in _FORMAT_NUMERIC or (nxt == 's' and numeric_s) else 'any', '')
            end = i + 2
        elif ch == '$' and _dollar_placeholder_end(template, i) > i:
            placeholder = ('any', '')
            end = _dollar_placeholder_end(template, i)
        if placeholder is None:
            literal, count, i = literal + ch, count + 1, i + 1
            continue
        if literal:
            tokens.append(('lit', literal))
            literal = ''
        tokens.append(placeholder)
        i = end
    if literal:
        tokens.append(('lit', literal))
    return tokens, count, any(kind != 'lit' for kind, _ in tokens)


def matches_tokens(tokens: Sequence[Token], text: str) -> bool:
    """True when *text* is a full expansion of *tokens* (iterative; O(tokens * len(text)))."""
    size = len(text)
    reachable: Set[int] = {0}
    for kind, value in tokens:
        if kind == 'lit':
            reachable = {p + len(value) for p in reachable if text.startswith(value, p)}
        elif kind == 'any':
            reachable = set(range(min(reachable), size + 1))
        else:
            following: Set[int] = set()
            for p in reachable:
                for q in range(p + 1, min(size, p + _MAX_NUMBER_CHARS) + 1):
                    if _is_number_text(text[p:q]):
                        following.add(q)
            reachable = following
        if not reachable:
            return False
    return size in reachable


def _split_repeat_suffix(runtime_id: str) -> Optional[Tuple[str, int]]:
    """`name#3` -> `('name', 3)`; None when there is no `#<digits>` suffix."""
    head, hash_sign, tail = runtime_id.rpartition('#')
    if hash_sign and head and tail.isdigit():
        return head, int(tail)
    return None


class _Group:
    """All source occurrences of one `(suite path, title template)`."""

    __slots__ = ('tokens', 'literal', 'has_placeholder', 'text', 'by_occurrence')

    def __init__(self, suite_path: Tuple[str, ...], title: str, numeric_title: bool) -> None:
        tokens: List[Token] = []
        literal = 0
        has_placeholder = False
        segments = [(segment, False) for segment in suite_path] + [(title, numeric_title)]
        for index, (segment, numeric) in enumerate(segments):
            if index:
                tokens.append(('lit', SEPARATOR))
                literal += len(SEPARATOR)
            seg_tokens, seg_literal, seg_has = tokenize_template(segment, numeric_s=numeric)
            tokens.extend(seg_tokens)
            literal += seg_literal
            has_placeholder = has_placeholder or seg_has
        self.tokens = tokens
        self.literal = literal
        self.has_placeholder = has_placeholder
        self.text = SEPARATOR.join((*suite_path, title))
        self.by_occurrence: Dict[int, Any] = {}


class RuntimeIdResolver:
    """Resolve runner ids (without the file path) to analyzed entries; build once per file."""

    def __init__(self, entries: Dict[Key, Any]) -> None:
        groups: Dict[Tuple[Tuple[str, ...], str], _Group] = {}
        for (suite_path, title, occurrence), info in entries.items():
            group = groups.get((suite_path, title))
            if group is None:
                group = groups[(suite_path, title)] = _Group(suite_path, title, bool(getattr(info, 'numeric_title', False)))
            group.by_occurrence[occurrence] = info
        self._exact: Dict[str, _Group] = {g.text: g for g in groups.values() if not g.has_placeholder}
        self._templates: List[_Group] = [g for g in groups.values() if g.has_placeholder]

    def lookup(self, runtime_id: str) -> Optional[Any]:
        """Return the entry for *runtime_id*, or None when unknown or ambiguous."""
        if len(runtime_id) > MAX_RUNTIME_ID:
            return None
        attempts: List[Tuple[str, int]] = []
        suffix = _split_repeat_suffix(runtime_id)
        if suffix is not None:
            attempts.append(suffix)
        attempts.append((runtime_id, 1))
        for text, occurrence in attempts:
            group, ambiguous = self._best_group(text)
            if ambiguous:
                return None
            if group is not None:
                return self._pick(group, occurrence)
        return None

    def _best_group(self, text: str) -> Tuple[Optional[_Group], bool]:
        exact = self._exact.get(text)
        if exact is not None:
            return exact, False
        best: List[_Group] = []
        best_literal = -1
        for group in self._templates:
            if group.literal < best_literal or not matches_tokens(group.tokens, text):
                continue
            if group.literal > best_literal:
                best, best_literal = [], group.literal
            best.append(group)
        if not best:
            return None, False
        return (best[0], False) if len(best) == 1 else (None, True)

    @staticmethod
    def _pick(group: _Group, occurrence: int) -> Optional[Any]:
        found = group.by_occurrence.get(occurrence)
        if found is None and len(group.by_occurrence) == 1:
            # `.each` rows that expand to the same title repeat at runtime (`#2`) but are one source entry.
            found = next(iter(group.by_occurrence.values()))
        return found


def resolve_runtime_id(entries: Dict[Key, Any], runtime_id: str) -> Optional[Any]:
    """One-shot convenience over `RuntimeIdResolver(entries).lookup(runtime_id)`."""
    return RuntimeIdResolver(entries).lookup(runtime_id)
