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
from pathlib import Path
from typing import Callable, Dict, Iterable, Set
import argparse
import sys

import coverage

from .base import CommandHandlerABC
from .coverage_report import (
    DEFAULT_REPORT_PATH,
    DEFAULT_SLOW_THRESHOLD,
    generate_coverage_report,
)
from via.commands.test_languages import ADAPTERS
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.safe_display import safe_display
from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_finite_nonnegative,
    load_untrusted_json,
)
from via.db.store import DatabaseStore
from via.parsers.dart_parser import DartParser
from via.parsers.javascript_parser import JavaScriptParser
from via.parsers.markdown_parser import MarkdownParser
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry

TEST_SYMBOL_FILE_PATH = '<test>'
COVERAGE_ARTIFACT_FILE_PATH = '<coverage>'
TEST_RUNS_JSON_NAME = 'test_runs.json'
def _iter_symbol_ranges(parse_result) -> Iterable[tuple[str, str, str | None, int, int]]:
    """Yield (name, type, parent, start, end) tuples from a parse result."""
    for cls in parse_result.classes:
        yield (cls.name, 'class', None, cls.line_start, cls.line_end)
        for method in cls.methods:
            yield (method.name, 'method', cls.name, method.line_start, method.line_end)
    for func in parse_result.functions:
        yield (func.name, 'function', None, func.line_start, func.line_end)


def _test_id_from_context(context: str) -> str:
    """Strip coverage.py's dynamic-context phase suffix (e.g. '|run') from a context label."""
    return context.rsplit('|', 1)[0]


