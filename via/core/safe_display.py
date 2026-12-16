"""Safe display of untrusted strings (Sprint 29, C24).

TLDR:
    File names, directory names and parse errors are attacker-controlled. Printing
    them raw lets a crafted name inject ANSI/OSC sequences, rewrite lines with a
    carriage return, or reorder text with bidi overrides. `safe_display` escapes
    every control/format/separator code point and bounds the output length.
"""

import unicodedata
from typing import Iterable

DEFAULT_LIMIT = 200
TOTAL_LIMIT = 8 * 1024
# Cs (lone surrogates) would make print() raise UnicodeEncodeError; Co/Cn are unassigned/private.
_ESCAPED_CATEGORIES = frozenset({'Cc', 'Cf', 'Zl', 'Zp', 'Cs', 'Co', 'Cn'})
_ELLIPSIS = '...'


def _escape_char(ch: str) -> str:
    code = ord(ch)
    if code <= 0xFF:
        return f'\\x{code:02x}'
    if code <= 0xFFFF:
        return f'\\u{code:04x}'
    return f'\\U{code:08x}'


def safe_display(value: object, limit: int = DEFAULT_LIMIT) -> str:
    """Return *value* as a single-line string that is safe to print to a terminal.

    Cc, Cf, Cs, Co, Cn, Zl, Zp code points and DEL are replaced by `\\xNN` /
    `\\uNNNN` escapes (so newlines never survive), and the result, ellipsis
    included, is at most *limit* characters long.
    """
    pieces = [
        _escape_char(ch) if ch == '\x7f' or unicodedata.category(ch) in _ESCAPED_CATEGORIES else ch
        for ch in str(value)
    ]
    if sum(map(len, pieces)) <= limit:
        return ''.join(pieces)
    budget = max(limit - len(_ELLIPSIS), 0)
    out = []
    size = 0
    for piece in pieces:
        if size + len(piece) > budget:
            break
        out.append(piece)
        size += len(piece)
    return (''.join(out) + _ELLIPSIS)[:limit]


def safe_display_list(
    values: Iterable[object],
    separator: str = ', ',
    max_items: int = 20,
    limit: int = DEFAULT_LIMIT,
    total_limit: int = TOTAL_LIMIT,
) -> str:
    """Join *values* through `safe_display`, bounded by item count and total size."""
    items = list(values)
    shown = []
    total = 0
    for item in items[:max_items]:
        piece = safe_display(item, limit)
        if total + len(piece) + len(separator) > total_limit:
            break
        shown.append(piece)
        total += len(piece) + len(separator)
    result = separator.join(shown)
    remaining = len(items) - len(shown)
    if remaining > 0:
        result += f'{separator}+{remaining} more'
    return result
