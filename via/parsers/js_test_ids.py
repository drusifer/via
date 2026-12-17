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

    Bounded work (Sprint 29 Task 5.4, SEC-P5-1): a hostile test file must not be able to hang the
    report, so every cost has a documented cap (a cap hit means "no entry", never an exception):

    - `MAX_RUNTIME_ID` (4096 chars): longer runtime ids are never matched.
    - `MAX_TEMPLATE_CHARS` (8192) / `MAX_SUITE_DEPTH` (256): a `suite > ... > title` template over
      either is never tokenised and never matches (a runtime id is shorter than the template).
    - `MAX_PLACEHOLDERS` (32): a template with more placeholders never matches.
    - `MATCH_STEP_BUDGET` (200,000) per template and `LOOKUP_STEP_BUDGET` (1,000,000) per lookup:
      the dynamic program counts its work; over budget (a template's own or the lookup's) the
      whole lookup answers "no entry", never an earlier, less specific match (SEC-P5-4).
    - Entries flagged `truncated` (the analyzer dropped tests at a cap) never resolve a `#n`
      repeat through the single-entry fallback: a dropped repeat is not the first occurrence.
    - Numeric runs are computed once per start position per lookup (memo), templates that cannot
      fit (minimum length, first/last literal) skip the program, and lookups are memoised.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SEPARATOR = ' > '
