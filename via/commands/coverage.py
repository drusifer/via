"""Coverage import and report command for VIA (`via coverage report`).

TLDR:
    Imports coverage.py's per-test dynamic-context data (produced by
    `pytest --cov-context=test`) into VIA, linking covered symbols to a
    synthetic symbol per test id via `covered-by`. Also imports per-test run
    metadata (status/duration/last-run) from a JUnit XML report into the
    test_runs table. Replaces the earlier whole-suite `coverage.xml`
    import: `covered-by` now always means "covered by this specific test",
    not "covered by the suite as a whole".
"""

import ast
import hashlib
import json
import os
import sqlite3
from bisect import bisect_left
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Set
import argparse
import sys

import coverage

from .base import CommandHandlerABC
from .js_body_ranges import js_body_ranges
from .exclusions import JS_SOURCE_SUFFIXES
from .coverage_report import (
    DEFAULT_REPORT_PATH,
    DEFAULT_SLOW_THRESHOLD,
    DEFAULT_SLOW_THRESHOLD_JS,
    generate_coverage_report,
)
from . import coverage_inputs as inputs
from via.commands.test_languages import ADAPTERS
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import CORE_NOTE
from via.core.safe_display import safe_display
from via.core.untrusted_json import (
    UntrustedJsonError,
    read_file_under,
    read_regular_file,
)
from via.db.store import DatabaseStore, database_is_locked, test_runner_for_language
from via.parsers.default_registry import build_default_registry
from via.parsers.registry import ParserRegistry

PYTHON = 'python'
COVERAGE_ARTIFACT_FILE_PATH = '<coverage>'
MAX_LINK_SOURCE_BYTES = 10 * 1024 * 1024


def _iter_symbol_ranges(parse_result) -> Iterable[tuple[str, str, str | None, int, int]]:
    """Yield (name, type, parent, start, end) tuples from a parse result."""
    for cls in parse_result.classes:
        yield (cls.name, 'class', None, cls.line_start, cls.line_end)
        for method in cls.methods:
            yield (method.name, 'method', cls.name, method.line_start, method.line_end)
    for func in parse_result.functions:
        yield (func.name, 'function', getattr(func, 'parent_name', None), func.line_start, func.line_end)


def _covered_lines_by_test(data_file: str, groups: Set[str] = frozenset()) -> Dict[str, Dict[str, Set[int]]]:
    """Read a coverage.py data file and return test_id -> {rel_path: covered line numbers}.

    *groups*: see `inputs.context_test_id`.

    Lines recorded under the empty context (module-level execution outside any
    test, e.g. import time) are not attributable to a specific test and are
    skipped.
    """
    cov_data = coverage.CoverageData(basename=data_file)
    cov_data.read()

    by_test: Dict[str, Dict[str, Set[int]]] = {}
    for measured_file in cov_data.measured_files():
        contexts_by_line = cov_data.contexts_by_lineno(measured_file)
        for line_number, contexts in contexts_by_line.items():
            for context in contexts:
                if not context:
                    continue
                test_id = inputs.context_test_id(context, groups)
                file_lines = by_test.setdefault(test_id, {})
                file_lines.setdefault(measured_file, set()).add(line_number)
    return by_test


