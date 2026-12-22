"""Source-root validation and shared exclusions (Sprint 29, ADR-29-10, C9/C19).

TLDR:
    One pure validator for every measurement root, whether discovered from the
    index or typed on the command line, plus the exclusion list shared by the
    whole-project fallback and the report's module-coverage reader.
"""

import fnmatch
import json
import os
import posixpath
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Tuple

from via.core.safe_display import safe_display

WHOLE_PROJECT = '.'
MAX_ROOT_LENGTH = 4096
MAX_ROOTS = 64
_FORBIDDEN_CHARS = frozenset(',:=\\')
# Hard rule for every language and mode: no root, explicit or not, may name or contain these.
ALWAYS_EXCLUDED_SEGMENTS = frozenset({'node_modules', '.git', '.via'})
_FORBIDDEN_SEGMENTS = ALWAYS_EXCLUDED_SEGMENTS

# Directory patterns omitted from whole-project measurement (fixed literals).
STANDARD_OMIT_PATTERNS: Tuple[str, ...] = (
    'tests/*', '.venv/*', 'venv/*', 'node_modules/*', '.git/*', '.via/*',
    'build/*', 'dist/*', '*.egg-info/*', '.tox/*',
)
# The single list of directory names that are never production source (used by
# discovery, the whole-project fallback and the report's module-coverage reader).
NON_SOURCE_DIRS = frozenset({
    'tests', 'test', 'testing', '.venv', 'venv', 'env', 'node_modules', 'site-packages',
    'build', 'dist', '__pycache__', '.git', '.via', '.tox',
})
_DOTTED_NAME = re.compile(r'^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+$')


# Extensions of JS/TS source the importer reads and the body-range tightening understands.
JS_SOURCE_SUFFIXES = frozenset({'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts'})

INDEX_ROW_LIMIT = 200000


@dataclass
class DiscoveryResult:
    """Outcome of index-based source discovery (either language)."""

    roots: list[str] = field(default_factory=list)
    dropped: int = 0
    truncated: bool = False
    agent_skipped: int = 0  # JS files skipped only because they sit in a top-level agent folder (Note, ADR-30-2)


class InvalidSourceRoot(ValueError):
    """Raised when a source root is unsafe or unusable; the message never echoes the value."""


def is_excluded_path(rel_path: str) -> bool:
    """True when a project-relative POSIX path is in the standard exclusion set (any mode)."""
    dirs = [p for p in rel_path.replace('\\', '/').split('/') if p][:-1]
    if not dirs:
        return False
    return (
        dirs[0] in NON_SOURCE_DIRS
        or any((d.startswith('.') and d != '..') or d.endswith('.egg-info') for d in dirs)
    )


def is_in_python_roots(rel_path: str, roots: Optional[Iterable[str]]) -> bool:
    """True when a project-relative POSIX path lies under a Python source root (None or `.`: everywhere).

    A root may be a directory, a `.py` module (given with or without the suffix) or a dotted module name.
    """
    if roots is None:
        return True
    for root in roots:
        if root == WHOLE_PROJECT:
            return True
        names = {root, root + '.py'}
        if _DOTTED_NAME.match(root):
            dotted = root.replace('.', '/')
            names |= {dotted, dotted + '.py'}
        if any(rel_path == name or rel_path.startswith(name + '/') for name in names):
            return True
    return False


def _check_characters(value: str) -> None:
    if not value:
        raise InvalidSourceRoot('empty source root')
    if len(value) > MAX_ROOT_LENGTH:
        raise InvalidSourceRoot('source root too long')
    if value.startswith('-'):
        raise InvalidSourceRoot('source root must not start with "-"')
    for ch in value:
        if ch in _FORBIDDEN_CHARS or ch.isspace() or ch == '\x7f' or unicodedata.category(ch) in ('Cc', 'Cf', 'Zl', 'Zp'):
            raise InvalidSourceRoot('source root contains a forbidden character')
    if value.startswith('/'):
        raise InvalidSourceRoot('absolute source roots are not allowed')


def _check_segments(value: str) -> None:
    for segment in value.split('/'):
        if segment in ('', '.', '..'):
            raise InvalidSourceRoot('source root has an empty, "." or ".." segment')
        if segment in _FORBIDDEN_SEGMENTS:
            raise InvalidSourceRoot('source root names an excluded directory')


def _candidates(value: str) -> list[str]:
    options = [value, value + '.py']
    if _DOTTED_NAME.match(value):
        dotted = value.replace('.', '/')
        options += [dotted, dotted + '.py']
    return options


