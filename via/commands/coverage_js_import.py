"""Import the JavaScript per-test capture into the index (Sprint 29, Task 3.2; C8, C9a, C12, C21).

TLDR:
    `import_js_contexts` reads the worker artifacts Vitest wrote under
    `.via/js/cov/` (plus `results.json`) and turns them into `covered-by`
    edges and `test_runs` rows through the language-agnostic
    `link_covered_symbols` linker. Everything under `.via/` is written by the
    project under test, so it is untrusted: every file goes through the C8
    hardened loader and a strict schema, every coverage path through the C9a
    validator, and every source root is re-validated here (C21) instead of
    trusting the capture-side pruning. ALL validation happens before the first
    database write, and the writes are one transaction, so a rejected bundle
    leaves the database unchanged. Only JavaScript rows are cleared (ADR-29-5).
"""

import json
import os
import re
import sqlite3
import stat
import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.safe_display import safe_display
from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_encodable,
    is_finite_nonnegative,
    is_int_in,
    load_untrusted_json,
    parse_untrusted_json,
)
from via.db.store import DatabaseStore

from . import coverage as _coverage
from .js_runner import COV_DIR_NAME, RESULTS_NAME, ROOTS_NAME
from .source_roots import (
    ALWAYS_EXCLUDED_SEGMENTS,
    JS_SOURCE_SUFFIXES,
    MAX_ROOTS,
    WHOLE_PROJECT,
    InvalidSourceRoot,
    is_js_auto_excluded,
    parse_include_patterns,
    validate_source_root,
)

LANGUAGE = 'javascript'
RUNNER = 'vitest'
FOOTER_METADATA_KEY = 'js_import_footer'  # the report shows these lines in its footer
FOOTER_METADATA_LINES = 10
ENV_ROOTS = 'VIA_JS_ROOTS'

MAX_WORKER_BYTES = 16 * 1024 * 1024
MAX_AGGREGATE_BYTES = 256 * 1024 * 1024
MAX_WORKER_FILES = 5000
MAX_TESTS_PER_FILE = 200_000
MAX_TEST_ID = 1024
MAX_FILES_PER_TEST = 5000
MAX_LINES_PER_TEST = 200_000
MAX_TOTAL_TESTS = 1_000_000  # across all worker files; the bundle is rejected beyond it
MAX_TOTAL_LINES = 20_000_000  # line numbers across all worker files (held as 4-byte arrays)
MAX_LINE_NUMBER = 10_000_000
MAX_PATH_LENGTH = 4096
MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_ROOTS_BYTES = 1024 * 1024
ROOTS_DEPTH = 3
MAX_ROOT_STRING = 1024
MAX_JSON_DEPTH = 8

WORKER_NAME = re.compile(r'[0-9]+-[0-9a-f]+\.json')
TEST_FILE = re.compile(r'\.(test|spec)\.[cm]?[jt]sx?$')
ALWAYS_EXCLUDED = ALWAYS_EXCLUDED_SEGMENTS
SOURCE_SUFFIXES = JS_SOURCE_SUFFIXES
WORKER_STATUSES = frozenset({'pass', 'fail', 'skip', 'todo'})
_DRIVE_LETTER = re.compile(r'^[A-Za-z]:')
_RESULT_STATUS = {
    'passed': 'pass', 'failed': 'fail', 'skipped': 'skip', 'pending': 'skip', 'todo': 'skip', 'disabled': 'skip',
}


class BundleRejected(Exception):
    """The whole artifact bundle is unusable; `reason` is printable and `fix` an optional next step."""

    def __init__(self, reason: str, fix: Optional[str] = None):
        super().__init__(reason)
        self.fix = fix


@dataclass
class TestRecord:
    """One validated test from a worker file or results.json."""

    __test__ = False

    test_id: str
    status: str
    duration: float
    lines: Dict[str, 'array[int]'] = field(default_factory=dict)  # sorted unique line numbers, 4 bytes each


@dataclass
class ImportRoots:
    """Validated source roots (relative POSIX); `roots is None` means no restriction beyond the exclusions."""

    roots: Optional[List[str]] = None
    dropped: int = 0
    notes: List[str] = field(default_factory=list)


