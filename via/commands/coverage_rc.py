"""Generated `.via/coveragerc` for whole-project coverage runs (Sprint 29, ADR-29-10, C16-C18).

TLDR:
    coverage `omit` cannot be passed on the pytest-cov command line, so a
    whole-project run needs a generated rc. The rc is built from an allow-list
    of `[run]` keys copied from the user's own config (read only from inside the
    project root), plus fixed standard excludes, and is written with the C6
    safe-write helper. Nothing is ever interpolated into the file by hand.
"""

import configparser
import io
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from via.commands.source_roots import STANDARD_OMIT_PATTERNS
from via.core.safe_display import safe_display
from via.core.safe_write import write_via_file

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised only on Python 3.10
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

RC_FILE_NAME = 'coveragerc'
RCFILE_ENV = 'COVERAGE_RCFILE'
MAX_CONFIG_BYTES = 1024 * 1024
MAX_OMIT_ENTRIES = 256
MAX_OMIT_LENGTH = 512
BOOL_KEYS = ('branch', 'parallel', 'sigterm', 'relative_files', 'timid', 'cover_pylib')
LIST_KEYS = ('patch', 'concurrency', 'disable_warnings', 'plugins')
ALLOWED_KEYS = frozenset(BOOL_KEYS + LIST_KEYS + ('omit',))
_LIST_ITEM = re.compile(r'^[A-Za-z0-9_.\-]+$')
_MATCH_ALL = re.compile(r'^[*/]+$')
_TRUE = frozenset({'1', 'true', 'yes', 'on'})
_FALSE = frozenset({'0', 'false', 'no', 'off'})
_DEFAULT_CONFIGS = (
    ('.coveragerc', 'run'),
    ('setup.cfg', 'coverage:run'),
    ('tox.ini', 'coverage:run'),
    ('pyproject.toml', 'toml'),
)


class UnsafeCoverageConfig(Exception):
    """Raised when the user's coverage config holds a value that must not be copied."""


def _reject_nul(value: str, key: str) -> None:
    if '\x00' in value:
        raise UnsafeCoverageConfig(f'NUL byte in coverage config value for {safe_display(key)}')


def _inside_root(path: str, root_real: str) -> bool:
    real = os.path.realpath(path)
    return os.path.commonpath([real, root_real]) == root_real


def check_rcfile_env(project_root: str, environ: Mapping[str, str]) -> Tuple[Optional[str], Optional[str]]:
    """Return (rc path to honour, Note) for `COVERAGE_RCFILE`; outside the root is ignored."""
    value = environ.get(RCFILE_ENV)
    if not value:
        return None, None
    root_real = os.path.realpath(project_root)
    candidate = os.path.join(root_real, os.path.expanduser(value))
    if '\x00' not in value and _inside_root(candidate, root_real) and os.path.isfile(candidate):
        return os.path.realpath(candidate), None
    return None, (
        f'Note: {RCFILE_ENV} ({safe_display(value)}) is outside the project root or not a file; ignored'
    )


def _read_bounded(path: str) -> bytes:
    with open(path, 'rb') as handle:
        data = handle.read(MAX_CONFIG_BYTES + 1)
    if len(data) > MAX_CONFIG_BYTES:
        raise UnsafeCoverageConfig(f'coverage config {safe_display(os.path.basename(path))} is too large')
    return data


def _toml_run_section(data: bytes) -> Optional[Dict[str, Any]]:
    if tomllib is None:
        return None
    try:
        parsed = tomllib.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UnsafeCoverageConfig(f'could not parse TOML coverage config: {safe_display(exc)}') from exc
    run = parsed.get('tool', {}).get('coverage', {}).get('run')
    return run if isinstance(run, dict) else None


def _ini_run_section(data: bytes, section: str) -> Optional[Dict[str, Any]]:
    parser = configparser.RawConfigParser(strict=False)
    try:
        parser.read_string(data.decode('utf-8'))
    except (UnicodeDecodeError, configparser.Error) as exc:
        raise UnsafeCoverageConfig(f'could not parse coverage config: {safe_display(exc)}') from exc
    return dict(parser.items(section)) if parser.has_section(section) else None


def _load_run_section(path: str, kind: str) -> Optional[Dict[str, Any]]:
    data = _read_bounded(path)
    if kind == 'toml' or path.endswith('.toml'):
        return _toml_run_section(data)
    if kind == 'run' and os.path.basename(path) in ('setup.cfg', 'tox.ini'):
        kind = 'coverage:run'
    return _ini_run_section(data, kind)