def validate_source_root(
    value: str, project_root: str, allow_whole_project: bool = False, language: str = 'python'
) -> str:
    """Validate one source root and return its normalised project-relative form.

    Rejects `..`, absolute paths, NUL, drive letters, `, : =`, whitespace, control
    characters and a leading `-`. The literal `.` is accepted only when
    *allow_whole_project* is set. The resolved path (symlinks followed) must be
    inside *project_root* and exist as a directory (Python roots may also be a
    `.py` module or a dotted module name; JS roots are directories only).
    """
    if allow_whole_project and value == WHOLE_PROJECT:
        return WHOLE_PROJECT
    _check_characters(value)
    if value.endswith('/') and not value.endswith('//'):
        value = value[:-1]
    _check_segments(value)
    root_real = os.path.realpath(project_root)
    options = [value] if language == 'javascript' else _candidates(value)
    for option in options:
        path = os.path.join(root_real, option)
        if not os.path.lexists(path):
            continue
        real = os.path.realpath(path)
        if os.path.commonpath([real, root_real]) != root_real:
            raise InvalidSourceRoot('source root resolves outside the project')
        if os.path.isdir(real) or (language == 'python' and os.path.isfile(real) and real.endswith('.py')):
            return value
        raise InvalidSourceRoot('source root is not a directory or module')
    raise InvalidSourceRoot('source root not found in the project')


# --- Python discovery (index-based, untrusted rows) ---------------------------------------------

def _read_package_dirs(db_path: Path) -> tuple[set[str], int, bool]:
    """Stream `__init__.py` paths from the index (read-only, bounded); return (dirs, dropped, truncated)."""
    uri = db_path.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    pkg_dirs: set[str] = set()
    dropped = 0
    seen = 0
    try:
        cursor = conn.execute(
            "SELECT path FROM files WHERE path LIKE ? ESCAPE '\\' OR path = ? LIMIT ?",
            ('%/\\_\\_init\\_\\_.py', '__init__.py', INDEX_ROW_LIMIT),
        )
        for (path,) in cursor:
            seen += 1
            if (
                not isinstance(path, str) or '\\' in path or '\x00' in path
                or path.startswith('/') or '..' in path.split('/')
            ):
                dropped += 1
                continue
            directory, _, name = path.rpartition('/')
            if name == '__init__.py':
                pkg_dirs.add(directory)
    finally:
        conn.close()
    return pkg_dirs, dropped, seen >= INDEX_ROW_LIMIT


def _top_level_python_roots(pkg_dirs: set[str]) -> list[str]:
    roots = []
    for pkg in pkg_dirs:
        parts = pkg.split('/') if pkg else []
        if not parts or any(
            part.startswith('.') or part.endswith('.egg-info') or part in NON_SOURCE_DIRS
            for part in parts
        ):
            continue
        if pkg.rpartition('/')[0] in pkg_dirs:
            continue
        roots.append(pkg)
    return sorted(roots)


def discover_source_packages_ex(project_root: str) -> DiscoveryResult:
    """Discover top-level Python packages from the via index, treating the index as untrusted.

    A package is a directory containing __init__.py; only roots (whose parent
    is not itself a package) are returned, since coverage includes subpackages
    automatically. Test dirs, virtualenvs, hidden dirs and build output are
    skipped. The index is opened read-only, at most INDEX_ROW_LIMIT rows are
    read, every candidate passes `validate_source_root` (symlinks out of the
    project are dropped) and at most MAX_ROOTS roots are returned.
    """
    root_real = os.path.realpath(project_root)
    db_path = Path(root_real) / ".via" / "index.db"
    if not db_path.is_file() or os.path.commonpath([os.path.realpath(db_path), root_real]) != root_real:
        return DiscoveryResult()
    try:
        pkg_dirs, dropped, truncated = _read_package_dirs(db_path)
    except sqlite3.Error:
        return DiscoveryResult()
    valid: list[str] = []
    candidates = _top_level_python_roots(pkg_dirs)
    for position, candidate in enumerate(candidates):
        if len(valid) >= MAX_ROOTS or position >= MAX_ROOTS * 4:
            dropped += len(candidates) - position
            break
        try:
            valid.append(validate_source_root(candidate, root_real))
        except InvalidSourceRoot:
            dropped += 1
    return DiscoveryResult(roots=valid, dropped=dropped, truncated=truncated)