# --- C9a: coverage-path validation ---------------------------------------------------------------

def _character_problem(value: str) -> Optional[str]:
    if '\x00' in value:
        return 'NUL in path'
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return 'control character in path'
    if not is_encodable(value):
        return 'undecodable character in path'
    if '\\' in value:
        return 'backslash in path'
    return None


def check_coverage_path(value: object) -> Optional[str]:
    """Pure check run before any filesystem access; returns a rejection reason or None when acceptable."""
    if not isinstance(value, str) or not value:
        return 'empty or non-string path'
    if len(value) > MAX_PATH_LENGTH:
        return 'path too long'
    problem = _character_problem(value)
    if problem:
        return problem
    if value.startswith('/'):
        return 'absolute path'
    if _DRIVE_LETTER.match(value):
        return 'drive-letter path'
    segments = value.split('/')
    if '' in segments:
        return 'empty path segment'
    if any(segment in ('.', '..') for segment in segments):
        return '"." or ".." segment'
    return None


def _under_roots(rel: str, roots: Optional[List[str]]) -> bool:
    return roots is None or any(rel == r or rel.startswith(r + '/') for r in roots)


def _excluded_by_location(parts: List[str], rel: str, roots: Optional[List[str]]) -> Optional[str]:
    if any(p in ALWAYS_EXCLUDED for p in parts) or TEST_FILE.search(rel):
        return 'excluded file'
    if roots is None and is_js_auto_excluded(rel):
        return 'excluded directory'
    if not _under_roots(rel, roots):
        return 'outside the source roots'
    return None


def _regular_source_file(candidate: str) -> Optional[str]:
    try:
        info = os.lstat(candidate)
    except OSError:
        return 'missing file'
    if not stat.S_ISREG(info.st_mode):
        return 'not a regular file'
    return 'file too large' if info.st_size > MAX_SOURCE_BYTES else None


def resolve_covered_file(root_real: str, value: str, roots: Optional[List[str]]) -> tuple[Optional[str], Optional[str]]:
    """Resolve one validated-looking coverage path to `(absolute path, POSIX relative key)`.

    Returns `(None, reason)` for anything outside the project, not a regular
    file, over the size cap, of an unsupported extension, inside an excluded
    directory or outside the validated roots. Nothing outside *root_real* is
    ever opened.
    """
    if any(s in ALWAYS_EXCLUDED for s in value.split('/')):
        return None, 'excluded directory'
    if Path(value).suffix.lower() not in SOURCE_SUFFIXES:
        return None, 'unsupported extension'
    candidate = os.path.realpath(os.path.join(root_real, value))
    try:
        if os.path.commonpath([root_real, candidate]) != root_real:
            return None, 'resolves outside the project'
    except ValueError:
        return None, 'resolves outside the project'
    rel = os.path.relpath(candidate, root_real).replace(os.sep, '/')
    reason = _excluded_by_location(rel.split('/'), rel, roots) or _regular_source_file(candidate)
    return (None, reason) if reason else (candidate, rel)


# --- C21: roots ----------------------------------------------------------------------------------

def _validate_roots(values: Iterable[object], root: str, whole_ok: bool) -> tuple[list[str], int]:
    kept: list[str] = []
    dropped = 0
    for value in values:
        try:
            if not is_clean_string(value, MAX_ROOT_STRING):
                raise InvalidSourceRoot('bad root')
            kept.append(validate_source_root(value, root, allow_whole_project=whole_ok, language=LANGUAGE))
        except InvalidSourceRoot:
            dropped += 1
    return kept, dropped


def _string_list(document: object, max_items: int = MAX_ROOTS) -> Optional[list]:
    if not isinstance(document, list) or len(document) > max_items:
        return None
    return document if all(isinstance(v, str) for v in document) else None


ROOTS_FIX = 'give existing project directories, e.g. VIA_JS_ROOTS=\'["src"]\', or run `via coverage run` to capture again'