def _func_body_range(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    """Return (start, end) executable body line range, skipping def header & docstring."""
    body = node.body
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    end = node.end_lineno or node.lineno
    if not body:
        return (node.lineno, end)
    return (body[0].lineno, end)


def _python_body_ranges(
    abs_path: Path, content: bytes | None = None
) -> Dict[tuple[str, str, str | None], tuple[int, int]]:
    """Map Python (name, symbol_type, parent) -> executable body (start, end) lines.

    Prevents import-time `def` header execution (e.g. inside subprocesses or
    lazy imports) from falsely marking uncalled functions/methods as covered.
    """
    if abs_path.suffix not in ('.py', '.pyi'):
        return {}
    try:
        text = content.decode('utf-8') if content is not None else abs_path.read_text(encoding='utf-8')
        tree = ast.parse(text)
    except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
        return {}
    ranges: Dict[tuple[str, str, str | None], tuple[int, int]] = {}
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ranges[(stmt.name, 'function', None)] = _func_body_range(stmt)
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ranges[(item.name, 'method', stmt.name)] = _func_body_range(item)
    return ranges


def _body_ranges(
    abs_path: Path, content: bytes | None = None
) -> Dict[tuple[str, str, str | None], tuple[int, int]]:
    """Per-extension dispatch: Python via `ast`, JS/TS via tree-sitter, anything else has no tightening."""
    suffix = abs_path.suffix.lower()
    if suffix in ('.py', '.pyi'):
        return _python_body_ranges(abs_path, content)
    if suffix in JS_SOURCE_SUFFIXES:
        return js_body_ranges(abs_path, content)
    return {}


def _hits(lines, start: int, end: int) -> bool:
    if isinstance(lines, (set, frozenset)):
        return any(start <= line <= end for line in lines)
    index = bisect_left(lines, start)
    return index < len(lines) and lines[index] <= end


def _link_symbol_tests(
    store: DatabaseStore,
    symbol_id: int,
    start: int,
    end: int,
    tests_lines: Dict[str, Any],
    get_test_symbol: Callable[[str], int],
) -> Set[str]:
    """Insert `covered-by` edges for tests hitting [start, end]; return covering test IDs.

    A test's lines are a set (Python) or a sorted compact array (JavaScript).
    """
    covering: Set[str] = set()
    for test_id, lines in tests_lines.items():
        if _hits(lines, start, end):
            store.insert_relationship(symbol_id, get_test_symbol(test_id), 'covered-by')
            covering.add(test_id)
    return covering


def _read_source(file_path: str, abs_path: Path, root: str | None) -> bytes | None:
    """Bytes of one covered source file, or None (with a warning) when it cannot be read safely."""
    try:
        if root:
            return read_file_under(root, os.path.relpath(abs_path, root).replace(os.sep, '/'), MAX_LINK_SOURCE_BYTES)
        return read_regular_file(abs_path, MAX_LINK_SOURCE_BYTES)
    except UntrustedJsonError as exc:
        if str(exc) == 'file not found':
            print(f"Warning: coverage path not found in project: {safe_display(file_path)}")
        else:
            print(f"Warning: coverage path not readable ({safe_display(str(exc))}): {safe_display(file_path)}")
        return None


class CoverageSourceChangedError(ValueError):
    """A previously verified capture source no longer matches the bytes available to the linker."""


def _link_file_covered_symbols(
    store: DatabaseStore,
    registry: ParserRegistry,
    file_path: str,
    tests_lines: Dict[str, Any],
    get_test_symbol: Callable[[str], int],
    language: str = 'python',
    root: str | None = None,
    expected_source: bytes | None = None,
) -> int:
    """Parse one file and insert `covered-by` edges for all covered symbols in it.

    The file is read once, from the same descriptor that was checked (regular
    file, no symlink at the last component, size cap), and those bytes feed both
    the parser and the body-range analysis. JavaScript paths arrive already
    resolved and validated by the importer, so they are not resolved again.
    """
    is_js = language == 'javascript' and Path(file_path).is_absolute()
    abs_path = Path(file_path) if is_js else Path(file_path).resolve()
    content = _read_source(file_path, abs_path, root if is_js else None)
    if expected_source is not None and content != expected_source:
        raise CoverageSourceChangedError('verified coverage source changed before linking')
    if content is None:
        return 0
    parser = registry.get_parser(str(abs_path))
    if parser is None:
        return 0
    parse_result = parser.parse(str(abs_path), content)
    body_ranges = _body_ranges(abs_path, content)
    classes_with_methods = {cls.name for cls in parse_result.classes if cls.methods}
    class_covered_by: Dict[str, Set[str]] = {}
    deferred_classes: list[tuple[str, int]] = []
    imported = 0

    for name, symbol_type, parent, start, end in _iter_symbol_ranges(parse_result):
        symbol_id = store.get_symbol_id(name, symbol_type, str(abs_path), parent)
        if symbol_id is None:
            continue
        if symbol_type == 'class' and name in classes_with_methods and body_ranges:
            deferred_classes.append((name, symbol_id))
            continue
        match_start, match_end = body_ranges.get((name, symbol_type, parent), (start, end))
        covering = _link_symbol_tests(
            store, symbol_id, match_start, match_end, tests_lines, get_test_symbol
        )
        imported += len(covering)
        if symbol_type == 'method' and parent:
            class_covered_by.setdefault(parent, set()).update(covering)

    for cls_name, symbol_id in deferred_classes:
        for test_id in class_covered_by.get(cls_name, ()):
            store.insert_relationship(symbol_id, get_test_symbol(test_id), 'covered-by')
            imported += 1
    return imported


def link_covered_symbols(
    store: DatabaseStore,
    registry: ParserRegistry,
    covered_lines_by_test: Dict[str, Dict[str, Set[int]]],
    language: str = 'python',
    root: str | None = None,
    *,
    runner: str | None = None,
    expected_sources: Dict[str, bytes] | None = None,
) -> int:
    """Link symbols to the test(s) that cover them via `covered-by` and return the count.

    Iterates by FILE (parsing each exactly once) rather than by test, then
    checks which of that file's covering tests overlap each symbol's line
    range. The naive by-test loop re-parsed every covered file once per test
    (O(tests * files)) — at this project's own scale (1300+ tests) that took
    minutes; this is O(files) parses plus O(files * symbols) get_symbol_id
    lookups, with relationship inserts as the only O(tests * symbols) part,
    which is inherent (one edge per covered symbol-test pair).
    """
    # Invert test_id -> {file: lines} into file -> {test_id: lines}, so each
    # file is parsed once regardless of how many tests cover it.
    lines_by_file_then_test: Dict[str, Dict[str, Set[int]]] = {}
    for test_id, files in covered_lines_by_test.items():
        for file_path, lines in files.items():
            lines_by_file_then_test.setdefault(file_path, {})[test_id] = lines

    test_symbol_ids: Dict[str, int] = {}

    def _test_symbol(test_id: str) -> int:
        if test_id not in test_symbol_ids:
            test_symbol_ids[test_id] = store.get_or_create_test_symbol(
                test_id, language, runner if runner is not None else test_runner_for_language(language),
            )
        return test_symbol_ids[test_id]

    imported = 0
    for file_path, tests_lines in lines_by_file_then_test.items():
        imported += _link_file_covered_symbols(
            store, registry, file_path, tests_lines, _test_symbol, language, root,
            (expected_sources or {}).get(file_path),
        )
    return imported


def _import_test_runs(
    store: DatabaseStore, payload: Dict[str, dict], language: str = 'python', *, runner: str | None = None,
) -> int:
    """Upsert test_runs rows from validated per-test runs (JUnit); return rows written."""
    return sum(
        store.upsert_test_run(
            test_id=test_id,
            status=run['status'],
            duration_seconds=run['duration_seconds'],
            last_run_at=run['last_run_at'],
            language=language,
            runner=runner,
        )
        for test_id, run in payload.items()
    )


def report_import_failure(label: str, exc: BaseException) -> int:
    """Print a clean, escaped error for a failed (rolled back) import and return EXIT_ERROR."""
    detail = safe_display(str(exc) or type(exc).__name__, limit=300)
    text = str(exc).lower()
    if 'locked' in text or 'busy' in text:
        fix = "database is locked: stop `via mcp`/`via serve` and retry"
    elif 'readonly' in text or 'read-only' in text or 'unable to open' in text or 'permission' in text:
        fix = "make `.via/index.db` and its directory writable, then retry"
    else:
        fix = "re-run `via index .` and retry; the index was not changed"
    what = f"{label} import" if label else "import"
    print(f"Error: {what} failed, the index is unchanged: {detail}")
    print(f"Fix: {fix}")
    return EXIT_ERROR


def refresh_index(root: str) -> None:
    """Bring `.via/index.db` in line with the files on disk (same pass as `via index .`).

    The report reads the index, so it must never see deleted files or removed symbols.
    Creates the index when there is none yet.
    """
    from via.services.indexing import IndexingService

    db_path = Path(root) / '.via' / 'index.db'
    db_path.parent.mkdir(exist_ok=True)
    try:
        with DatabaseStore(str(db_path), root) as store:
            store.initialize_schema()
            IndexingService(store, build_default_registry()).index(root)
    except sqlite3.OperationalError as exc:
        if not database_is_locked(exc):
            raise  # a run is refreshing it right now: report on what is there


def warn_if_shrunk(
    store: DatabaseStore, language: str, new_test_count: int, *, runner: str | None = None,
) -> None:
    """Warn (don't block: shrinking a suite or a subset run is legitimate) when an import covers far fewer tests.

    Scoped to the collector so a partial run doesn't silently wipe
    per-test data for tests that weren't included.
    """
    previous_test_count = store.count_test_symbols(
        runner=runner if runner is not None else test_runner_for_language(language),
    )
    if previous_test_count <= 0 or new_test_count >= previous_test_count // 2:
        return
    if language == 'python':
        print(
            f"Warning: this import covers {new_test_count} tests, but "
            f"{previous_test_count} were previously tracked. Continuing "
            "will remove per-test data for tests not in this import. "
            "Re-run against the full suite's coverage file if that "
            "isn't intended."
        )
    else:
        label = ADAPTERS[language].name if language in ADAPTERS else language
        print(
            f"Warning: {label}: this import covers {new_test_count} tests, "
            f"{previous_test_count} were previously tracked. Continuing "
            f"will remove per-test data for {label} tests not in this import."
        )


def _read_coverage_input(
    data_file: Path,
    index: 'Dict[str, List[str]] | None' = None, unmatched: 'Set[str] | None' = None, groups: Set[str] = frozenset(),
) -> 'Dict[str, Dict[str, Set[int]]] | None':
    """Per-test covered lines from a coverage file, or None after printing one Missing block.

    A file that exists but cannot be used is reported with its own reason, never as "not found".
    Dotted unittest contexts are mapped to file ids (`inputs.dotted_to_test_id`); pytest ids pass
    through, and a mapped id never replaces one already present.
    """
    try:
        kind = inputs.coverage_file_kind(data_file)
        if kind == 'json':
            covered = inputs.covered_lines_from_json(data_file, groups)
        else:
            covered = _covered_lines_by_test(str(data_file), groups)
    except (inputs.InputError, coverage.CoverageException) as exc:
        detail = str(exc) if isinstance(exc, inputs.InputError) else f"{exc} ({data_file})"  # reason first: long paths get cut
        print(inputs.missing_coverage(detail).render())
        return None
    if not covered:
        print(inputs.missing_contexts(data_file, is_json=kind == 'json').render())
        return None
    mapped: Dict[str, Dict[str, Set[int]]] = {}
    for test_id, lines in covered.items():
        container, _, name = test_id.rpartition('.')
        new = test_id if not index or not container or '::' in test_id or '/' in test_id else \
            inputs.dotted_to_test_id(container, name, index, unmatched)
        mapped[test_id if new in mapped or (new != test_id and new in covered) else new] = lines
    return mapped


def _read_results_input(
    root: Path, junit_path: 'str | None',
    index: 'Dict[str, List[str]] | None' = None, unmatched: 'Set[str] | None' = None,
) -> 'Dict[str, dict] | None':
    """Per-test runs from an explicit or discovered JUnit report (none when there is no report).

    Returns None after printing the reason when the import must stop (a named report that is
    missing, unsafe or unreadable); prints a Note and returns what it has for non-blocking gaps.
    """
    junit_file = Path(os.path.abspath(junit_path)) if junit_path else inputs.find_input(root, inputs.JUNIT_CANDIDATES)
    if junit_path and not os.path.lexists(junit_file):
        print(inputs.missing_results(junit_file).render())
        return None
    try:
        runs = inputs.parse_junit(junit_file, index, unmatched) if junit_file else {}
    except inputs.InputError as exc:
        print(f"Error: {safe_display(exc)}")
        return None
    if not runs:
        note = inputs.missing_test_cases(junit_file) if junit_file else inputs.missing_results()
        print(note.render())
    return runs


def _add_shared_run_rows(covered: Dict[str, Any], test_runs: Dict[str, dict], groups: Set[str]) -> List[str]:
    """Give each group that has recorded setup lines one synthetic passing-or-failing run (duration 0).

    Returns the names of groups that have members but no recorded setup lines (native unittest). Only
    unittest `setUpClass`/`setUpModule` groups exist; pytest scoped fixtures and JS `beforeAll` keep
    today's behavior, and a group id is built only from an index-listed `file::Class`, never from a coverage name.
    """
    latest = max((run['last_run_at'] for run in test_runs.values()), default='')
    unmeasured = []
    for key in sorted(groups):
        prefix, group_id = key + '::', f'{key}::{inputs.SHARED_RUN}'
        if group_id in covered and test_runs and group_id not in test_runs:  # never overwrite an existing id (UT-S1)
            failed = any(run['status'] in ('fail', 'error') for test_id, run in test_runs.items() if test_id.startswith(prefix))
            test_runs[group_id] = {'status': 'fail' if failed else 'pass', 'duration_seconds': 0.0, 'last_run_at': latest}
        elif group_id not in covered and any(test_id.startswith(prefix) for test_id in covered):
            unmeasured.append(key.rpartition('::')[2])
    return unmeasured


def import_contexts(project_root: str, data_path: str, *, junit_path: str | None = None) -> int:
    """Import per-test Python coverage from a coverage.py context data file as `covered-by`.

    Inputs are standard files: a coverage.py `.coverage` file or `coverage json
    --show-contexts` output, plus an optional JUnit XML report (`junit_path`, or
    auto-discovered) for status/duration. Anything missing is reported with how
    to produce it (see `coverage_inputs`).

    Breaking change from the earlier `coverage import <coverage.xml>` command:
    `covered-by` now links to one synthetic symbol per test id instead of one
    blanket suite-level symbol, so callers get per-test attribution. Stale
    data from either the old aggregate import or a previous run of this
    command is cleared first so results never mix old and new semantics.
    Stale-data clearing and the shrink warning are scoped to the collector.
    """
    root = Path(project_root).resolve()
    # Explicit paths are made absolute but never resolved: resolving would follow a symlink
    # before the regular-file gate in `coverage_inputs` could refuse it.
    data_file = Path(os.path.abspath(data_path))
    db_path = root / ".via" / "index.db"

    if not os.path.lexists(data_file):
        print(inputs.missing_coverage(f"{data_file} not found").render())
        return EXIT_ERROR
    if not db_path.exists():
        print(f"Error: Database not found: {safe_display(db_path)}")
        return EXIT_ERROR

    index: Dict[str, List[str]] = {}  # path-segment suffix of each indexed .py file (no extension) -> paths, built once
    try:
        with DatabaseStore(str(db_path), str(root)) as store:
            store.initialize_schema()
            for file in store.get_all_files():
                parts = file['path'][:-3].split('/') if file['path'].endswith('.py') else []
                for start in range(len(parts)):
                    index.setdefault('/'.join(parts[start:]), []).append(file['path'])
            # unittest shared runs: `file::Class` per setUpClass, `file` per setUpModule (symbols hold absolute or relative paths)
            groups = {
                (os.path.relpath(path, root) if os.path.isabs(path) else path) + (f'::{parent}' if parent else '')
                for path, parent in store.conn.execute(
                    "SELECT file_path, parent_name FROM symbols WHERE (symbol_name = 'setUpClass' AND parent_name IS NOT NULL) "
                    "OR (symbol_name = 'setUpModule' AND parent_name IS NULL)"
                )
            }
    except sqlite3.Error as exc:
        return report_import_failure('', exc)

    unmatched: Set[str] = set()
    covered_lines_by_test = _read_coverage_input(data_file, index, unmatched, groups)
    if covered_lines_by_test is None:
        return EXIT_ERROR

    test_runs = _read_results_input(root, junit_path, index, unmatched)
    if test_runs is None:
        return EXIT_ERROR
    if unmatched:
        print(inputs.unmatched_names(unmatched).render())
    if unmeasured := _add_shared_run_rows(covered_lines_by_test, test_runs, groups):
        print(inputs.no_measurable_run(unmeasured).render())
    registry = build_default_registry()
    runner = test_runner_for_language(PYTHON)

    try:
        with DatabaseStore(str(db_path), str(root)) as store:
            store.initialize_schema()
            warn_if_shrunk(store, PYTHON, len(covered_lines_by_test), runner=runner)

            # Replace this collector's measured edges and results while keeping durable test evidence.
            try:
                store.begin_transaction()
                earlier_results = store.count_test_runs(runner=runner)
                store.delete_symbols_by_file(COVERAGE_ARTIFACT_FILE_PATH)
                store.clear_runner_covered_by(runner)
                store.clear_test_runs(runner=runner)
                imported = link_covered_symbols(
                    store, registry, covered_lines_by_test, PYTHON, runner=runner,
                )
                runs_imported = _import_test_runs(store, test_runs, PYTHON, runner=runner)
                store.prune_runner_test_symbols(runner)
                store.commit_transaction()
            except BaseException:
                store.rollback_transaction()
                raise
    except (sqlite3.Error, UnicodeError) as exc:
        return report_import_failure('', exc)

    print(f"Imported per-test covered-by relationships: {imported} across {len(covered_lines_by_test)} tests")
    print(f"Imported test run metadata: {runs_imported} tests")
    _note_removed_results(earlier_results, test_runs)
    return EXIT_SUCCESS


def _note_removed_results(earlier_results: int, test_runs: Dict[str, dict]) -> None:
    """A Python import with no results replaces (so removes) earlier ones; say so, since JUnit may have been forgotten."""
    if earlier_results and not test_runs:
        print(
            f"Note: removed {earlier_results} earlier test results (status/duration); this import had none. "
            "Add --junit PATH to restore them."
        )


def _import_playwright(root: Path, report: Path) -> int:
    """Import a Playwright JSON report as outcomes only (no assertion evidence); an unusable report is a Note."""
    from via.core.missing_inputs import playwright_not_imported

    from .playwright_results import import_playwright_results  # lazy: keeps the Python import light

    with DatabaseStore(str(root / '.via' / 'index.db'), str(root)) as store:
        store.initialize_schema()
        event = import_playwright_results(store, report)
    if event['status'] == 'complete':
        print(f"Imported Playwright results: {event['tests']} tests")
    else:
        print(playwright_not_imported(str(event.get('reason') or '')).render())
    return EXIT_SUCCESS


def _has_javascript(root: Path) -> bool:
    """True when the project shows any JavaScript or Playwright intent, so its Notes are worth printing."""
    from .js_detect import detect_javascript

    # `.via/js` alone is not evidence: `via install` creates it. A results file is, since only a run writes it.
    return (detect_javascript(root).vitest_intent or (root / '.via' / 'js' / 'results.json').exists()
            or any(root.glob('playwright.config.*')))


IMPORT_STAMP_KEY = 'last_import_stamp'


def _import_stamp(root: Path, files: List[Path]) -> tuple[str, str | None]:
    """(the state an import would read, the state of the last successful import).

    The state is each input file's size and mtime plus the code files the index holds: re-indexing a file drops its
    `covered-by` edges, so a change there means the data must be imported again. Only the languages that tests
    cover count; the report's own HTML output or a doc edit must not force an import.
    """
    db_path = root / '.via' / 'index.db'
    index_state, previous = [0, 0], None
    if db_path.exists():
        languages = list(ADAPTERS)
        with DatabaseStore(str(db_path), str(root)) as store:
            store.initialize_schema()
            index_state = list(store.conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(indexed_at), 0) FROM files "
                f"WHERE language IN ({','.join('?' * len(languages))})", languages,
            ).fetchone())
            previous = store.get_metadata(IMPORT_STAMP_KEY)
    parts = [[str(p), p.stat().st_size, p.stat().st_mtime_ns] for p in files] + [index_state]
    return hashlib.sha256(json.dumps(parts).encode('utf-8')).hexdigest(), previous


