"""Standard-format coverage inputs for `via coverage import-contexts`.

TLDR:
    VIA never has to run a project's tests. It reads files the project's own
    tooling already writes: a coverage.py data file (`.coverage`) or
    `coverage json --show-contexts` output for per-test line coverage, and a
    JUnit XML report (`pytest --junitxml`) for per-test status and duration.
    Every file is untrusted input: size-capped, regular non-symlink files only
    (checked before any open, including the content sniff), no XML DTDs or
    entities in any encoding. Residual risk: a `.coverage` file is a SQLite
    database that coverage.py/SQLite parse after VIA's regular-file and size
    check, so a hostile database is parsed by SQLite itself, and the file could
    be swapped between the check and coverage.py's own open. When something VIA
    needs is absent, `MissingInput` says what is missing and how to produce it.
"""

import time
import xml.etree.ElementTree as ET  # nosec B405 - DOCTYPE/ENTITY declarations are rejected before parsing
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set
from xml.parsers import expat  # nosec B407 - used only to reject DOCTYPE/ENTITY, never to build a tree

from via.core.missing_inputs import HOW_COVERAGE, HOW_COVERAGE_CI, HOW_COVERAGE_JSON, HOW_JUNIT, MissingInput
from via.core.safe_display import safe_display, safe_display_list
from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_finite_nonnegative,
    load_untrusted_json,
    read_prefix,
    read_regular_file,
)

COVERAGE_CANDIDATES = ('.coverage', 'coverage.json')
JUNIT_CANDIDATES = (
    'junit.xml', 'report.xml', 'junitxml.xml', 'test-results/junit.xml',
    'reports/junit.xml', 'build/test-results/junit.xml', '.via/junit.xml',
)
MAX_COVERAGE_JSON_BYTES = 256 * 1024 * 1024
MAX_COVERAGE_DB_BYTES = 1024 * 1024 * 1024
MAX_JUNIT_BYTES = 128 * 1024 * 1024
MAX_JUNIT_TESTS = 500_000
MAX_JUNIT_MARKUP = 1_500_000  # '<' characters; ElementTree costs ~250 bytes per element, so this bounds memory near 400 MB
MAX_JSON_LINE_DIGITS = 9
MAX_TEST_ID = 4096
MAX_CLASSNAME_PARTS = 32


class InputError(ValueError):
    """A supplied file cannot be used; `str(error)` is safe to print."""


def missing_coverage(detail: Optional[str] = None) -> MissingInput:
    """*detail* says what happened to a file the user named; None means nothing was found by discovery."""
    where = safe_display(detail) if detail else "no coverage file found; looked for " + ", ".join(COVERAGE_CANDIDATES)
    return MissingInput(
        what=f"per-test coverage data ({where})",
        why="VIA maps tests to the code they exercise; that needs coverage recorded per test (coverage.py dynamic contexts).",
        how=HOW_COVERAGE,
        also=HOW_COVERAGE_CI,
    )


def missing_contexts(path: Path, is_json: bool = False) -> MissingInput:
    return MissingInput(
        what=f"per-test contexts in {safe_display(path)}",
        why="the file has line coverage but no test is recorded against any line, so VIA cannot say which test covers what.",
        how=HOW_COVERAGE_JSON if is_json else HOW_COVERAGE,
        also='' if is_json else HOW_COVERAGE_CI,
    )


def missing_results(searched: Optional[Path] = None) -> MissingInput:
    """No results found by discovery is a Note; a `--junit` path that does not exist is a blocking Missing."""
    if searched is not None:
        return MissingInput(
            what=f"test results ({safe_display(searched)} not found)",
            why="you named this JUnit XML report, so VIA stops rather than import without the status and duration it holds.",
            how=HOW_JUNIT,
        )
    tried = ", ".join(JUNIT_CANDIDATES[:3]) + f" and {len(JUNIT_CANDIDATES) - 3} more"
    return MissingInput(
        what=f"imported coverage without pass/fail or duration (no JUnit XML report found; tried {tried})",
        why="VIA records status and duration per test from a JUnit XML report; slow-test and failing-test views stay empty without it.",
        how=HOW_JUNIT + "   (or pass an existing report with --junit PATH)\n"
            "unittest: pip install unittest-xml-reporting, then python -m xmlrunner discover --output-file junit.xml",
        blocking=False,
    )


def missing_test_cases(path: Path) -> MissingInput:
    """A JUnit report was found and parsed but holds no test cases."""
    return MissingInput(
        what=f"imported coverage without pass/fail or duration (no test cases in {safe_display(path)})",
        why="the report parsed but lists no tests, so there is no status or duration to attach; slow-test and failing-test views stay empty.",
        how=HOW_JUNIT + "   (or pass a report that lists tests with --junit PATH)",
        blocking=False,
    )