def _covered_lines_by_test(data_file: str) -> Dict[str, Dict[str, Set[int]]]:
    """Read a coverage.py data file and return test_id -> {rel_path: covered line numbers}.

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
                test_id = _test_id_from_context(context)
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


def _python_body_ranges(abs_path: Path) -> Dict[tuple[str, str, str | None], tuple[int, int]]:
    """Map Python (name, symbol_type, parent) -> executable body (start, end) lines.

    Prevents import-time `def` header execution (e.g. inside subprocesses or
    lazy imports) from falsely marking uncalled functions/methods as covered.
    """
    if abs_path.suffix not in ('.py', '.pyi'):
        return {}
    try:
        tree = ast.parse(abs_path.read_text(encoding='utf-8'))
    except (OSError, SyntaxError, UnicodeDecodeError):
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


_JS_BODY_SUFFIXES = frozenset({'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts'})
_JS_BODY_MAX_BYTES = 5 * 1024 * 1024
_JS_FUNCTION_VALUES = frozenset({'arrow_function', 'function', 'function_expression', 'generator_function'})
_js_body_parser = JavaScriptParser()


def _first_row(node) -> int:
    return node.start_point[0] + 1


def _last_row(node) -> int:
    return node.end_point[0] + 1


def _js_function_body_range(node) -> tuple[int, int] | None:
    """Executable body lines of one function-like node, or None when it has no executable body.

    A block body spans its first to its last statement (the `{` header line, a
    leading directive such as 'use strict', comments and the closing `}` line
    are excluded); an expression body (`x => x + 1`) spans the expression.
    """
    body = node.child_by_field_name('body')
    if body is None:
        return None
    if body.type != 'statement_block':
        return (_first_row(body), _last_row(body))
    statements = [child for child in body.named_children if child.type != 'comment']
    while (
        statements
        and statements[0].type == 'expression_statement'
        and statements[0].named_children
        and statements[0].named_children[0].type == 'string'
    ):
        statements.pop(0)  # directive prologue
    if not statements:
        return None
    return (_first_row(statements[0]), _last_row(statements[-1]))


def _record_js_range(ranges: Dict[tuple[str, str, str | None], tuple[int, int]], key, span) -> None:
    if span is None:
        return
    start, end = ranges.get(key, span)
    ranges[key] = (min(start, span[0]), max(end, span[1]))


def _node_name(node, content: bytes) -> str:
    return content[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _js_class_ranges(node, content: bytes, ranges) -> None:
    name_node = node.child_by_field_name('name')
    body = node.child_by_field_name('body')
    if name_node is None or body is None:
        return
    class_name = _node_name(name_node, content)
    for member in body.named_children:
        if member.type != 'method_definition':
            continue
        method_name = member.child_by_field_name('name')
        if method_name is not None:
            _record_js_range(
                ranges, (_node_name(method_name, content), 'method', class_name), _js_function_body_range(member)
            )


def _js_declaration_ranges(node, content: bytes, ranges) -> None:
    kind = node.type
    if kind in ('function_declaration', 'generator_function_declaration'):
        name_node = node.child_by_field_name('name')
        if name_node is not None:
            _record_js_range(ranges, (_node_name(name_node, content), 'function', None), _js_function_body_range(node))
    elif kind == 'class_declaration':
        _js_class_ranges(node, content, ranges)
    elif kind in ('lexical_declaration', 'variable_declaration'):
        for declarator in node.named_children:
            if declarator.type != 'variable_declarator':
                continue
            name_node = declarator.child_by_field_name('name')
            value = declarator.child_by_field_name('value')
            if name_node is None or value is None or value.type not in _JS_FUNCTION_VALUES:
                continue
            _record_js_range(
                ranges, (_node_name(name_node, content), 'function', None), _js_function_body_range(value)
            )


def _js_body_ranges(abs_path: Path) -> Dict[tuple[str, str, str | None], tuple[int, int]]:
    """Map JS/TS (name, symbol_type, parent) -> executable body (start, end) lines (ADR-29-2).

    V8 reports a function's header line and closing brace as executed whenever
    the function is merely defined or entered, and samples header lines
    inconsistently, so a raw line set would mark a never-called function
    covered. Linking against the *body* range instead means only statements
    inside the function count. Symbols are exactly those the JavaScript parser
    indexes: top-level function declarations, module-level `const f = () => ..`
    / `function` expressions, classes and their methods (also under `export`).
    Callbacks, nested functions, class field arrows and plain `const` globals
    are NOT symbols, so lines inside them count towards the enclosing symbol
    only; code outside any symbol is invisible to the safety net (understated
    coverage, by design). A function with an empty body has no executable line
    and keeps its whole span. Covers .js/.jsx/.mjs/.cjs/.ts/.tsx/.mts/.cts
    (the TSX grammar is chosen by extension).
    """
    if abs_path.suffix.lower() not in _JS_BODY_SUFFIXES:
        return {}
    try:
        if abs_path.stat().st_size > _JS_BODY_MAX_BYTES:
            return {}
        content = abs_path.read_bytes()
        tree = _js_body_parser.get_tree_sitter_parser(str(abs_path)).parse(content)
    except (OSError, ImportError, ValueError):
        return {}
    ranges: Dict[tuple[str, str, str | None], tuple[int, int]] = {}
    for node in tree.root_node.children:
        if node.type == 'export_statement':
            for child in node.children:
                _js_declaration_ranges(child, content, ranges)
        else:
            _js_declaration_ranges(node, content, ranges)
    return ranges


def _body_ranges(abs_path: Path) -> Dict[tuple[str, str, str | None], tuple[int, int]]:
    """Per-extension dispatch: Python via `ast`, JS/TS via tree-sitter, anything else has no tightening."""
    suffix = abs_path.suffix.lower()
    if suffix in ('.py', '.pyi'):
        return _python_body_ranges(abs_path)
    if suffix in _JS_BODY_SUFFIXES:
        return _js_body_ranges(abs_path)
    return {}


def _link_symbol_tests(
    store: DatabaseStore,
    symbol_id: int,
    start: int,
    end: int,
    tests_lines: Dict[str, Set[int]],
    get_test_symbol: Callable[[str], int],
) -> Set[str]:
    """Insert `covered-by` edges for tests hitting [start, end]; return covering test IDs."""
    covering: Set[str] = set()
    for test_id, lines in tests_lines.items():
        if any(start <= line <= end for line in lines):
            store.insert_relationship(symbol_id, get_test_symbol(test_id), 'covered-by')
            covering.add(test_id)
    return covering


def _link_file_covered_symbols(
    store: DatabaseStore,
    registry: ParserRegistry,
    file_path: str,
    tests_lines: Dict[str, Set[int]],
    get_test_symbol: Callable[[str], int],
) -> int:
    """Parse one file and insert `covered-by` edges for all covered symbols in it."""
    abs_path = Path(file_path).resolve()
    if not abs_path.exists():
        print(f"Warning: coverage path not found in project: {safe_display(file_path)}")
        return 0
    parser = registry.get_parser(str(abs_path))
    if parser is None:
        return 0
    parse_result = parser.parse(str(abs_path), abs_path.read_bytes())
    body_ranges = _body_ranges(abs_path)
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


def _link_covered_symbols(
    store: DatabaseStore,
    registry: ParserRegistry,
    covered_lines_by_test: Dict[str, Dict[str, Set[int]]],
    language: str = 'python',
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
            test_symbol_ids[test_id] = store.insert_symbol(
                symbol_name=test_id,
                symbol_type='test',
                file_path=TEST_SYMBOL_FILE_PATH,
                line_number=0,
                qualified_name=test_id,
                byte_offset=None,
                byte_length=None,
                parent_name=None,
                language=language,
            )
        return test_symbol_ids[test_id]

    imported = 0
    for file_path, tests_lines in lines_by_file_then_test.items():
        imported += _link_file_covered_symbols(
            store, registry, file_path, tests_lines, _test_symbol
        )
    return imported


MAX_TEST_RUNS_BYTES = 16 * 1024 * 1024
MAX_PYTHON_TEST_ID = 4096
_PYTHON_RUN_STATUSES = frozenset({'pass', 'fail', 'error', 'skip'})


def _validate_test_runs(payload: object) -> Dict[str, dict]:
    """Strict schema for `.via/test_runs.json` (C8): `{test_id: {status, duration_seconds, last_run_at}}`."""
    if not isinstance(payload, dict):
        raise UntrustedJsonError('unexpected structure')
    for test_id, run in payload.items():
        if not is_clean_string(test_id, MAX_PYTHON_TEST_ID) or not isinstance(run, dict):
            raise UntrustedJsonError('invalid test entry')
        if run.get('status') not in _PYTHON_RUN_STATUSES or not isinstance(run.get('status'), str):
            raise UntrustedJsonError('invalid status')
        if not is_finite_nonnegative(run.get('duration_seconds')):
            raise UntrustedJsonError('invalid duration')
        if not is_clean_string(run.get('last_run_at'), 64):
            raise UntrustedJsonError('invalid timestamp')
    return payload


def _load_test_runs(root: Path) -> Dict[str, dict]:
    """Validated runs from `.via/test_runs.json` (empty when absent or rejected, with a warning), before any DB write."""
    runs_file = root / ".via" / TEST_RUNS_JSON_NAME
    if not os.path.lexists(runs_file):
        return {}
    try:
        return _validate_test_runs(load_untrusted_json(runs_file, MAX_TEST_RUNS_BYTES))
    except UntrustedJsonError as exc:
        print(f"Warning: {TEST_RUNS_JSON_NAME} ignored: {safe_display(str(exc))}")
        return {}


def _import_test_runs(store: DatabaseStore, payload: Dict[str, dict], language: str = 'python') -> int:
    """Upsert test_runs rows from an already-validated `.via/test_runs.json` payload."""
    for test_id, run in payload.items():
        store.upsert_test_run(
            test_id=test_id,
            status=run['status'],
            duration_seconds=run['duration_seconds'],
            last_run_at=run['last_run_at'],
            language=language,
        )
    return len(payload)


def _build_registry() -> ParserRegistry:
    registry = ParserRegistry()
    registry.register(PythonParser())
    registry.register(MarkdownParser())
    registry.register(JavaScriptParser())
    registry.register(DartParser())
    return registry


def _warn_if_shrunk(store: DatabaseStore, language: str, new_test_count: int) -> None:
    """Warn (don't block: shrinking a suite or a subset run is legitimate) when an import covers far fewer tests.

    Scoped to *language* (ADR-29-5) so a partial run doesn't silently wipe
    per-test data for tests that weren't included.
    """
    previous_test_count = store.count_test_symbols(language)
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


def import_contexts(project_root: str, data_path: str, language: str = 'python') -> int:
    """Import per-test coverage from a coverage.py context data file as `covered-by`.

    Breaking change from the earlier `coverage import <coverage.xml>` command:
    `covered-by` now links to one synthetic symbol per test id instead of one
    blanket suite-level symbol, so callers get per-test attribution. Stale
    data from either the old aggregate import or a previous run of this
    command is cleared first so results never mix old and new semantics.
    Also imports per-test run metadata (status/duration/last-run) from
    .via/test_runs.json if the project's conftest.py wrote one.

    Stale-data clearing and the shrink warning are scoped to *language*
    (ADR-29-5): a Python import never touches JavaScript rows and vice versa.
    """
    root = Path(project_root).resolve()
    data_file = Path(data_path).resolve()
    db_path = root / ".via" / "index.db"

    if not data_file.exists():
        print(f"Error: Coverage data file not found: {safe_display(data_file)}")
        return EXIT_ERROR
    if not db_path.exists():
        print(f"Error: Database not found: {safe_display(db_path)}")
        return EXIT_ERROR

    covered_lines_by_test = _covered_lines_by_test(str(data_file))
    test_runs = _load_test_runs(root) if language == 'python' else {}  # validated before any DB write
    registry = _build_registry()

    with DatabaseStore(str(db_path), str(root)) as store:
        store.initialize_schema()
        _warn_if_shrunk(store, language, len(covered_lines_by_test))

        # Clean up stale data of THIS language only before writing new results
        # (cascade-deletes `covered-by` edges via the symbol_references FK), in
        # one transaction with the new rows so a failure leaves the DB unchanged.
        store.begin_transaction()
        try:
            if language == 'python':
                store.delete_symbols_by_file(COVERAGE_ARTIFACT_FILE_PATH)
            store.delete_test_symbols(language)
            store.clear_test_runs(language)
            imported = _link_covered_symbols(store, registry, covered_lines_by_test, language)
            runs_imported = _import_test_runs(store, test_runs, language)
            store.commit_transaction()
        except BaseException:
            store.rollback_transaction()
            raise

    print(f"Imported per-test covered-by relationships: {imported} across {len(covered_lines_by_test)} tests")
    print(f"Imported test run metadata: {runs_imported} tests")
    return EXIT_SUCCESS


def import_js_contexts(project_root: str, **kwargs) -> int:
    """Import the JavaScript per-test capture (`.via/js/cov`); see `coverage_js_import.import_js_contexts`."""
    from .coverage_js_import import import_js_contexts as _import  # lazy: that module imports this one

    return _import(project_root, **kwargs)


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
            "pytest_args", nargs=argparse.REMAINDER,
            help="Arguments after `--` are passed to pytest only, verbatim (e.g. -- tests/ -x)",
        )
        coverage_import = coverage_sub.add_parser(
            "import-contexts",
            help="Import per-test coverage from a coverage.py context data file (e.g. .coverage from pytest --cov-context=test)",
        )
        coverage_import.add_argument(
            "path", nargs="?", default=".coverage",
            help="Path to coverage.py data file (default: .coverage); ignored for --language javascript",
        )
        coverage_import.add_argument(
            "--language", choices=("python", "javascript"), default="python",
            help="Which language's capture to import: python reads the coverage.py file, javascript reads "
                 ".via/js (written by `via coverage run`); only that language's data is replaced "
                 "(default: python)",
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
            return run_pipeline(
                str(Path('.').resolve()),
                output_path=args.output,
                sources=args.source,
                slow_threshold=args.slow_threshold,
                pytest_args=extra,
                no_js=args.no_js,
                no_python=args.no_python,
                js_sources=args.js_source,
                slow_threshold_js=args.slow_threshold_js,
                js_args=args.js_arg or [],
                js_timeout=args.js_timeout,
            )
        if cmd == 'import-contexts':
            if args.language == 'javascript':
                return import_js_contexts(str(Path('.').resolve()))
            return import_contexts(str(Path('.').resolve()), args.path)
        if cmd == 'report':
            return generate_coverage_report(
                str(Path('.').resolve()),
                output_path=args.output,
                slow_threshold=args.slow_threshold,
                coverage_file=args.coverage_file,
            )
        print("Error: coverage requires a subcommand", file=sys.stderr)
        return EXIT_ERROR