def resolve_import_roots(
    root: str,
    explicit_roots: Optional[List[str]] = None,
    whole_project: bool = False,
    rel_dir: str = '',
    env: Optional[Dict[str, str]] = None,
) -> ImportRoots:
    """Roots the importer applies, re-validated here whatever the capture side did (C21).

    Precedence: the run's own roots (`explicit_roots`, taken from the run
    context), then `VIA_JS_ROOTS`, then `.via/js/roots.json`'s `coverage_include`
    patterns (parsed by the whitelist in `parse_include_patterns`). `whole_project`
    (or a lone `.`) means no restriction beyond the standard exclusions. Invalid
    roots among valid ones are dropped and counted; roots that were GIVEN but of
    which none is usable fail closed (BundleRejected, nothing is replaced), for
    all three sources. An unreadable `roots.json` is not a hint at all and is
    ignored with a Note.
    """
    env = os.environ if env is None else env
    result = ImportRoots()
    if whole_project:
        return result
    if explicit_roots:
        values, origin = list(explicit_roots)[:MAX_ROOTS], 'the run context'
        result.dropped += max(0, len(explicit_roots) - MAX_ROOTS)
    elif env.get(ENV_ROOTS):
        values, origin = _env_roots(env[ENV_ROOTS]), ENV_ROOTS
    else:
        patterns = _roots_json_patterns(root, result)
        if not patterns:
            return result
        roots, notes = parse_include_patterns(patterns, root, base=rel_dir)
        result.notes.extend(notes)
        if not roots:
            raise BundleRejected(f'no usable source root in .via/js/roots.json ({len(patterns)} pattern(s) given)', ROOTS_FIX)
        result.roots = roots
        return result
    if values == [WHOLE_PROJECT]:
        return result
    roots, dropped = _validate_roots(values, root, whole_ok=False)
    result.dropped += dropped
    if not roots:
        raise BundleRejected(f'no usable source root in {origin} ({len(values)} given)', ROOTS_FIX)
    result.roots = roots
    return result


def _env_roots(raw: str) -> list:
    try:
        values = _string_list(parse_untrusted_json(raw[:MAX_ROOTS_BYTES], max_depth=ROOTS_DEPTH))
    except UntrustedJsonError:
        values = None
    if not values:
        raise BundleRejected(f'{ENV_ROOTS} is not a non-empty list of at most {MAX_ROOTS} strings', ROOTS_FIX)
    return values


def _roots_json_patterns(root: str, result: ImportRoots) -> Optional[list]:
    path = Path(root) / '.via' / 'js' / ROOTS_NAME
    if not os.path.lexists(path):
        return None
    try:
        document = load_untrusted_json(path, MAX_ROOTS_BYTES, max_depth=ROOTS_DEPTH)
    except UntrustedJsonError as exc:
        result.dropped += 1
        result.notes.append(f'{ROOTS_NAME} ignored: {exc}')
        return None
    patterns = document.get('coverage_include') if isinstance(document, dict) else None
    if patterns is None:
        return None
    values = _string_list(patterns)
    if values is None or any(not is_clean_string(v, MAX_ROOT_STRING) for v in values):
        raise BundleRejected(f'no usable source root in .via/js/{ROOTS_NAME}: coverage_include is malformed', ROOTS_FIX)
    return values


def is_javascript_test_id(test_id: str) -> bool:
    """`<project-relative JS/TS test file>::<title>`; ids of this shape can never be a pytest node id (S-K)."""
    path, separator, _ = test_id.partition('::')
    return bool(separator) and check_coverage_path(path) is None and Path(path).suffix.lower() in SOURCE_SUFFIXES


# --- C8: worker files ----------------------------------------------------------------------------

def _validate_lines(value: object) -> Dict[str, 'array[int]']:
    if not isinstance(value, dict) or len(value) > MAX_FILES_PER_TEST:
        raise UntrustedJsonError('lines is not an object of at most 5000 files')
    lines: Dict[str, 'array[int]'] = {}
    total = 0
    for path, numbers in value.items():
        if not isinstance(numbers, list):
            raise UntrustedJsonError('line numbers are not a list')
        total += len(numbers)
        if total > MAX_LINES_PER_TEST:
            raise UntrustedJsonError('more than 200000 lines for one test')
        if not all(is_int_in(n, 1, MAX_LINE_NUMBER) for n in numbers):
            raise UntrustedJsonError('line number out of range or not an integer')
        lines[path] = array('I', sorted(set(numbers)))
    return lines