def unmatched_names(names: Iterable[str]) -> MissingInput:
    """AC1: dotted test names that match no indexed file, or several; VIA does not guess."""
    names = sorted(names)
    return MissingInput(
        what=f"{len(names)} test name{'s' if len(names) != 1 else ''} not matched to a test file ({safe_display_list(names)})",
        why="a dotted name `a.b.Class.test` must match exactly one indexed file (`a/b.py`). Unmatched: no indexed test file "
            "ends that way. Ambiguous: two files end the same way. VIA kept these names as they are, without a file id.",
        how="unmatched: run discovery from the project root (python -m unittest discover -t .) so names carry the package path.\n"
            "ambiguous: rename one of the two files, or run unittest from the project root. Then re-import.",
        blocking=False,
        repair=True,
    )


def no_measurable_run(names: Iterable[str]) -> MissingInput:
    """AC6: a class with setUpClass/setUpModule whose setup lines the coverage file cannot attribute."""
    return MissingInput(
        what=f"no measurable run for {safe_display_list(sorted(names))}",
        why="the setup lines landed in the empty coverage context, so VIA cannot say which test run they belong to.",
        how="run the same tests under pytest with --cov-context=test, or record setup in its own context.",
        blocking=False,
        repair=True,
    )


SHARED_RUN = '[shared run]'  # last segment of the id of a group row: `file::Class::[shared run]`


def context_test_id(context: str, groups: Set[str]) -> str:
    """Test id of a coverage context label; the `|setup` lines of a grouped class or module go to its group row.

    *groups* holds `file::Class` (setUpClass) and `file` (setUpModule) from the index. Only a
    `|setup` phase is routed: a member keeps its own `run` and `teardown` lines, and an id the
    index does not list as a group is returned as it was.
    """
    base, _, phase = context.rpartition('|')
    if not base:
        return context
    file, *rest = base.split('::')
    if phase == 'setup' and len(rest) >= 2 and f'{file}::{rest[0]}' in groups:
        return f'{file}::{rest[0]}::{SHARED_RUN}'
    if phase == 'setup' and rest and file in groups:
        return f'{file}::{SHARED_RUN}'
    return base


def find_input(root: Path, candidates) -> Optional[Path]:
    """First existing regular, non-symlink candidate under *root*."""
    for name in candidates:
        path = root / name
        if path.is_file() and not path.is_symlink():
            return path
    return None


def coverage_file_kind(path: Path) -> str:
    """'json' or 'sqlite' by content (coverage.py's own `.coverage` is SQLite, never `{`), not extension.

    The sniff goes through the same no-symlink, regular-file, size-capped gate as every other
    read, so a FIFO, device or link given as the path is refused instead of opened.
    """
    try:
        head = read_prefix(path, 64, MAX_COVERAGE_DB_BYTES)
    except UntrustedJsonError as exc:
        raise InputError(f"{safe_display(path)}: {exc}") from None
    return 'json' if head.lstrip()[:1] == b'{' else 'sqlite'


def covered_lines_from_json(path: Path, groups: Set[str] = frozenset()) -> Dict[str, Dict[str, Set[int]]]:
    """Per-test covered lines from `coverage json --show-contexts`: test_id -> {file: lines}."""
    try:
        document = load_untrusted_json(path, MAX_COVERAGE_JSON_BYTES)
    except UntrustedJsonError as exc:
        raise InputError(f"{safe_display(path)}: {exc}") from None
    files = document.get('files') if isinstance(document, dict) else None
    if not isinstance(files, dict):
        raise InputError(f"{safe_display(path)}: not a coverage.py JSON report (no 'files' object)")

    by_test: Dict[str, Dict[str, Set[int]]] = {}
    for file_path, entry in files.items():
        contexts = entry.get('contexts') if isinstance(entry, dict) else None
        if not isinstance(file_path, str) or not isinstance(contexts, dict):
            continue
        for line_text, labels in contexts.items():
            if not (isinstance(line_text, str) and _is_line_key(line_text) and isinstance(labels, list)):
                continue
            for label in labels:
                if isinstance(label, str) and label:
                    test_id = context_test_id(label, groups)
                    by_test.setdefault(test_id, {}).setdefault(file_path, set()).add(int(line_text))
    return by_test


def _is_line_key(text: str) -> bool:
    """A JSON line-number key: ASCII digits only and short enough for `int()` (no Unicode digits, no 5000-digit keys)."""
    return text.isascii() and text.isdigit() and len(text) <= MAX_JSON_LINE_DIGITS


def dotted_to_test_id(container: str, name: str, index: Dict[str, List[str]], unmatched: Optional[Set[str]] = None) -> str:
    """Map a unittest dotted name (`module.Class` + test name) to `path/to/module.py::Class::name`.

    *index* maps each path-segment suffix of an indexed `.py` file (without `.py`) to its paths, built
    once from the store, so `a.b` finds `x/a/b.py` only. The longest matching module prefix wins; a
    name that matches no file, several files or is not plain identifiers is never guessed: it is
    returned as `container.name` and added to *unmatched*. Nothing touches the filesystem.
    """
    parts = container.split('.') if container else []
    if parts and len(parts) <= MAX_CLASSNAME_PARTS and all(part.isidentifier() for part in parts):
        for end in range(len(parts), 0, -1):
            paths = index.get('/'.join(parts[:end]), ())
            if len(paths) == 1:
                return '::'.join([paths[0], *parts[end:], name])
            if paths:
                break  # ambiguous
    if unmatched is not None and index and container:
        unmatched.add(container)
    return f'{container}.{name}' if container else name