def discover_source_packages(project_root: str) -> list[str]:
    """Return top-level Python package dirs (relative paths) found in the via index."""
    return discover_source_packages_ex(project_root).roots



# ---------------------------------------------------------------------------
# JavaScript / TypeScript roots (Task 2.2a, ADR-29-10, C19-C25)
# ---------------------------------------------------------------------------

JS_EXTENSIONS = ('.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts')
JS_FALLBACK_NOTE = (
    "Note: no JS sources auto-detected; measuring the whole project "
    "(use --source/--js-source to choose)"
)
# Test/coverage output folders that ship JS (Python coverage HTML, Playwright, Storybook): never source.
JS_OUTPUT_DIRS_EXTRA = frozenset({'htmlcov', 'playwright-report', 'test-results', 'storybook-static'})
JS_NON_SOURCE_DIRS = frozenset({
    'tests', 'test', '__tests__', 'e2e', '__mocks__', 'node_modules', 'dist', 'build', 'coverage',
    '.git', '.via', 'out', 'target',
}) | JS_OUTPUT_DIRS_EXTRA
# Agent and skill tool folders (ADR-30-2). `agents` is the only non-hidden member and is matched ONLY as the
# first path segment, so `src/agents/planner.js` (real application code) stays measured. The hidden members are
# already excluded by the hidden-directory rule; they are listed so the closed list is explicit and pinned.
AGENT_TOOL_DIRS = frozenset({
    'agents',
    '.agents', '.claude', '.codex', '.continue', '.cursor', '.gemini',
    '.windsurf', '.aider', '.roo', '.cline', '.kiro',
})
# via's own Vitest harness (shipped in via/data/js); matched by basename at any depth so it is excluded wherever
# the package is vendored. `js_runner.SETUP_NAME`/`WRAPPER_NAME` import these (one definition).
HARNESS_SETUP_NAME = 'via_vitest_setup.mjs'
HARNESS_WRAPPER_NAME = 'vitest.via.config.mjs'
HARNESS_RANGES_NAME = 'via_v8_ranges.mjs'
TOOL_HARNESS_FILES = frozenset({HARNESS_SETUP_NAME, HARNESS_WRAPPER_NAME, HARNESS_RANGES_NAME})
MAX_PATTERNS = 64
MAX_PATTERN_LENGTH = 256
MAX_TSCONFIG_BYTES = 256 * 1024
MAX_TSCONFIG_DEPTH = 32
MAX_EXTENDS_DEPTH = 5
_PATTERN_CHARS = re.compile(r'^[A-Za-z0-9_@.\-/*]+$')
_EXT_SEGMENT = re.compile(r'^\*\.[A-Za-z0-9]+$')
_TEST_FILE = re.compile(r'\.(test|spec)\.[^./]+$')
_CONFIG_FILE = re.compile(r'\.config\.[^./]+$')


@dataclass
class JsRootsResolution:
    """Final JS roots plus how they were chosen (`tag`) and any Notes to print."""

    roots: list[str] = field(default_factory=list)
    tag: str = ''
    whole_project: bool = False
    notes: list[str] = field(default_factory=list)


def _auto_excluded(parts: list[str], check_agents: bool = True) -> bool:
    """Auto-scope exclusion over path segments (the last one is the file name)."""
    if parts and parts[-1] in TOOL_HARNESS_FILES:
        return True
    if check_agents and len(parts) > 1 and parts[0] in AGENT_TOOL_DIRS:
        return True
    return any(p in JS_NON_SOURCE_DIRS or (p.startswith('.') and p != '..') for p in parts[:-1])


def is_js_auto_excluded(rel_path: str) -> bool:
    """True when auto scope (no explicit root) must not measure this project-relative POSIX path.

    The single implementation of the auto rules (ADR-30-2): a directory segment in `JS_NON_SOURCE_DIRS` or a
    hidden one, a top-level agent folder (`AGENT_TOOL_DIRS`, first segment only), or via's own harness files.
    `node_modules`, `.via`, `.git` and test-named files are separate hard rules no root bypasses.
    """
    return _auto_excluded([p for p in rel_path.split('/') if p])


def _basic_js_source(parts: list[str]) -> bool:
    """Extension and file-name rules shared by discovery: JS/TS, not a declaration, minified, test or config file."""
    if not parts or not parts[-1].endswith(JS_EXTENSIONS):
        return False
    name = parts[-1]
    return not (name.endswith('.d.ts') or name.endswith('.min.js') or _TEST_FILE.search(name) or _CONFIG_FILE.search(name))