def _validate_worker_document(document: object) -> List[TestRecord]:
    if not isinstance(document, dict) or not isinstance(document.get('tests'), list):
        raise UntrustedJsonError('unexpected structure')
    tests = document['tests']
    if len(tests) > MAX_TESTS_PER_FILE:
        raise UntrustedJsonError('too many tests in one file')
    records: List[TestRecord] = []
    seen: Set[str] = set()
    for entry in tests:
        if not isinstance(entry, dict):
            raise UntrustedJsonError('test entry is not an object')
        test_id = entry.get('test_id')
        if not is_clean_string(test_id, MAX_TEST_ID) or not is_javascript_test_id(test_id):
            raise UntrustedJsonError('invalid test id')
        if test_id in seen:
            raise UntrustedJsonError('duplicate test id')
        seen.add(test_id)
        status = entry.get('status')
        if not isinstance(status, str) or status not in WORKER_STATUSES:
            raise UntrustedJsonError('invalid status')
        duration = entry.get('duration')
        if not is_finite_nonnegative(duration):
            raise UntrustedJsonError('invalid duration')
        records.append(TestRecord(test_id, status, float(duration), _validate_lines(entry.get('lines', {}))))
    return records


@dataclass
class Capture:
    """Everything read from the artifact directory, validated, with the reasons for anything skipped."""

    records: Dict[str, TestRecord] = field(default_factory=dict)
    ignored: List[str] = field(default_factory=list)  # one reason per ignored worker file
    notes: List[str] = field(default_factory=list)


def _list_worker_files(cov_dir: Path) -> List[os.DirEntry]:
    try:
        entries = [e for e in os.scandir(cov_dir) if WORKER_NAME.fullmatch(e.name)]
    except OSError:
        raise BundleRejected('the .via/js/cov directory cannot be read') from None
    if len(entries) > MAX_WORKER_FILES:
        raise BundleRejected(f'more than {MAX_WORKER_FILES} worker files')
    entries.sort(key=lambda e: e.name)
    total = 0
    for entry in entries:
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        total += info.st_size if stat.S_ISREG(info.st_mode) else 0
    if total > MAX_AGGREGATE_BYTES:
        raise BundleRejected(f'worker files total more than {MAX_AGGREGATE_BYTES} bytes')
    return entries


def load_worker_files(cov_dir: Path) -> Capture:
    """Load and validate every `<pid>-<hex>.json` (C8, C12); invalid files are skipped and reported."""
    capture = Capture()
    total_lines = 0
    for entry in _list_worker_files(cov_dir):
        try:
            records = _validate_worker_document(load_untrusted_json(entry.path, MAX_WORKER_BYTES, MAX_JSON_DEPTH))
        except UntrustedJsonError as exc:
            capture.ignored.append(str(exc))
            continue
        clash = next((r.test_id for r in records if r.test_id in capture.records), None)
        if clash is not None:
            capture.ignored.append('duplicate test id across worker files')
            continue
        capture.records.update((r.test_id, r) for r in records)
        total_lines += sum(len(numbers) for r in records for numbers in r.lines.values())
        if len(capture.records) > MAX_TOTAL_TESTS:
            raise BundleRejected(f'more than {MAX_TOTAL_TESTS} tests in the worker files')
        if total_lines > MAX_TOTAL_LINES:
            raise BundleRejected(f'more than {MAX_TOTAL_LINES} line numbers in the worker files')
    return capture


def load_results(js_dir: Path, root_real: str) -> tuple[List[TestRecord], Optional[str]]:
    """Tests from Vitest's JSON report (status/duration for tests no worker saw); `(records, ignored reason)`."""
    path = js_dir / RESULTS_NAME
    if not os.path.lexists(path):
        return [], None
    try:
        document = load_untrusted_json(path, MAX_WORKER_BYTES, MAX_JSON_DEPTH)
    except UntrustedJsonError as exc:
        return [], f'{RESULTS_NAME}: {exc}'
    files = document.get('testResults') if isinstance(document, dict) else None
    if not isinstance(files, list):
        return [], f'{RESULTS_NAME}: unexpected structure'
    prefix = root_real.rstrip('/') + '/'
    records: List[TestRecord] = []
    for file_result in files[:MAX_WORKER_FILES]:
        name = file_result.get('name') if isinstance(file_result, dict) else None
        results = file_result.get('assertionResults') if isinstance(file_result, dict) else None
        if not isinstance(name, str) or not name.startswith(prefix) or not isinstance(results, list):
            continue
        rel = name[len(prefix):]
        if check_coverage_path(rel) is not None:
            continue
        counts: Dict[str, int] = {}
        for item in results[:MAX_TESTS_PER_FILE]:
            record = _result_record(rel, item, counts)
            if record is not None:
                records.append(record)
    return records, None


def _result_record(rel: str, item: object, counts: Dict[str, int]) -> Optional[TestRecord]:
    if not isinstance(item, dict):
        return None
    title, ancestors = item.get('title'), item.get('ancestorTitles')
    if not isinstance(title, str) or not isinstance(ancestors, list) or not all(isinstance(a, str) for a in ancestors):
        return None
    base = f"{rel}::{' > '.join([*ancestors, title])}"
    counts[base] = counts.get(base, 0) + 1  # same `#n` rule as the capture side
    test_id = base if counts[base] == 1 else f'{base}#{counts[base]}'
    status = _RESULT_STATUS.get(item.get('status')) if isinstance(item.get('status'), str) else None
    if status is None or not is_clean_string(test_id, MAX_TEST_ID) or not is_javascript_test_id(test_id):
        return None
    duration_ms = item.get('duration')
    seconds = duration_ms / 1000.0 if is_finite_nonnegative(duration_ms) else 0.0
    return TestRecord(test_id, status, seconds)


def merge_results(capture: Capture, results: List[TestRecord]) -> None:
    """Add tests only Vitest's report knows (skipped suites, files that failed to load); a reported failure wins."""
    for record in results:
        known = capture.records.get(record.test_id)
        if known is None:
            capture.records[record.test_id] = record
        elif record.status == 'fail':
            known.status = 'fail'


# --- the import ----------------------------------------------------------------------------------

def _footer(capture: Capture, roots: ImportRoots, paths_ignored: int, results_reason: Optional[str]) -> List[str]:
    lines: List[str] = []
    if capture.ignored:
        reasons = '; '.join(sorted(set(capture.ignored)))
        lines.append(f'{len(capture.ignored)} worker files ignored: {safe_display(reasons, limit=300)}')
    if results_reason:
        lines.append(f'{safe_display(results_reason, limit=200)} (ignored)')
    if roots.dropped:
        lines.append(f'{roots.dropped} source root(s) ignored: invalid')
    lines.extend(safe_display(note, limit=300) for note in roots.notes)
    if paths_ignored:
        lines.append(f'{paths_ignored} coverage path(s) ignored: invalid, unsafe or outside the source roots')
    return lines


def _merge_lines(first: 'array[int]', second: 'array[int]') -> 'array[int]':
    return array('I', sorted(set(first) | set(second)))


def _resolve_paths(
    capture: Capture, root_real: str, roots: Optional[List[str]]
) -> tuple[Dict[str, Dict[str, 'array[int]']], int]:
    """Validate every coverage path once; return `{test_id: {absolute path: lines}}` and the ignored count."""
    resolved: Dict[str, Optional[str]] = {}
    ignored: Set[str] = set()
    by_test: Dict[str, Dict[str, 'array[int]']] = {}
    for record in capture.records.values():
        files: Dict[str, 'array[int]'] = {}
        for raw, lines in record.lines.items():
            if raw not in resolved:
                resolved[raw] = None
                if check_coverage_path(raw) is None:
                    absolute, _ = resolve_covered_file(root_real, raw, roots)
                    resolved[raw] = absolute
                if resolved[raw] is None:
                    ignored.add(raw)
            absolute = resolved[raw]
            if absolute is not None and lines:
                files[absolute] = _merge_lines(files[absolute], lines) if absolute in files else lines
        if files:
            by_test[record.test_id] = files
    return by_test, len(ignored)


def _check_via_dirs(root: Path) -> Path:
    """`<root>/.via/js` must be real directories (never links); returns the cov directory."""
    current = root
    for name in ('.via', 'js', COV_DIR_NAME):
        current = current / name
        try:
            info = os.lstat(current)
        except OSError:
            raise BundleRejected('no JavaScript capture found (run `via coverage run` first)') from None
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise BundleRejected(f'refusing {name}: not a plain directory')
    return current


def import_js_contexts(
    project_root: str,
    explicit_roots: Optional[List[str]] = None,
    whole_project: bool = False,
    rel_dir: str = '',
) -> int:
    """Import `.via/js/cov/*.json` as JavaScript `covered-by` edges and `test_runs` rows.

    *explicit_roots* / *whole_project* are the run's final roots from the
    pipeline context (auto-mode capture is unpruned, so the importer applies
    them); without them `VIA_JS_ROOTS` and `roots.json` are consulted. Only
    Vitest data is replaced. A bundle with no valid test, or one over the
    size/count caps, is rejected with the database unchanged.
    """
    root = Path(project_root).resolve()
    root_real = str(root)
    db_path = root / '.via' / 'index.db'
    if not db_path.exists():
        print(f'Error: Database not found: {safe_display(db_path)}')
        return EXIT_ERROR
    try:
        cov_dir = _check_via_dirs(root)
        capture = load_worker_files(cov_dir)
        worker_test_ids = set(capture.records)
        results, results_reason = load_results(cov_dir.parent, root_real)
        merge_results(capture, results)
        roots = resolve_import_roots(root_real, explicit_roots, whole_project, rel_dir)
        covered_by_test, paths_ignored = _resolve_paths(capture, root_real, roots.roots)
        if not capture.records:
            reason = (
                f"no valid worker file ({'; '.join(sorted(set(capture.ignored)))})"
                if capture.ignored else 'the capture holds no tests'
            )
            raise BundleRejected(reason)
    except BundleRejected as exc:
        print(f'Error: JavaScript import rejected, the index is unchanged: {safe_display(str(exc), limit=300)}')
        if exc.fix:
            print(f'Fix: {safe_display(exc.fix, limit=300)}')
        return EXIT_ERROR
    footer = _footer(capture, roots, paths_ignored, results_reason)

    registry = _coverage.build_registry()
    stamp = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())
    try:
        with DatabaseStore(str(db_path), root_real) as store:
            store.initialize_schema()
            _coverage.warn_if_shrunk(store, LANGUAGE, len(covered_by_test), runner=RUNNER)
            try:
                store.begin_transaction()
                store.clear_runner_covered_by(RUNNER)
                store.clear_test_runs(runner=RUNNER)
                imported = _coverage.link_covered_symbols(
                    store, registry, covered_by_test, LANGUAGE, root=root_real, runner=RUNNER,
                )
                written = sum(
                    store.upsert_test_run(
                        record.test_id, 'skip' if record.status == 'todo' else record.status,
                        record.duration, stamp, language=LANGUAGE, runner=RUNNER,
                        details={'symbol_capture': record.test_id in worker_test_ids},
                    )
                    for record in capture.records.values()
                )
                if written < len(capture.records):
                    footer.append(
                        f'{len(capture.records) - written} test id(s) ignored: '
                        'already recorded for another runner or language'
                    )
                store.set_metadata(FOOTER_METADATA_KEY, json.dumps(footer[:FOOTER_METADATA_LINES]))
                store.prune_runner_test_symbols(RUNNER)
                store.commit_transaction()
            except BaseException:
                store.rollback_transaction()
                raise
    except (sqlite3.Error, UnicodeError) as exc:
        return _coverage.report_import_failure('JavaScript', exc)
    print(
        f'Imported JavaScript per-test covered-by relationships: {imported} across {len(covered_by_test)} tests'
    )
    print(f'Imported JavaScript test run metadata: {written} tests')
    for line in footer:
        print(line)
    return EXIT_SUCCESS


__all__ = [
    'BundleRejected', 'Capture', 'ImportRoots', 'TestRecord', 'check_coverage_path', 'import_js_contexts',
    'load_results', 'load_worker_files', 'merge_results', 'resolve_covered_file', 'resolve_import_roots',
]