def read_user_run_section(project_root: str, environ: Mapping[str, str]) -> Tuple[Dict[str, Any], List[str]]:
    """Return the user's raw `[run]` table (read only from inside the root) and any Notes."""
    root_real = os.path.realpath(project_root)
    rc_path, note = check_rcfile_env(project_root, environ)
    notes = [note] if note else []
    candidates = []
    if rc_path:
        kind = 'toml' if rc_path.endswith('.toml') else (
            'coverage:run' if os.path.basename(rc_path) in ('setup.cfg', 'tox.ini') else 'run'
        )
        candidates.append((rc_path, kind))
    else:
        candidates = [(os.path.join(root_real, name), kind) for name, kind in _DEFAULT_CONFIGS]
    for path, kind in candidates:
        if not os.path.isfile(path):
            continue
        if not _inside_root(path, root_real):
            notes.append(f'Note: coverage config {safe_display(os.path.basename(path))} resolves outside the project root; ignored')
            continue
        section = _load_run_section(path, kind)
        if section is not None:
            return section, notes
    return {}, notes


def _as_text_items(value: Any) -> List[str]:
    return [str(item) for item in value] if isinstance(value, (list, tuple)) else [str(value)]


def _split_list(value: Any) -> List[str]:
    items: List[str] = []
    for chunk in _as_text_items(value):
        for line in chunk.splitlines() or ['']:
            items.extend(part.strip() for part in line.split(','))
    return [item for item in items if item]


def _parse_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    return None


def _omit_entries(value: Any) -> List[str]:
    entries: List[str] = []
    for text in _as_text_items(value):
        _reject_nul(text, 'omit')
        if isinstance(value, (list, tuple)):
            if '\n' in text or '\r' in text:
                raise UnsafeCoverageConfig('omit pattern contains a line break')
            pieces = [text.strip()]
        else:
            pieces = [p.strip() for line in text.splitlines() for p in line.split(',')]
        entries.extend(p for p in pieces if p)
    return entries


def _clean_omit(value: Any, notes: List[str]) -> List[str]:
    entries = _omit_entries(value)
    if len(entries) > MAX_OMIT_ENTRIES:
        raise UnsafeCoverageConfig(f'omit lists more than {MAX_OMIT_ENTRIES} patterns')
    kept = []
    for pattern in entries:
        if len(pattern) > MAX_OMIT_LENGTH:
            raise UnsafeCoverageConfig(f'an omit pattern is longer than {MAX_OMIT_LENGTH} characters')
        if _MATCH_ALL.match(pattern):
            notes.append(f'Note: ignored match-everything omit pattern {safe_display(pattern)} from your coverage config')
            continue
        kept.append(pattern)
    return kept


def build_run_options(section: Mapping[str, Any]) -> Tuple[Dict[str, str], List[str]]:
    """Filter the user's `[run]` table to allow-listed keys; return (rc values, Notes)."""
    notes: List[str] = []
    values: Dict[str, str] = {}
    for key, raw in section.items():
        if key not in ALLOWED_KEYS:
            notes.append(f'Note: ignored [run] {safe_display(key)} from your coverage config (whole-project run)')
            continue
        if key == 'omit':
            continue
        _reject_nul(str(raw), key)
        if key in BOOL_KEYS:
            parsed = _parse_bool(raw)
            if parsed is None:
                notes.append(f'Note: ignored non-boolean [run] {safe_display(key)} from your coverage config')
                continue
            values[key] = 'true' if parsed else 'false'
            continue
        items = _split_list(raw)
        if any(not _LIST_ITEM.match(item) for item in items):
            raise UnsafeCoverageConfig(f'[run] {safe_display(key)} holds an unsupported value')
        if items:
            values[key] = '\n'.join(items)
    omit = _clean_omit(section.get('omit', []), notes)
    values['omit'] = '\n'.join(omit + list(STANDARD_OMIT_PATTERNS))
    values['data_file'] = '.coverage'
    return values, notes


def render_rc(values: Mapping[str, str]) -> str:
    """Serialise *values* as an rc file with RawConfigParser (no interpolation, no concatenation)."""
    parser = configparser.RawConfigParser()
    parser.add_section('run')
    for key, value in values.items():
        _reject_nul(value, key)
        parser.set('run', key, value)
    buffer = io.StringIO()
    buffer.write('# Generated by `via coverage run` for a whole-project run. Do not edit; regenerated every run.\n')
    parser.write(buffer)
    return buffer.getvalue()


def write_fallback_rc(project_root: str, environ: Mapping[str, str]) -> Tuple[Path, List[str]]:
    """Generate `.via/coveragerc` for a whole-project run; return (path, Notes)."""
    section, notes = read_user_run_section(project_root, environ)
    values, option_notes = build_run_options(section)
    path = write_via_file(project_root, (RC_FILE_NAME,), render_rc(values))
    return path, notes + option_notes