# A runtime id longer than this is never matched (bounded work on hostile input).
MAX_RUNTIME_ID = 4096
MAX_TEMPLATE_CHARS = 8192
MAX_SUITE_DEPTH = 256
MAX_PLACEHOLDERS = 32
MATCH_STEP_BUDGET = 200_000
LOOKUP_STEP_BUDGET = 1_000_000
_MEMO_LIMIT = 50_000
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
    Linear in `len(template)`.
    """
    tokens: List[Token] = []
    buffer: List[str] = []
    i, n = 0, len(template)
    while i < n:
        ch = template[i]
        nxt = template[i + 1] if i + 1 < n else ''
        placeholder: Optional[Token] = None
        end = i + 1
        if ch == '%' and nxt == '%':
            buffer.append('%')
            i += 2
            continue
        if ch == '%' and nxt in _FORMAT_SLOTS:
            placeholder = ('num' if nxt in _FORMAT_NUMERIC or (nxt == 's' and numeric_s) else 'any', '')
            end = i + 2
        elif ch == '$':
            dollar_end = _dollar_placeholder_end(template, i)
            if dollar_end > i:
                placeholder = ('any', '')
                end = dollar_end
        if placeholder is None:
            buffer.append(ch)
            i += 1
            continue
        if buffer:
            tokens.append(('lit', ''.join(buffer)))
            buffer = []
        tokens.append(placeholder)
        i = end
    if buffer:
        tokens.append(('lit', ''.join(buffer)))
    literal = sum(len(value) for kind, value in tokens if kind == 'lit')
    return tokens, literal, any(kind != 'lit' for kind, _ in tokens)


class _OutOfSteps(Exception):
    """Internal: the step budget ran out (never escapes this module)."""


class _Steps:
    __slots__ = ('left',)

    def __init__(self, left: int) -> None:
        self.left = left

    def spend(self, amount: int) -> None:
        self.left -= amount
        if self.left < 0:
            raise _OutOfSteps


class _Subject:
    """The runtime id being matched; numeric-run ends are computed once per start position."""

    __slots__ = ('text', 'size', '_ends')

    def __init__(self, text: str) -> None:
        self.text = text
        self.size = len(text)
        self._ends: Dict[int, Tuple[int, ...]] = {}

    def number_ends(self, start: int, steps: _Steps) -> Tuple[int, ...]:
        """End positions `q` with `text[start:q]` a number (at most `_MAX_NUMBER_CHARS` chars long)."""
        found = self._ends.get(start)
        if found is None:
            text = self.text
            ends: List[int] = []
            if text[start] in _NUMBER_CHARS or text[start] in 'NI':
                limit = min(self.size, start + _MAX_NUMBER_CHARS)
                steps.spend(limit - start)
                ends = [q for q in range(start + 1, limit + 1) if _is_number_text(text[start:q])]
            found = self._ends[start] = tuple(ends)
        return found


def _run_tokens(tokens: Sequence[Token], subject: _Subject, steps: _Steps) -> bool:
    text, size = subject.text, subject.size
    reachable: Set[int] = {0}
    for kind, value in tokens:
        steps.spend(len(reachable) * (1 + len(value) // 64) + 1)
        if kind == 'lit':
            width = len(value)
            reachable = {p + width for p in reachable if text.startswith(value, p)}
        elif kind == 'any':
            low = min(reachable)
            steps.spend(size - low + 1)
            reachable = set(range(low, size + 1))
        else:
            following: Set[int] = set()
            for p in reachable:
                if p < size:
                    following.update(subject.number_ends(p, steps))
            reachable = following
        if not reachable:
            return False
    return size in reachable


def matches_tokens(
    tokens: Sequence[Token], text: str, steps: Optional[_Steps] = None, subject: Optional[_Subject] = None
) -> bool:
    """True when *text* is a full expansion of *tokens* (iterative, step-budgeted; over budget is False)."""
    try:
        return _run_tokens(tokens, subject or _Subject(text), steps or _Steps(MATCH_STEP_BUDGET))
    except _OutOfSteps:
        return False


def _split_repeat_suffix(runtime_id: str) -> Optional[Tuple[str, int]]:
    """`name#3` -> `('name', 3)`; None when there is no `#<digits>` suffix."""
    head, hash_sign, tail = runtime_id.rpartition('#')
    if hash_sign and head and tail.isdigit():
        return head, int(tail)
    return None


class _Group:
    """All source occurrences of one `(suite path, title template)`."""

    __slots__ = ('tokens', 'literal', 'has_placeholder', 'text', 'by_occurrence', 'matchable', 'min_length', 'prefix', 'suffix')

    def __init__(self, suite_path: Tuple[str, ...], title: str, numeric_title: bool) -> None:
        self.by_occurrence: Dict[int, Any] = {}
        self.tokens: List[Token] = []
        self.literal = 0
        self.has_placeholder = False
        self.text = ''
        self.matchable = False
        self.min_length = 0
        self.prefix = ''
        self.suffix = ''
        size = len(title) + sum(len(segment) + len(SEPARATOR) for segment in suite_path)
        if len(suite_path) > MAX_SUITE_DEPTH or size > MAX_TEMPLATE_CHARS:
            return  # too long to ever match a runtime id: not tokenised, never matches
        segments = [(segment, False) for segment in suite_path] + [(title, numeric_title)]
        tokens: List[Token] = []
        for index, (segment, numeric) in enumerate(segments):
            parts: List[Token] = [('lit', SEPARATOR)] if index else []
            seg_tokens, seg_literal, seg_has = tokenize_template(segment, numeric_s=numeric)
            parts.extend(seg_tokens)
            self.literal += seg_literal + (len(SEPARATOR) if index else 0)
            self.has_placeholder = self.has_placeholder or seg_has
            for token in parts:
                if token[0] == 'lit' and tokens and tokens[-1][0] == 'lit':
                    tokens[-1] = ('lit', tokens[-1][1] + token[1])
                else:
                    tokens.append(token)
        if sum(1 for kind, _ in tokens if kind != 'lit') > MAX_PLACEHOLDERS:
            return
        self.tokens = tokens
        self.text = SEPARATOR.join((*suite_path, title))
        self.min_length = self.literal + sum(1 for kind, _ in tokens if kind == 'num')
        if tokens and tokens[0][0] == 'lit':
            self.prefix = tokens[0][1]
        if tokens and tokens[-1][0] == 'lit':
            self.suffix = tokens[-1][1]
        self.matchable = True


class RuntimeIdResolver:
    """Resolve runner ids (without the file path) to analyzed entries; build once per file."""

    def __init__(self, entries: Dict[Key, Any]) -> None:
        groups: Dict[Tuple[Tuple[str, ...], str], _Group] = {}
        for (suite_path, title, occurrence), info in entries.items():
            group = groups.get((suite_path, title))
            if group is None:
                group = groups[(suite_path, title)] = _Group(suite_path, title, bool(getattr(info, 'numeric_title', False)))
            if group.matchable:
                group.by_occurrence[occurrence] = info
        usable = [g for g in groups.values() if g.matchable]
        self._exact: Dict[str, _Group] = {g.text: g for g in usable if not g.has_placeholder}
        self._templates: List[_Group] = [g for g in usable if g.has_placeholder]
        self._memo: Dict[str, Optional[Any]] = {}
        self._repeat_fallback = not getattr(entries, 'truncated', False)

    def lookup(self, runtime_id: str) -> Optional[Any]:
        """Return the entry for *runtime_id*, or None when unknown, ambiguous or over a work cap."""
        if len(runtime_id) > MAX_RUNTIME_ID:
            return None
        if runtime_id in self._memo:
            return self._memo[runtime_id]
        try:
            found = self._resolve(runtime_id, _Steps(LOOKUP_STEP_BUDGET))
        except _OutOfSteps:
            found = None
        if len(self._memo) < _MEMO_LIMIT:
            self._memo[runtime_id] = found
        return found

    def _resolve(self, runtime_id: str, budget: _Steps) -> Optional[Any]:
        attempts: List[Tuple[str, int]] = []
        suffix = _split_repeat_suffix(runtime_id)
        if suffix is not None:
            attempts.append(suffix)
        attempts.append((runtime_id, 1))
        for text, occurrence in attempts:
            group, ambiguous = self._best_group(text, budget)
            if ambiguous:
                return None
            if group is not None:
                return self._pick(group, occurrence)
        return None

    def _best_group(self, text: str, budget: _Steps) -> Tuple[Optional[_Group], bool]:
        exact = self._exact.get(text)
        if exact is not None:
            return exact, False
        best: List[_Group] = []
        best_literal = -1
        subject = _Subject(text)
        for group in self._templates:
            budget.spend(1)
            if (
                group.literal < best_literal
                or len(text) < group.min_length
                or not text.startswith(group.prefix)
                or not text.endswith(group.suffix)
            ):
                continue
            cap = min(MATCH_STEP_BUDGET, budget.left)
            steps = _Steps(cap)
            matched = matches_tokens(group.tokens, text, steps, subject)
            budget.spend(cap - max(steps.left, 0))
            if steps.left < 0:
                raise _OutOfSteps  # this template ran out of steps: unknown, not "no match"
            if not matched:
                continue
            if group.literal > best_literal:
                best, best_literal = [], group.literal
            best.append(group)
        if not best:
            return None, False
        return (best[0], False) if len(best) == 1 else (None, True)

    def _pick(self, group: _Group, occurrence: int) -> Optional[Any]:
        found = group.by_occurrence.get(occurrence)
        if found is None and self._repeat_fallback and len(group.by_occurrence) == 1:
            # `.each` rows that expand to the same title repeat at runtime (`#2`) but are one source entry.
            found = next(iter(group.by_occurrence.values()))
        return found


def resolve_runtime_id(entries: Dict[Key, Any], runtime_id: str) -> Optional[Any]:
    """One-shot convenience over `RuntimeIdResolver(entries).lookup(runtime_id)`."""
    return RuntimeIdResolver(entries).lookup(runtime_id)