def _resolve_classname(classname: str, name: str, file_attr: Optional[str], index: Dict[str, List[str]], unmatched: Optional[Set[str]] = None) -> str:
    """Build a test id from a JUnit testcase: pytest's `file` attribute, else the dotted classname."""
    if file_attr and is_clean_string(file_attr, 1024) and not Path(file_attr).is_absolute() and '..' not in Path(file_attr).parts:
        dotted = [p for p in classname.split('.') if p]
        stem = Path(file_attr).stem
        after = dotted[dotted.index(stem) + 1:] if stem in dotted else []
        return '::'.join([Path(file_attr).as_posix(), *after, name])
    return dotted_to_test_id(classname, name, index, unmatched)


def _junit_status(case: ET.Element) -> str:
    for child in case:
        tag = child.tag.rsplit('}', 1)[-1]
        if tag in ('failure', 'rerunFailure', 'flakyFailure'):
            return 'fail'
        if tag == 'error':
            return 'error'
        if tag == 'skipped':
            return 'skip'
    return 'pass'


def _duration(value: Optional[str]) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return 0.0
    return seconds if is_finite_nonnegative(seconds) else 0.0


class _Stop(Exception):
    """Internal: the prolog scan found what it needed."""


def _declares_doctype(data: bytes) -> bool:
    """True if *data* has a DOCTYPE (and so any ENTITY), in any encoding expat understands.

    A byte regex misses UTF-16/32 or EBCDIC documents; expat decodes the document the same
    way the real parse will. A DOCTYPE must precede the root element, so the scan stops there.
    """
    parser = expat.ParserCreate()

    def found(*_args):
        raise _Stop(True)

    def prolog_clean(*_args):
        raise _Stop(False)

    parser.StartDoctypeDeclHandler = found
    parser.EntityDeclHandler = found
    parser.StartElementHandler = prolog_clean
    try:
        parser.Parse(data, True)
    except _Stop as stop:
        return bool(stop.args[0])
    except expat.ExpatError:
        return False  # malformed: the real parse reports it
    return False


def _read_junit_root(path: Path) -> ET.Element:
    """Read and safely parse a JUnit XML file; every failure is an `InputError`."""
    try:
        data = read_regular_file(path, MAX_JUNIT_BYTES)
    except UntrustedJsonError as exc:
        raise InputError(f"{safe_display(path)}: {exc}") from None
    if _declares_doctype(data):
        raise InputError(f"{safe_display(path)}: XML DOCTYPE/ENTITY declarations are not accepted")
    if data.count(b'<') > MAX_JUNIT_MARKUP:
        raise InputError(f"{safe_display(path)}: more than {MAX_JUNIT_MARKUP} XML tags; refusing to load it into memory")
    try:
        tree = ET.fromstring(data)  # nosec B314 - DTDs rejected above
    except ET.ParseError as exc:
        raise InputError(f"{safe_display(path)}: not valid XML ({safe_display(exc)})") from None
    if tree.tag.rsplit('}', 1)[-1] not in ('testsuites', 'testsuite'):
        raise InputError(f"{safe_display(path)}: not a JUnit XML report (root <{safe_display(tree.tag)}>)")
    return tree


def _merge_case(runs: Dict[str, dict], test_id: str, case: ET.Element, last_run: str) -> None:
    previous = runs.get(test_id)
    status = _junit_status(case)
    if previous and previous['status'] in ('fail', 'error'):
        status = previous['status']  # a failure in any phase/rerun is not hidden by a later pass
    runs[test_id] = {
        'status': status,
        'duration_seconds': _duration(case.get('time')) + (previous['duration_seconds'] if previous else 0.0),
        'last_run_at': last_run,
    }


def parse_junit(path: Path, index: Optional[Dict[str, List[str]]] = None, unmatched: Optional[Set[str]] = None) -> Dict[str, dict]:
    """Per-test runs from a JUnit XML report: test_id -> {status, duration_seconds, last_run_at}.

    *index* and *unmatched* are described at `dotted_to_test_id`.
    """
    tree = _read_junit_root(path)
    fallback_time = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(path.stat().st_mtime))
    runs: Dict[str, dict] = {}
    for suite in [tree] if tree.tag.endswith('testsuite') else tree.iter():
        if not suite.tag.endswith('testsuite'):
            continue
        stamp = (suite.get('timestamp') or '')[:19]
        last_run = stamp if is_clean_string(stamp, 64) and stamp else fallback_time
        for case in suite.findall('testcase'):
            name = case.get('name')
            test_id = name and _resolve_classname(case.get('classname') or '', name, case.get('file'), index or {}, unmatched)
            if not test_id or not is_clean_string(test_id, MAX_TEST_ID):
                continue
            if test_id not in runs and len(runs) >= MAX_JUNIT_TESTS:
                raise InputError(f"{safe_display(path)}: more than {MAX_JUNIT_TESTS} test cases")
            _merge_case(runs, test_id, case, last_run)
    return runs