def _record_import_stamp(root: Path, stamp: str) -> None:
    (root / '.via').mkdir(exist_ok=True)
    with DatabaseStore(str(root / '.via' / 'index.db'), str(root)) as store:
        store.initialize_schema()
        store.set_metadata(IMPORT_STAMP_KEY, stamp)


def import_everything(project_root: str, path: str | None = None, junit_path: str | None = None) -> int:
    """Import every language's data it finds, then print every Missing/Note item in one block.

    Python: *path* or `.coverage`/`coverage.json` plus JUnit. JavaScript: `.via/js/cov` plus results.json.
    Playwright: `.via/js/playwright.json`. VIA validates inputs; it never judges coverage.
    """
    from via.core.missing_inputs import missing_js_setup, missing_playwright

    from .capture_install import how_to_run
    from .coverage_js_import import import_js_contexts  # lazy: that module imports this one
    from .js_detect import count_worker_files

    root = Path(project_root)
    guidance, steps, read = [], [], []
    python_file = path or inputs.find_input(root, inputs.COVERAGE_CANDIDATES)
    if python_file:
        steps.append(lambda: import_contexts(project_root, str(python_file), junit_path=junit_path))
        read += [Path(python_file), Path(junit_path) if junit_path else inputs.find_input(root, inputs.JUNIT_CANDIDATES)]
    else:
        guidance.append(inputs.missing_coverage())
    has_js = _has_javascript(root)
    js_dir = root / '.via' / 'js'
    if count_worker_files(js_dir):
        steps.append(lambda: import_js_contexts(project_root))
        read += [js_dir / 'results.json', *sorted((js_dir / 'cov').glob('*.json'))]
    elif has_js:
        guidance.append(missing_js_setup(how_to_run(project_root, 1)))
    playwright = js_dir / 'playwright.json'
    if playwright.is_file():
        steps.append(lambda: _import_playwright(root, playwright))
        read.append(playwright)
    elif has_js:
        guidance.append(missing_playwright(how_to_run(project_root, 2)))

    stamp, previous = _import_stamp(root, [p for p in read if p is not None and p.is_file()])
    if steps and stamp == previous:
        print("Imports are up to date: the inputs and the index are unchanged since the last import.")
        results = [EXIT_SUCCESS]
    else:
        results = [step() for step in steps]
        if steps and not any(results):
            _record_import_stamp(root, stamp)
    if guidance:
        print('\n\n'.join(item.render() for item in guidance))
    return EXIT_SUCCESS if results and not any(results) else EXIT_ERROR


