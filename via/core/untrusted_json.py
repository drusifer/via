"""Hardened loader for JSON files written by code we do not trust (Sprint 29, C8).

TLDR:
    `.via/` is writable by the project under test (pytest and Vitest run its
    code), so everything read back from it is untrusted input. `load_untrusted_json`
    refuses anything that is not a plain regular file (no symlinks, no FIFOs),
    caps the size read, rejects `NaN`/`Infinity` and infinite floats, bounds the
    nesting depth, and turns every parse failure into one `UntrustedJsonError`
    whose message is safe to print. The `require_*` helpers validate scalar
    fields of an already-loaded document without ever raising anything else.
"""

import json
import math
import os
import stat
from typing import Any

DEFAULT_MAX_DEPTH = 64
_CONTROL = {chr(i) for i in range(32)} | {'\x7f'}


class UntrustedJsonError(ValueError):
    """The file or value is not acceptable; `str(error)` is a short, printable reason."""


def _reject_constant(name: str):
    raise ValueError(f"non-finite number {name}")


def _parse_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite number")
    return value


def max_depth_of(value: Any, limit: int) -> int:
    """Nesting depth of *value* (a scalar is 0), iteratively, stopping once it exceeds *limit*."""
    deepest = 0
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, dict):
            children = item.values()
        elif isinstance(item, list):
            children = item
        else:
            continue
        depth += 1
        deepest = max(deepest, depth)
        if deepest > limit:
            return deepest
        stack.extend((child, depth) for child in children)
    return deepest


def _lstat_regular(path, max_bytes: int) -> os.stat_result:
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        raise UntrustedJsonError("file not found") from None
    except OSError:
        raise UntrustedJsonError("file not readable") from None
    if stat.S_ISLNK(before.st_mode):
        raise UntrustedJsonError("symlinks are not followed")
    if not stat.S_ISREG(before.st_mode):
        raise UntrustedJsonError("not a regular file")
    if before.st_size > max_bytes:
        raise UntrustedJsonError(f"larger than {max_bytes} bytes")
    return before


def _read_capped(fd: int, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while total <= max_bytes:
        data = os.read(fd, max_bytes + 1 - total)
        if not data:
            break
        chunks.append(data)
        total += len(data)
    if total > max_bytes:
        raise UntrustedJsonError(f"larger than {max_bytes} bytes")
    return b''.join(chunks)


def _read_gated(path, max_bytes: int, length: int | None) -> bytes:
    """Open *path* only if it is a plain regular file, then read all of it (*length* None) or its first *length* bytes."""
    before = _lstat_regular(path, max_bytes)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise UntrustedJsonError("file not readable") from None
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise UntrustedJsonError("file changed while it was opened")
        return _read_capped(fd, max_bytes) if length is None else os.read(fd, length)
    except OSError:
        raise UntrustedJsonError("file not readable") from None
    finally:
        os.close(fd)


def read_regular_file(path, max_bytes: int) -> bytes:
    """Read at most *max_bytes* from a plain regular file; refuse symlinks, specials and oversize files."""
    return _read_gated(path, max_bytes, None)


def read_prefix(path, length: int, max_bytes: int) -> bytes:
    """Read the first *length* bytes of a plain regular file of at most *max_bytes*, behind the same gate."""
    return _read_gated(path, max_bytes, length)


def read_file_under(root: str, rel_path: str, max_bytes: int) -> bytes:
    """Read a regular file at *rel_path* below *root*, refusing a symlink at ANY path component.

    Walks the components with `openat`-style `dir_fd` opens (`O_NOFOLLOW`), so a
    directory swapped for a symlink after validation is never followed, then
    reads from the descriptor that was checked (regular file, size cap).
    """
    parts = rel_path.split('/')
    if not rel_path or any(part in ('', '.', '..') for part in parts):
        raise UntrustedJsonError("not a plain relative path")
    nofollow = getattr(os, 'O_NOFOLLOW', 0)
    fds: list[int] = []
    try:
        fds.append(os.open(root, os.O_RDONLY | os.O_DIRECTORY))
        for part in parts[:-1]:
            fds.append(os.open(part, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=fds[-1]))
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK | nofollow, dir_fd=fds[-1])
        fds.append(fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise UntrustedJsonError("not a regular file")
        if info.st_size > max_bytes:
            raise UntrustedJsonError(f"larger than {max_bytes} bytes")
        return _read_capped(fd, max_bytes)
    except FileNotFoundError:
        raise UntrustedJsonError("file not found") from None
    except OSError:
        raise UntrustedJsonError("file not readable") from None
    finally:
        for opened in fds:
            os.close(opened)


def parse_untrusted_json(data: bytes | str, max_depth: int = DEFAULT_MAX_DEPTH) -> Any:
    """Parse *data* strictly (no NaN/Infinity, bounded depth); raise UntrustedJsonError on any problem."""
    try:
        text = data.decode('utf-8') if isinstance(data, bytes) else data
        value = json.loads(text, parse_constant=_reject_constant, parse_float=_parse_float)
    except RecursionError:
        raise UntrustedJsonError("nesting too deep") from None
    except UnicodeDecodeError:
        raise UntrustedJsonError("not valid UTF-8") from None
    except ValueError as exc:
        # json.JSONDecodeError and our own rejections; the offset is useful, the content is not echoed
        reason = str(exc)
        if 'non-finite' in reason:
            raise UntrustedJsonError("contains NaN or Infinity") from None
        raise UntrustedJsonError("not valid JSON") from None
    if max_depth_of(value, max_depth) > max_depth:
        raise UntrustedJsonError(f"nesting deeper than {max_depth}")
    return value


def load_untrusted_json(path, max_bytes: int, max_depth: int = DEFAULT_MAX_DEPTH) -> Any:
    """Load a JSON document from *path* under the C8 caps; raise UntrustedJsonError on any problem."""
    return parse_untrusted_json(read_regular_file(path, max_bytes), max_depth)


# --- field validators ---------------------------------------------------------------------------

def is_encodable(value: str) -> bool:
    """True when *value* survives UTF-8 encoding (no lone surrogates), as SQLite binds and JSON output need."""
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def is_clean_string(value: Any, max_length: int) -> bool:
    """A non-empty `str` of at most *max_length* characters: no control characters, NUL or lone surrogates."""
    return (
        isinstance(value, str)
        and 0 < len(value) <= max_length
        and not any(ch in _CONTROL for ch in value)
        and is_encodable(value)
    )


def is_int_in(value: Any, low: int, high: int) -> bool:
    """An `int` (never a `bool`) with low <= value <= high."""
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def is_finite_nonnegative(value: Any) -> bool:
    """An `int` or `float` (never a `bool`) that is finite and >= 0."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )
