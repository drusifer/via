"""Coverage import support for VIA.

TLDR:
    Imports coverage.py's per-test dynamic-context data (produced by
    `pytest --cov-context=test`) into VIA, linking covered symbols to a
    synthetic symbol per test id via `covered-by`. Also imports per-test run
    metadata (status/duration/last-run) written by `via.pytest_plugin`
    into the test_runs table. Replaces the earlier whole-suite `coverage.xml`
    import: `covered-by` now always means "covered by this specific test",
    not "covered by the suite as a whole".
"""

import ast
import os
import sqlite3
from bisect import bisect_left
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Collection, Dict, Iterable, List, Set
import argparse
import sys

import coverage

from .base import CommandHandlerABC
from .js_body_ranges import js_body_ranges
from .source_roots import JS_SOURCE_SUFFIXES, InvalidSourceRoot, validate_source_root
from .coverage_report import (
    DEFAULT_REPORT_PATH,
    DEFAULT_SLOW_THRESHOLD,
    generate_coverage_report,
)
from . import coverage_inputs as inputs
from via.commands.test_languages import ADAPTERS
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import CORE_NOTE
from via.core.safe_display import safe_display
from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_finite_nonnegative,
    load_untrusted_json,
    read_file_under,
    read_regular_file,
)
from via.db.store import DatabaseStore, test_runner_for_language

if TYPE_CHECKING:
    from via.core.pytest_evidence import PytestEvidenceCapture
from via.parsers.dart_parser import DartParser
from via.parsers.javascript_parser import JavaScriptParser
from via.parsers.markdown_parser import MarkdownParser
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry

TEST_SYMBOL_FILE_PATH = '<test>'
COVERAGE_ARTIFACT_FILE_PATH = '<coverage>'
TEST_RUNS_JSON_NAME = 'test_runs.json'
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


MAX_TEST_RUNS_BYTES = 16 * 1024 * 1024
MAX_PYTHON_TEST_ID = 4096
_PYTHON_RUN_STATUSES = frozenset({'pass', 'fail', 'error', 'skip'})


def _valid_run(test_id: object, run: object) -> bool:
    return (
        is_clean_string(test_id, MAX_PYTHON_TEST_ID)
        and isinstance(run, dict)
        and isinstance(run.get('status'), str)
        and run['status'] in _PYTHON_RUN_STATUSES
        and is_finite_nonnegative(run.get('duration_seconds'))
        and is_clean_string(run.get('last_run_at'), 64)
    )


def _validate_test_runs(payload: object) -> tuple[Dict[str, dict], int]:
    """Schema for `.via/test_runs.json` (C8): `{test_id: {status, duration_seconds, last_run_at}}`.

    A document that is not an object is rejected whole; individual bad entries
    are skipped and counted so one odd outcome never discards the run history.
    """
    if not isinstance(payload, dict):
        raise UntrustedJsonError('unexpected structure')
    valid = {test_id: run for test_id, run in payload.items() if _valid_run(test_id, run)}
    return valid, len(payload) - len(valid)


def _load_test_runs(root: Path) -> Dict[str, dict]:
    """Validated runs from `.via/test_runs.json`, loaded before any DB write.

    A missing file gives no runs. A file that is a symlink, not a regular file,
    oversize or not JSON is refused with a warning (and gives no runs); bad
    entries in a good file are skipped and counted.
    """
    runs_file = root / ".via" / TEST_RUNS_JSON_NAME
    if not os.path.lexists(runs_file):
        return {}
    try:
        valid, ignored = _validate_test_runs(load_untrusted_json(runs_file, MAX_TEST_RUNS_BYTES))
    except UntrustedJsonError as exc:
        print(f"Warning: {TEST_RUNS_JSON_NAME} ignored: {safe_display(str(exc))}")
        return {}
    if ignored:
        print(f"Warning: {ignored} {TEST_RUNS_JSON_NAME} entries ignored: invalid test id or run data")
    return valid


def _import_test_runs(
    store: DatabaseStore, payload: Dict[str, dict], language: str = 'python',
    *, runner: str | None = None, attested_test_ids: Collection[str] = (),
) -> int:
    """Upsert test_runs rows from an already-validated `.via/test_runs.json` payload; return rows written."""
    return sum(
        store.upsert_test_run(
            test_id=test_id,
            status=run['status'],
            duration_seconds=run['duration_seconds'],
            last_run_at=run['last_run_at'],
            language=language,
            runner=runner,
            details={'requirements_attested': True} if test_id in attested_test_ids else None,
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


def build_registry() -> ParserRegistry:
    registry = ParserRegistry()
    registry.register(PythonParser())
    registry.register(MarkdownParser())
    registry.register(JavaScriptParser())
    registry.register(DartParser())
    return registry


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
    data_file: Path, require_contexts: bool = True,
    index: 'Dict[str, List[str]] | None' = None, unmatched: 'Set[str] | None' = None, groups: Set[str] = frozenset(),
) -> 'Dict[str, Dict[str, Set[int]]] | None':
    """Per-test covered lines from a coverage file, or None after printing one Missing block.

    A file that exists but cannot be used is reported with its own reason, never as "not found".
    With *require_contexts* False, a readable file with no per-test contexts yields `{}` silently
    (the managed `coverage run` still imports outcomes). Dotted unittest contexts are mapped to
    file ids (`inputs.dotted_to_test_id`); pytest ids pass through, and a mapped id never replaces one already present.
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
    if not covered and require_contexts:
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
    """Per-test runs from an explicit or discovered JUnit report (else legacy `.via/test_runs.json`).

    Returns None after printing the reason when the import must stop (a named report that is
    missing, unsafe or unreadable); prints a Note and returns what it has for non-blocking gaps.
    """
    junit_file = Path(os.path.abspath(junit_path)) if junit_path else inputs.find_input(root, inputs.JUNIT_CANDIDATES)
    if junit_path and not os.path.lexists(junit_file):
        print(inputs.missing_results(junit_file).render())
        return None
    try:
        runs = inputs.parse_junit(junit_file, index, unmatched) if junit_file else _load_test_runs(root)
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


def import_contexts(
    project_root: str, data_path: str, language: str = 'python',
    *, _pytest_evidence: 'PytestEvidenceCapture | None' = None, junit_path: str | None = None,
    require_contexts: bool = True,
) -> int:
    """Import per-test coverage from a coverage.py context data file as `covered-by`.

    Inputs are standard files: a coverage.py `.coverage` file or `coverage json
    --show-contexts` output, plus an optional JUnit XML report (`junit_path`, or
    auto-discovered) for status/duration. Anything missing is reported with how
    to produce it (see `coverage_inputs`).

    Breaking change from the earlier `coverage import <coverage.xml>` command:
    `covered-by` now links to one synthetic symbol per test id instead of one
    blanket suite-level symbol, so callers get per-test attribution. Stale
    data from either the old aggregate import or a previous run of this
    command is cleared first so results never mix old and new semantics.
    Also imports per-test run metadata (status/duration/last-run) from
    .via/test_runs.json if the project's conftest.py wrote one.

    Stale-data clearing and the shrink warning are scoped to the collector.
    Language controls source matching and selects the legacy collector.
    Standalone imports record outcomes without attesting requirements.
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
    covered_lines_by_test = _read_coverage_input(data_file, require_contexts, index, unmatched, groups)
    if covered_lines_by_test is None:
        return EXIT_ERROR

    test_runs: Dict[str, dict] = {}
    if language == 'python':
        loaded = _read_results_input(root, junit_path, index, unmatched)
        if loaded is None:
            return EXIT_ERROR
        test_runs = loaded
    if unmatched:
        print(inputs.unmatched_names(unmatched).render())
    if unmeasured := _add_shared_run_rows(covered_lines_by_test, test_runs, groups):
        print(inputs.no_measurable_run(unmeasured).render())
    attested = {
        test_id: outcome for test_id, outcome in test_runs.items()
        if _pytest_evidence is not None and _pytest_evidence.matches(outcome)
    }
    registry = build_registry()
    runner = test_runner_for_language(language)

    try:
        with DatabaseStore(str(db_path), str(root)) as store:
            store.initialize_schema()
            warn_if_shrunk(store, language, len(covered_lines_by_test), runner=runner)

            # Replace this collector's measured edges and results while keeping durable test evidence.
            try:
                store.begin_transaction()
                earlier_results = store.count_test_runs(runner=runner)
                if language == 'python':
                    store.delete_symbols_by_file(COVERAGE_ARTIFACT_FILE_PATH)
                store.clear_runner_covered_by(runner)
                store.clear_test_runs(runner=runner)
                imported = link_covered_symbols(
                    store, registry, covered_lines_by_test, language, runner=runner,
                )
                runs_imported = _import_test_runs(
                    store, test_runs, language, runner=runner, attested_test_ids=attested.keys(),
                )
                if attested:
                    from .requirement_evidence import record_pytest_requirements
                    record_pytest_requirements(store, attested)
                store.prune_runner_test_symbols(runner)
                store.commit_transaction()
            except BaseException:
                store.rollback_transaction()
                raise
    except (sqlite3.Error, UnicodeError) as exc:
        return report_import_failure('', exc)

    print(f"Imported per-test covered-by relationships: {imported} across {len(covered_lines_by_test)} tests")
    print(f"Imported test run metadata: {runs_imported} tests")
    _note_removed_results(language, earlier_results, test_runs)
    return EXIT_SUCCESS


def _note_removed_results(language: str, earlier_results: int, test_runs: Dict[str, dict]) -> None:
    """A Python import with no results replaces (so removes) earlier ones; say so, since JUnit may have been forgotten."""
    if language == 'python' and earlier_results and not test_runs:
        print(
            f"Note: removed {earlier_results} earlier test results (status/duration); this import had none. "
            "Add --junit PATH to restore them."
        )


def import_js_contexts(
    project_root: str,
    explicit_roots: list[str] | None = None,
    whole_project: bool = False,
) -> int:
    """Import the JavaScript per-test capture (`.via/js/cov`); see `coverage_js_import.import_js_contexts`."""
    from .coverage_js_import import import_js_contexts as _import  # lazy: that module imports this one

    return _import(project_root, explicit_roots=explicit_roots, whole_project=whole_project)


def _import_playwright(root: Path, report: Path) -> int:
    """Import a Playwright JSON report as outcomes only (no assertion evidence); an unusable report is a Note."""
    from via.core.missing_inputs import playwright_not_imported

    from .playwright_results import import_playwright_results  # lazy: keeps the Python import light

    with DatabaseStore(str(root / '.via' / 'index.db'), str(root)) as store:
        store.initialize_schema()
        event = import_playwright_results(store, report, scope='complete')
    if event['status'] == 'complete':
        print(f"Imported Playwright results: {event['tests']} tests")
    else:
        print(playwright_not_imported(str(event.get('reason') or '')).render())
    return EXIT_SUCCESS


def _has_javascript(root: Path) -> bool:
    """True when the project shows any JavaScript or Playwright intent, so its Notes are worth printing."""
    from .js_runner import detect_javascript

    # `.via/js` alone is not evidence: `via install` creates it. A results file is, since only a run writes it.
    return (detect_javascript(root).vitest_intent or (root / '.via' / 'js' / 'results.json').exists()
            or any(root.glob('playwright.config.*')))


def run_sources(project_root: str, flag: list[str] | None) -> list[str] | None:
    """The Python source: the `--source` flag as given, else the validated `[tool.via.coverage] source` (None if unset)."""
    from .capture_install import load_capture_config  # lazy: raises InvalidSourceRoot for an untrusted value

    return flag or load_capture_config(project_root)


def import_everything(
    project_root: str, path: str | None = None, junit_path: str | None = None, sources: list[str] | None = None,
) -> int:
    """Import every language's data it finds, then print every Missing/Note item in one block.

    Python: *path* or `.coverage`/`coverage.json` plus JUnit. JavaScript: `.via/js/cov` plus results.json.
    Playwright: `.via/js/playwright.json`. The Python source (*sources*, the CLI flag, else
    `[tool.via.coverage] source`) is validated before anything is imported; it never narrows the JavaScript
    import, which keeps its own scope. VIA validates inputs; it never judges coverage.
    """
    from via.core.missing_inputs import missing_js_setup, missing_playwright, missing_source

    from .capture_install import how_to_run
    from .js_runner import count_worker_files

    root = Path(project_root)
    try:
        source = [validate_source_root(v, project_root) for v in sources] if sources else run_sources(project_root, None)
    except InvalidSourceRoot as exc:
        print(f"Error: source is not usable: {exc}", file=sys.stderr)
        return EXIT_ERROR
    guidance, results = [], []
    if not source:
        guidance.append(missing_source())
    python_file = path or inputs.find_input(root, inputs.COVERAGE_CANDIDATES)
    if python_file:
        results.append(import_contexts(project_root, str(python_file), junit_path=junit_path))
    else:
        guidance.append(inputs.missing_coverage())
    has_js = _has_javascript(root)
    if count_worker_files(root / '.via' / 'js'):
        results.append(import_js_contexts(project_root))
    elif has_js:
        guidance.append(missing_js_setup(how_to_run(project_root, 1)))
    playwright = root / '.via' / 'js' / 'playwright.json'
    if playwright.is_file():
        results.append(_import_playwright(root, playwright))
    elif has_js:
        guidance.append(missing_playwright(how_to_run(project_root, 2)))
    if guidance:
        print('\n\n'.join(item.render() for item in guidance))
    return EXIT_SUCCESS if results and not any(results) else EXIT_ERROR


def _timeout_argument(text: str) -> float:
    """argparse type for `--js-timeout`: a finite number of seconds, clamped to 1 s .. 24 h."""
    from .js_runner import clamp_timeout  # lazy: keeps `via coverage import-contexts` free of the runner

    seconds = clamp_timeout(text)
    if seconds is None:
        raise argparse.ArgumentTypeError(f"invalid timeout {safe_display(text)!r}: use a finite number of seconds > 0")
    return seconds


class CoverageCommandHandler(CommandHandlerABC):
    """Handler for coverage command."""

    @classmethod
    def add_arguments(cls, parser: argparse.ArgumentParser):
        coverage_sub = parser.add_subparsers(dest="coverage_command")
        coverage_run = coverage_sub.add_parser(
            "run",
            help="Run the full analysis: index, pytest with per-test coverage, import, and HTML report",
        )
        coverage_run.add_argument(
            "-o", "--output", default=DEFAULT_REPORT_PATH,
            help=f"Output HTML file path (default: {DEFAULT_REPORT_PATH})",
        )
        from .coverage_run import (  # lazy: coverage_run imports this module
            DEFAULT_SLOW_THRESHOLD_JS,
            JS_SOURCE_HELP,
            RUN_EPILOG,
            SOURCE_HELP,
        )

        coverage_run.epilog = RUN_EPILOG
        coverage_run.formatter_class = argparse.RawDescriptionHelpFormatter

        coverage_run.add_argument(
            "--source", action="append", default=None, metavar="PKG",
            help=SOURCE_HELP,
        )
        coverage_run.add_argument(
            "--js-source", action="append", default=None, metavar="DIR",
            help=JS_SOURCE_HELP,
        )
        coverage_run.add_argument(
            "--slow-threshold", type=float, default=DEFAULT_SLOW_THRESHOLD,
            help=f"Duration threshold in seconds for slow Python tests (default: {DEFAULT_SLOW_THRESHOLD})",
        )
        coverage_run.add_argument(
            "--slow-threshold-js", type=float, default=DEFAULT_SLOW_THRESHOLD_JS,
            help=f"Duration threshold in seconds for slow JavaScript tests (default: {DEFAULT_SLOW_THRESHOLD_JS})",
        )
        coverage_run.add_argument(
            "--no-js", "--python-only", dest="no_js", action="store_true",
            help="Skip JavaScript (vitest) even when it is detected",
        )
        coverage_run.add_argument(
            "--no-python", "--js-only", dest="no_python", action="store_true",
            help="Skip Python (pytest); a missing JavaScript tool is then an error",
        )
        coverage_run.add_argument(
            "--js-arg", action="append", default=None, metavar="ARG",
            help="Extra argument for `vitest run` (repeatable, e.g. --js-arg tests/js/utils.test.js; "
                 "values starting with `-` need the `=` form: --js-arg=--bail)",
        )
        coverage_run.add_argument(
            "--js-timeout", type=_timeout_argument, default=None, metavar="SECONDS",
            help="Stop vitest after this many seconds (default: 600, or the VIA_JS_TIMEOUT environment variable)",
        )
        coverage_run.add_argument(
            "--playwright", action="store_true",
            help="Run local Playwright and report outcomes (without measuring browser code coverage)",
        )
        coverage_run.add_argument(
            "--playwright-js", action="store_true",
            help="Run Playwright with JavaScript coverage for the VIA Chromium pilot cases",
        )
        coverage_run.add_argument(
            "pytest_args", nargs=argparse.REMAINDER,
            help="Arguments after `--` are passed to pytest only, verbatim (e.g. -- tests/ -x)",
        )
        import_help = (
            "Import every language's per-test data it finds and say what is missing: a coverage.py data "
            "file or `coverage json --show-contexts` output (pytest --cov-context=test) plus an optional "
            "JUnit XML report; Vitest data from .via/js (the `via:vitest` task); Playwright results from "
            ".via/js/playwright.json. " + CORE_NOTE
        )
        coverage_import = coverage_sub.add_parser("import-contexts", help=import_help, description=import_help)
        coverage_import.add_argument(
            "path", nargs="?", default=None,
            help="coverage.py data file (.coverage, written by pytest --cov-context=test) or `coverage json "
                 "--show-contexts` output (default: .coverage, then coverage.json). "
                 + CORE_NOTE,
        )
        coverage_import.add_argument(
            "--junit", default=None,
            help="JUnit XML test report (e.g. from `pytest --junitxml=junit.xml`) for per-test status and "
                 "duration (default: auto-detect junit.xml, report.xml, test-results/junit.xml, ...)",
        )
        coverage_import.add_argument(
            "--source", action="append", default=None, metavar="PKG",
            help="Source root for the JavaScript import (repeatable; default: [tool.via.coverage] source "
                 "in pyproject.toml, written by `via install`)",
        )
        coverage_report = coverage_sub.add_parser(
            "report",
            help="Generate a standalone HTML test quality report (slow, low-coverage, and overlapping tests)",
        )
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
            "--coverage-file", default=".coverage",
            help="Optional coverage.py file for branch-arc overlap analysis (default: .coverage)",
        )

    @classmethod
    def get_help(cls) -> str:
        return "Import per-test coverage data and generate test quality HTML reports"

    def run(self, args: argparse.Namespace) -> int:
        cmd = getattr(args, 'coverage_command', None)
        if cmd == 'run':
            from .coverage_run import run_pipeline  # lazy: coverage_run imports this module

            extra = [a for a in args.pytest_args if a != '--']
            try:
                sources = run_sources(str(Path('.').resolve()), args.source)
            except InvalidSourceRoot as exc:
                print(f"Error: source is not usable: {exc}", file=sys.stderr)
                return EXIT_ERROR
            return run_pipeline(
                str(Path('.').resolve()),
                output_path=args.output,
                sources=sources,
                slow_threshold=args.slow_threshold,
                pytest_args=extra,
                no_js=args.no_js,
                no_python=args.no_python,
                js_sources=args.js_source,
                slow_threshold_js=args.slow_threshold_js,
                js_args=args.js_arg or [],
                js_timeout=args.js_timeout,
                playwright=args.playwright,
                playwright_js=args.playwright_js,
            )
        if cmd == 'import-contexts':
            return import_everything(str(Path('.').resolve()), args.path, args.junit, args.source)
        if cmd == 'report':
            return generate_coverage_report(
                str(Path('.').resolve()),
                output_path=args.output,
                slow_threshold=args.slow_threshold,
                coverage_file=args.coverage_file,
                slow_threshold_js=args.slow_threshold_js,
            )
        print("Error: coverage requires a subcommand", file=sys.stderr)
        return EXIT_ERROR