class CoverageCommandHandler(CommandHandlerABC):
    """Handler for coverage command."""

    @classmethod
    def add_arguments(cls, parser: argparse.ArgumentParser):
        coverage_sub = parser.add_subparsers(dest="coverage_command")
        report_help = (
            "Re-index, import every language's per-test data it finds and say what is missing, then write one "
            "standalone HTML test quality report. Reads a coverage.py data file or `coverage json "
            "--show-contexts` output (pytest --cov-context=test) plus an optional JUnit XML report; Vitest data "
            "from .via/js (the `via:vitest` task); Playwright results from .via/js/playwright.json. " + CORE_NOTE
        )
        coverage_report = coverage_sub.add_parser("report", help=report_help, description=report_help)
        coverage_report.add_argument(
            "-o", "--output", default=DEFAULT_REPORT_PATH,
            help=f"Output HTML file path (default: {DEFAULT_REPORT_PATH})",
        )
        coverage_report.add_argument(
            "--slow-threshold", type=float, default=DEFAULT_SLOW_THRESHOLD,
            help=f"Duration threshold in seconds for slow tests (default: {DEFAULT_SLOW_THRESHOLD})",
        )
        coverage_report.add_argument(
            "--slow-threshold-js", type=float, default=DEFAULT_SLOW_THRESHOLD_JS,
            help=f"Duration threshold in seconds for slow JavaScript tests (default: {DEFAULT_SLOW_THRESHOLD_JS})",
        )
        coverage_report.add_argument(
            "--coverage-file", default=None,
            help="coverage.py data file (.coverage, written by pytest --cov-context=test) or `coverage json "
                 "--show-contexts` output (default: .coverage, then coverage.json)",
        )
        coverage_report.add_argument(
            "--junit", default=None,
            help="JUnit XML test report (e.g. from `pytest --junitxml=junit.xml`) for per-test status and "
                 "duration (default: auto-detect junit.xml, report.xml, test-results/junit.xml, ...)",
        )

    @classmethod
    def get_help(cls) -> str:
        return "Import per-test coverage data and generate the test quality HTML report"

    def run(self, args: argparse.Namespace) -> int:
        cmd = getattr(args, 'coverage_command', None)
        if cmd == 'report':
            root = str(Path('.').resolve())
            refresh_index(root)  # the import maps contexts onto symbols, so the index must be current first
            imported = import_everything(root, args.coverage_file, args.junit)
            if imported != EXIT_SUCCESS:
                return imported
            return generate_coverage_report(
                root,
                output_path=args.output,
                slow_threshold=args.slow_threshold,
                coverage_file=args.coverage_file or '.coverage',
                slow_threshold_js=args.slow_threshold_js,
            )
        print("Error: coverage requires a subcommand", file=sys.stderr)
        return EXIT_ERROR