def is_js_source_file(rel_path: str) -> bool:
    """True when a project-relative POSIX path is production JS/TS (not a test, config or build output)."""
    parts = [p for p in rel_path.split('/') if p]
    return _basic_js_source(parts) and not is_js_auto_excluded(rel_path)


def _skipped_by_agent_folder(rel_path: str) -> bool:
    """True when a JS source file is dropped from auto scope only because it sits in a top-level agent folder."""
    parts = [p for p in rel_path.split('/') if p]
    return (
        _basic_js_source(parts)
        and len(parts) > 1
        and parts[0] in AGENT_TOOL_DIRS
        and not parts[0].startswith('.')
        and not _auto_excluded(parts, check_agents=False)
    )


def _read_js_dirs(db_path: Path) -> tuple[set[str], int, bool, int]:
    """Stream JS/TS paths from the index (read-only, bounded); return (source dirs, dropped, truncated, agent_skipped)."""
    conn = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    dirs: set[str] = set()
    dropped = 0
    seen = 0
    agent_skipped = 0
    try:
        likes = ' OR '.join("path LIKE ? ESCAPE '\\'" for _ in JS_EXTENSIONS)
        cursor = conn.execute(
            f"SELECT path FROM files WHERE {likes} LIMIT ?",
            ([f'%{ext}' for ext in JS_EXTENSIONS] + [INDEX_ROW_LIMIT]),
        )
        for (path,) in cursor:
            seen += 1
            if (
                not isinstance(path, str) or '\\' in path or '\x00' in path
                or path.startswith('/') or '..' in path.split('/')
            ):
                dropped += 1
                continue
            if is_js_source_file(path) and '/' in path:
                dirs.add(path.rpartition('/')[0])
            elif _skipped_by_agent_folder(path):
                agent_skipped += 1
    finally:
        conn.close()
    return dirs, dropped, seen >= INDEX_ROW_LIMIT, agent_skipped


def _outermost(dirs: Iterable[str]) -> list[str]:
    wanted = set(dirs)

    def has_ancestor(directory: str) -> bool:
        index = directory.find('/')
        while index != -1:
            if directory[:index] in wanted:
                return True
            index = directory.find('/', index + 1)
        return False

    return sorted(d for d in wanted if not has_ancestor(d))


def discover_js_roots_ex(project_root: str) -> DiscoveryResult:
    """Discover JS/TS source directories from the via index, treating the index as untrusted (C20/C21)."""
    root_real = os.path.realpath(project_root)
    db_path = Path(root_real) / ".via" / "index.db"
    if not db_path.is_file() or os.path.commonpath([os.path.realpath(db_path), root_real]) != root_real:
        return DiscoveryResult()
    try:
        dirs, dropped, truncated, agent_skipped = _read_js_dirs(db_path)
    except sqlite3.Error:
        return DiscoveryResult()
    result = _validated(_outermost(dirs), root_real, dropped, truncated)
    result.agent_skipped = agent_skipped
    return result


def _validated(candidates: list[str], root_real: str, dropped: int, truncated: bool = False) -> DiscoveryResult:
    valid: list[str] = []
    for position, candidate in enumerate(candidates):
        if len(valid) >= MAX_ROOTS or position >= MAX_ROOTS * 4:
            dropped += len(candidates) - position
            break
        try:
            valid.append(validate_source_root(candidate, root_real, language='javascript'))
        except InvalidSourceRoot:
            dropped += 1
    return DiscoveryResult(roots=valid, dropped=dropped, truncated=truncated)


def _pattern_to_root(pattern: object, root_real: str, allow_star_tail: bool, base: str = '') -> tuple[str | None, str]:
    """Map one include pattern to a root dir. Returns (root, '') or (None, 'dropped'|'unsupported')."""
    if not isinstance(pattern, str) or not pattern or len(pattern) > MAX_PATTERN_LENGTH:
        return None, 'unsupported'
    if not _PATTERN_CHARS.match(pattern) or pattern.startswith('/'):
        return None, 'unsupported'
    text = pattern[2:] if pattern.startswith('./') else pattern
    segments = [s for s in text.split('/')]
    if any(s in ('', '.') for s in segments):
        return None, 'unsupported'
    if '..' in segments or any(s in JS_NON_SOURCE_DIRS for s in segments):
        return None, 'dropped'
    star_at = next((i for i, s in enumerate(segments) if '*' in s), None)
    if star_at is None:
        prefix = '/'.join(segments)
    else:
        tail = segments[star_at + 1:]
        tail_ok = not tail or (len(tail) == 1 and (_EXT_SEGMENT.match(tail[0]) or (allow_star_tail and tail[0] == '*')))
        if segments[star_at] != '**' or not tail_ok or star_at == 0:
            return None, 'unsupported'
        prefix = '/'.join(segments[:star_at])
    if base:
        prefix = posixpath.join(base, prefix)
    candidate = os.path.join(root_real, prefix)
    if os.path.isfile(candidate) and '/' in prefix:
        prefix = prefix.rpartition('/')[0]
    try:
        return validate_source_root(prefix, root_real, language='javascript'), ''
    except InvalidSourceRoot:
        return None, 'unsupported'


def parse_include_patterns(
    patterns: object, project_root: str, allow_star_tail: bool = False, label: str = 'coverage.include',
    base: str = '',
) -> tuple[list[str], list[str]]:
    """Turn include patterns into source roots using only the whitelisted shapes (C22).

    Patterns are relative to *base* (the project-relative directory of the JS
    project, `''` when it is the project root). Returns (roots, notes). Any
    pattern outside the whitelist makes the whole tier unusable (roots == []),
    so a partly understood list never under-measures.
    """
    notes: list[str] = []
    if not isinstance(patterns, list) or not patterns:
        return [], notes
    root_real = os.path.realpath(project_root)
    roots: list[str] = []
    unusable = False
    for pattern in patterns[:MAX_PATTERNS]:
        root, why = _pattern_to_root(pattern, root_real, allow_star_tail, base)
        if root is not None:
            if root not in roots:
                roots.append(root)
        elif why == 'dropped':
            notes.append(f"Note: ignoring {label} pattern naming tests, node_modules or '..': {safe_display(pattern)}")
        else:
            unusable = True
            notes.append(f"Note: {label} pattern not understood, falling through: {safe_display(pattern)}")
    if len(patterns) > MAX_PATTERNS:
        unusable = True
        notes.append(f"Note: more than {MAX_PATTERNS} {label} patterns, falling through")
    if unusable:
        return [], notes
    return _outermost(roots)[:MAX_ROOTS], notes


def path_matches_include(pattern: str, rel_path: str) -> bool:
    """Match a project-relative path against one whitelisted include pattern (no regex is built)."""
    if not _PATTERN_CHARS.match(pattern) or '..' in pattern.split('/'):
        return False
    text = pattern[2:] if pattern.startswith('./') else pattern
    segments = text.split('/')
    star_at = next((i for i, s in enumerate(segments) if '*' in s), None)
    if star_at is None:
        return rel_path == text or rel_path.startswith(text.rstrip('/') + '/')
    if segments[star_at] != '**':
        return False
    prefix = '/'.join(segments[:star_at])
    if prefix and not rel_path.startswith(prefix + '/'):
        return False
    tail = segments[star_at + 1:]
    if not tail or tail == ['*']:
        return True
    return len(tail) == 1 and fnmatch.fnmatchcase(posixpath.basename(rel_path), tail[0])


# --- tsconfig (C23) -----------------------------------------------------------------------------

def _string_end(text: str, start: int) -> int:
    """Index just past the string literal that opens at *start* (an escaped quote does not close it)."""
    j = start + 1
    while j < len(text) and text[j] != '"':
        j += 2 if text[j] == '\\' else 1
    return min(j + 1, len(text))


def _is_trailing_comma(text: str, comma_at: int) -> bool:
    j = comma_at + 1
    while j < len(text) and text[j] in ' \t\r\n':
        j += 1
    return j < len(text) and text[j] in '}]'


