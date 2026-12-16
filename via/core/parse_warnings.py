"""Visible, bounded reporting of files that failed to parse (Sprint 29, ADR-29-9).

TLDR:
    Parse errors are non-fatal, but silent failures hid the `.tsx` grammar defect.
    `format_parse_warnings` renders the `Parse warnings: <N> file(s)` block: nothing
    at zero warnings, one `  <path>: <message>` line per file (max 20), then
    `  +<M> more`. Paths and messages are untrusted and pass through `safe_display`.
"""

from typing import List, Optional, Sequence, Tuple

from .safe_display import safe_display

MAX_LISTED = 20
_TOO_LARGE_PREFIX = "File exceeds"


def parse_warning_message(parse_error: str, line: Optional[int]) -> str:
    """Return a user-readable message; raw parser/tree-sitter text is never shown."""
    if parse_error.startswith(_TOO_LARGE_PREFIX):
        return "file too large to parse"
    if line:
        return f"syntax error near line {line}"
    if parse_error.lower().startswith("syntax error"):
        return "syntax error"
    return "could not be parsed"


def format_parse_warnings(warnings: Sequence[Tuple[str, str]]) -> List[str]:
    """Format (path, message) pairs as output lines; empty list when no warnings."""
    if not warnings:
        return []
    lines = [f"Parse warnings: {len(warnings)} file(s)"]
    for path, message in warnings[:MAX_LISTED]:
        lines.append(f"  {safe_display(path)}: {safe_display(message)}")
    if len(warnings) > MAX_LISTED:
        lines.append(f"  +{len(warnings) - MAX_LISTED} more")
    return lines