def strip_jsonc(text: str) -> str:
    """Remove `//` and `/* */` comments and trailing commas without touching string contents."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == '"':
            end = _string_end(text, i)
            out.append(text[i:end])
            i = end
        elif text.startswith('//', i):
            while i < n and text[i] not in '\r\n':
                i += 1
        elif text.startswith('/*', i):
            end = text.find('*/', i + 2)
            i = n if end < 0 else end + 2
        else:
            if not (text[i] == ',' and _is_trailing_comma(text, i)):
                out.append(text[i])
            i += 1
    return ''.join(out)


def _depth(value: object, limit: int) -> bool:
    """True when *value* nests at most *limit* levels (iterative on purpose: hostile input)."""
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > limit:
            return False
        children = item.values() if isinstance(item, dict) else item if isinstance(item, list) else ()
        stack.extend((child, depth + 1) for child in children)
    return True


def _load_tsconfig(path: str, root_real: str) -> dict | None:
    try:
        info = os.lstat(path)
        if not os.path.isfile(path) or info.st_size > MAX_TSCONFIG_BYTES:
            return None
        real = os.path.realpath(path)
        if os.path.commonpath([real, root_real]) != root_real:
            return None
        with open(real, encoding='utf-8') as handle:
            data = json.loads(strip_jsonc(handle.read()))
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) and _depth(data, MAX_TSCONFIG_DEPTH) else None


def _tsconfig_includes(path: str, root_real: str, chain: tuple[str, ...], notes: list[str]) -> list[str] | None:
    """Resolve `include` of one tsconfig (project-relative patterns), following in-root relative `extends`."""
    real = os.path.realpath(path)
    if real in chain or len(chain) >= MAX_EXTENDS_DEPTH:
        notes.append("Note: tsconfig extends chain is cyclic or deeper than 5; ignoring the rest")
        return None
    data = _load_tsconfig(real, root_real)
    if data is None:
        return None
    base_dir = posixpath.relpath(os.path.dirname(real), root_real).replace(os.sep, '/')
    include = data.get('include')
    if isinstance(include, list):
        resolved = []
        for entry in include[:MAX_PATTERNS]:
            if isinstance(entry, str):
                joined = posixpath.normpath(posixpath.join(base_dir, entry)) if base_dir != '.' else posixpath.normpath(entry)
                resolved.append(joined)
        return resolved
    extends = data.get('extends')
    if isinstance(extends, str):
        if extends.startswith(('./', '../')):
            return _tsconfig_includes(
                os.path.join(os.path.dirname(real), extends if extends.endswith('.json') else extends + '.json'),
                root_real, chain + (real,), notes,
            )
        notes.append(f"Note: ignoring tsconfig extends outside the project: {safe_display(extends)}")
    return None


def tsconfig_roots(project_root: str, js_dir: str = '') -> tuple[list[str], list[str]]:
    """Source roots from the JS project's `tsconfig.json` `include` (C23). Returns (roots, notes)."""
    root_real = os.path.realpath(project_root)
    path = os.path.join(root_real, js_dir, 'tsconfig.json')
    notes: list[str] = []
    if not os.path.isfile(path):
        return [], notes
    patterns = _tsconfig_includes(path, root_real, (), notes)
    if not patterns:
        return [], notes
    # include entries were already resolved to project-relative form by `_tsconfig_includes`
    roots, more = parse_include_patterns(patterns, root_real, allow_star_tail=True, label='tsconfig include')
    return roots, notes + more


# --- Precedence (ADR-29-10) ---------------------------------------------------------------------

def resolve_js_roots(
    project_root: str,
    explicit: list[str] | None = None,
    coverage_include: object = None,
    discover: Callable[[str], DiscoveryResult] = discover_js_roots_ex,
    js_dir: str = '',
) -> JsRootsResolution:
    """Choose JS roots: `--js-source` > vitest `coverage.include` > tsconfig `include` > index > whole project.

    *js_dir* is the project-relative directory of the JS project (`''` for the project root);
    `coverage.include` patterns are relative to it.
    """
    if explicit:
        return JsRootsResolution(explicit, '--js-source', whole_project=explicit == [WHOLE_PROJECT])
    notes: list[str] = []
    roots, more = parse_include_patterns(coverage_include, project_root, base=js_dir)
    notes += more
    if roots:
        return JsRootsResolution(roots, 'vitest coverage.include', notes=notes)
    roots, more = tsconfig_roots(project_root, js_dir)
    notes += more
    if roots:
        return JsRootsResolution(roots, 'tsconfig include', notes=notes)
    found = discover(project_root)
    if found.dropped:
        notes.append(
            f"Note: {found.dropped} discovered JS source root(s) were dropped "
            f"(invalid, unsafe or over the limit of {MAX_ROOTS})"
        )
    if found.truncated:
        notes.append(f"Note: index discovery was truncated at {INDEX_ROW_LIMIT} files; some JS source roots may be missing")
    if found.agent_skipped:
        notes.append(
            f"Note: skipped {found.agent_skipped} JS file(s) in agent folders (agents/); "
            "use --js-source to measure them"
        )
    if found.roots:
        return JsRootsResolution(found.roots, 'index', notes=notes)
    notes.append(JS_FALLBACK_NOTE)
    return JsRootsResolution([WHOLE_PROJECT], '', whole_project=True, notes=notes)
