"""`via coverage run`: index -> pytest and/or vitest with per-test coverage -> import -> report (Sprint 29).

TLDR:
    The self-contained replacement for the `make test-coverage` recipe. Also
    owns source-root resolution (ADR-29-10): `--source` / `--js-source` default
    to `auto`, found from the via index (read-only, bounded, untrusted); an
    explicit value overrides and `.` measures the whole project (Python: via a
    generated `.via/coveragerc`). The pipeline is a list of numbered steps
    computed from the languages in play; Vitest runs automatically when found
    (see `js_runner`) and `--no-js` opts out.
"""

import json
import os
import re
import secrets
import shlex
import shutil
import signal
import stat
import subprocess  # nosec B404 - fixed argv lists with sys.executable, no shell
import sys
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
from typing import Callable, Iterable

from .coverage import TEST_RUNS_JSON_NAME, import_contexts, import_js_contexts
from .coverage_rc import RCFILE_ENV, UnsafeCoverageConfig, check_rcfile_env, write_fallback_rc
from .coverage_report import (
    DEFAULT_REPORT_PATH,
    DEFAULT_SLOW_THRESHOLD,
    DEFAULT_SLOW_THRESHOLD_JS,
    generate_coverage_report,
)
from . import js_runner
from .playwright_browser_coverage import BrowserSourceCapture, PILOT_DIR_ENV, PILOT_ID_ENV
from .playwright_results import import_playwright_results, record_playwright_unavailable
from .requirement_evidence import capture_requirement_revisions, requirement_revision_plan
from .source_roots import (
    INDEX_ROW_LIMIT,
    MAX_ROOTS,
    WHOLE_PROJECT,
    InvalidSourceRoot,
    JsRootsResolution,
    parse_include_patterns,
    resolve_js_roots,
    validate_source_root,
)
from .source_roots import discover_source_packages, discover_source_packages_ex  # noqa: F401  (re-exported for callers)
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.pytest_evidence import PYTEST_EVIDENCE_CAPTURE_ENV, PYTEST_EVIDENCE_PLAN_ENV, PytestEvidenceCapture
from via.core.safe_display import safe_display, safe_display_list
from via.core.safe_write import UnsafePathError, ensure_via_dir
from via.db.store import DatabaseStore
from via.core.playwright_source import read_app_source

AUTO_SOURCE = 'auto'
EXIT_USAGE = 2
WHOLE_PROJECT_NOTE = (
    "Note: no Python sources auto-detected; measuring the whole project "
    "(use --source/--js-source to choose)"
)
RUN_EPILOG = (
    "`via coverage run` now runs Vitest automatically when it finds it (opt out with --no-js).\n"
    "Arguments after `--` go to pytest only; use --js-arg for vitest.\n"
    "Add --playwright on Linux with procfs to collect local Playwright outcomes.\n"
    "Browser code coverage is not collected. Playwright uses the project's web server settings.\n"
    "\n"
    "Trust model: `via coverage run` executes the project's own test code and configuration\n"
    "(pytest, Vitest and opt-in Playwright) with your environment and\n"
    "without a sandbox; run it only on code you would run with pytest or npx vitest.\n"
    ".via/, .coverage* and Vitest output are produced by that code and are untrusted input.\n"
    "index, query, serve, import-contexts and report never execute project code."
)
PLAYWRIGHT_TIMEOUT = 600
PLAYWRIGHT_REPORT_ENV = 'PLAYWRIGHT_JSON_OUTPUT_FILE'
PLAYWRIGHT_REASONS = {
    'tool-unavailable': 'local Playwright or Node is unavailable',
    'browser-unavailable': 'the configured browser is not installed',
    'server-setup': 'the Playwright web server could not start',
    'run-timeout': 'the Playwright run timed out',
    'launch-failed': 'the Playwright process could not start',
    'incomplete-run': 'the Playwright run did not complete',
    'ambiguous-repeat': 'repeated tests require authoritative repeat indices',
    'unsupported-platform': 'Playwright coverage collection requires Linux with procfs',
}
JS_SOURCE_HELP = (
    "JS/TS roots to measure (repeatable; default auto: vitest coverage.include, tsconfig include, "
    "then the index; `.` measures the whole JS project). Auto skips agent/skill folders (a top-level "
    "agents/ and hidden ones such as .claude), via's Vitest harness and test/coverage output folders; "
    "name a folder to measure it (node_modules, .git, .via and test files are never measured). "
    "Affects JavaScript only"
)
SOURCE_HELP = (
    "Python roots to measure (repeatable). `--source auto` (the default) auto-detects both "
    "Python and JS roots; `--source PKG` affects Python only and `--js-source DIR` JS only; "
    "use `--source . --js-source .` to measure the whole project"
)


def _pytest_cov_available() -> bool:
    try:
        import pytest_cov  # noqa: F401
    except ImportError:
        return False
    return True


def _validate_requested_sources(requested: list[str], root: str) -> list[str]:
    """Validate explicit `--source` values (C19); raise InvalidSourceRoot on any bad one."""
    if len(requested) > MAX_ROOTS:
        raise InvalidSourceRoot(f"more than {MAX_ROOTS} --source values")
    whole_project = requested == [WHOLE_PROJECT]
    return [validate_source_root(value, root, allow_whole_project=whole_project) for value in requested]


def _resolve_sources(root: Path, requested: list[str]) -> tuple[list[str], bool]:
    """Resolve measurement roots after indexing; print the source line. Returns (roots, whole_project)."""
    if requested != [AUTO_SOURCE]:
        if requested == [WHOLE_PROJECT]:
            print(f"Python sources (--source): {WHOLE_PROJECT}")
            return [WHOLE_PROJECT], True
        print(f"Python sources (--source): {safe_display_list(requested)}")
        return requested, False
    found = discover_source_packages_ex(str(root))
    if found.dropped:
        print(f"Note: {found.dropped} discovered source root(s) were dropped (invalid, unsafe or over the limit of {MAX_ROOTS})")
    if found.truncated:
        print(f"Note: index discovery was truncated at {INDEX_ROW_LIMIT} files; some source roots may be missing")
    if found.roots:
        print(f"Auto-detected Python sources: {safe_display_list(found.roots)}")
        return found.roots, False
    print(WHOLE_PROJECT_NOTE)
    return [WHOLE_PROJECT], True


def _parse_requested_sources(sources: Iterable[str] | None, root: str) -> list[str] | None:
    """Normalise and validate `--source`; print the error and return None when it is unusable."""
    given = list(sources) if sources else [AUTO_SOURCE]
    if AUTO_SOURCE in given:
        if any(value != AUTO_SOURCE for value in given):
            print("Error: --source auto cannot be combined with other --source values", file=sys.stderr)
            return None
        return [AUTO_SOURCE]
    try:
        return _validate_requested_sources(given, root)
    except InvalidSourceRoot as exc:
        print(f"Error: invalid --source value(s) ({safe_display_list(given)}): {exc}", file=sys.stderr)
        return None


def _child_env(root: Path) -> dict[str, str]:
    """Environment for pytest; a COVERAGE_RCFILE outside the project root is dropped with a Note."""
    env = dict(os.environ)
    _, note = check_rcfile_env(str(root), env)
    if note:
        print(note)
        env.pop(RCFILE_ENV, None)
    return env


def _whole_project_rc_args(root: Path, env: dict[str, str]) -> list[str] | None:
    """Write `.via/coveragerc` for a whole-project run and return the --cov-config args."""
    try:
        generated_rc, notes = write_fallback_rc(str(root), env)
    except (UnsafePathError, UnsafeCoverageConfig, OSError) as exc:
        print(f"Error: cannot prepare .via/coveragerc: {safe_display(exc)}", file=sys.stderr)
        return None
    for note in notes:
        print(note)
    return ["--cov-config", str(generated_rc)]


def _parse_requested_js_sources(sources: Iterable[str] | None, root: str) -> list[str] | None:
    """Normalise and validate `--js-source`; print the error and return None when it is unusable (C19/C21/C25)."""
    given = list(sources) if sources else [AUTO_SOURCE]
    if AUTO_SOURCE in given:
        if any(value != AUTO_SOURCE for value in given):
            print("Error: --js-source auto cannot be combined with other --js-source values", file=sys.stderr)
            return None
        return [AUTO_SOURCE]
    try:
        if len(given) > MAX_ROOTS:
            raise InvalidSourceRoot(f"more than {MAX_ROOTS} --js-source values")
        whole_project = given == [WHOLE_PROJECT]
        return [
            validate_source_root(value, root, allow_whole_project=whole_project, language='javascript')
            for value in given
        ]
    except InvalidSourceRoot as exc:
        print(f"Error: invalid --js-source value(s) ({safe_display_list(given)}): {exc}", file=sys.stderr)
        return None


def _print_js_sources(resolution: JsRootsResolution) -> None:
    for note in resolution.notes:
        print(note)
    if resolution.tag == '--js-source':
        print(f"JS sources (--js-source): {safe_display_list(resolution.roots)}")
    elif resolution.tag:
        print(f"Auto-detected JS sources: {safe_display_list(resolution.roots)} (from {resolution.tag})")


def _resolve_js_sources(root: Path, requested: list[str], rel_dir: str = '') -> JsRootsResolution:
    """Resolve JS roots after indexing (everything except vitest's own `coverage.include`) and print them."""
    explicit = None if requested == [AUTO_SOURCE] else requested
    resolution = resolve_js_roots(str(root), explicit, js_dir=rel_dir)
    _print_js_sources(resolution)
    return resolution


def _coverage_include_from_run(root: Path) -> object:
    """Raw `coverage.include` strings the wrapper recorded during the run (parsed here, in Python, C22)."""
    path = root / ".via" / "js" / js_runner.ROOTS_NAME
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    include = data.get("coverage_include") if isinstance(data, dict) else None
    return include if isinstance(include, list) and all(isinstance(v, str) for v in include) else None


_STALE_COVERAGE_FILE = re.compile(r'\.coverage(\..+)?')


def _remove_stale_coverage_files(root: Path) -> None:
    """Unlink `.coverage` / `.coverage.*` files directly in *root* (C7).

    Uses scandir + fullmatch instead of a glob (a root named `pa*` must not
    match a sibling project), skips directories, and unlinks symlinks
    themselves without touching their targets.
    """
    with os.scandir(root) as entries:
        for entry in entries:
            if not _STALE_COVERAGE_FILE.fullmatch(entry.name):
                continue
            if entry.is_dir(follow_symlinks=False):
                continue
            os.unlink(entry.path)


@dataclass
class PipelineContext:
    """State shared by the pipeline steps."""

    root: Path
    output_path: str
    requested_sources: list[str]
    slow_threshold: float
    pytest_args: list[str]
    cov_sources: list[str] = field(default_factory=list)
    cov_config_args: list[str] = field(default_factory=list)
    child_env: dict[str, str] = field(default_factory=dict)
    whole_project: bool = False
    run_python: bool = True
    run_js: bool = False
    forced_js: bool = False
    js_plan: js_runner.JsPlan | None = None
    requested_js_sources: list[str] = field(default_factory=lambda: [AUTO_SOURCE])
    js_args: list[str] = field(default_factory=list)
    js_timeout: float | None = None
    slow_threshold_js: float = DEFAULT_SLOW_THRESHOLD_JS
    js_roots: list[str] = field(default_factory=list)
    js_whole_project: bool = False
    js_result: js_runner.JsRunResult | None = None
    large_suite_noted: bool = False
    python_ran: bool = True  # False when pytest collected nothing and JavaScript carries the run
    pytest_evidence: PytestEvidenceCapture | None = None
    no_js: bool = False
    run_playwright: bool = False
    playwright_js: bool = False
    playwright_completed: bool = False


def _run_child(cmd: list[str], *, group_timeout: float | None = None, **kwargs):
    """Run a child process after flushing our own buffered output, so the order seen on a pipe is deterministic."""
    sys.stdout.flush()
    sys.stderr.flush()
    if group_timeout is not None:
        proc = subprocess.Popen(cmd, start_new_session=True, **kwargs)  # nosec B603
        try:
            return subprocess.CompletedProcess(cmd, proc.wait(timeout=group_timeout))
        finally:
            js_runner._kill_group(proc)
    # argv list, sys.executable, no shell
    return subprocess.run(cmd, **kwargs)  # nosec B603


def _step_index(ctx: PipelineContext) -> int:
    index_cmd = [sys.executable, "-m", "via", "index", "."]
    if _run_child(index_cmd, cwd=str(ctx.root)).returncode != 0:
        print("Error: indexing failed", file=sys.stderr)
        return EXIT_ERROR
    if ctx.run_python:
        ctx.cov_sources, ctx.whole_project = _resolve_sources(ctx.root, ctx.requested_sources)
        ctx.child_env = _child_env(ctx.root)
        if ctx.whole_project:
            args = _whole_project_rc_args(ctx.root, ctx.child_env)
            if args is None:
                return EXIT_ERROR
            ctx.cov_config_args = args
    if ctx.run_js:
        resolution = _resolve_js_sources(ctx.root, ctx.requested_js_sources, ctx.js_plan.detection.rel_dir)
        ctx.js_roots, ctx.js_whole_project = resolution.roots, resolution.whole_project
    return EXIT_SUCCESS


def _managed_pytest_evidence(ctx: PipelineContext) -> PytestEvidenceCapture | None:
    """Attest only a managed invocation of the reviewed project's default test suite."""
    try:
        env_args = shlex.split(ctx.child_env.get('PYTEST_ADDOPTS', ''))
    except ValueError:
        return None
    args = [*env_args, *ctx.pytest_args]
    suite_paths = {'tests', './tests', str(ctx.root / 'tests')}
    if any(not re.fullmatch(r'-[qv]+|--quiet|--verbose', arg)
           and arg.rstrip('/') not in suite_paths for arg in args):
        return None
    plan, revisions = requirement_revision_plan(str(ctx.root), 'pytest')
    return PytestEvidenceCapture(secrets.token_hex(16), plan, revisions) if revisions else None


def _step_pytest(ctx: PipelineContext) -> int:
    pytest_cmd = [
        sys.executable, "-m", "pytest", "-p", "via.pytest_plugin",
        *[f"--cov={src}" for src in ctx.cov_sources],
        *ctx.cov_config_args,
        "--cov-branch", "--cov-context=test",
        *ctx.pytest_args,
    ]
    ctx.pytest_evidence = None
    evidence = _managed_pytest_evidence(ctx)
    env = dict(ctx.child_env)
    env.pop(PYTEST_EVIDENCE_CAPTURE_ENV, None)
    env.pop(PYTEST_EVIDENCE_PLAN_ENV, None)
    if evidence is not None:
        env[PYTEST_EVIDENCE_CAPTURE_ENV] = evidence.capture_id
        env[PYTEST_EVIDENCE_PLAN_ENV] = json.dumps(evidence.plan)
    pytest_rc = _run_child(pytest_cmd, cwd=str(ctx.root), env=env).returncode
    if pytest_rc == 5 and (ctx.run_js or ctx.run_playwright):
        print("Note: pytest collected no tests; continuing with JavaScript only")
        ctx.python_ran = False
        return EXIT_SUCCESS
    if pytest_rc not in (0, 1):  # 1 == some tests failed; anything else is a run problem
        print(f"Error: pytest exited with code {pytest_rc}", file=sys.stderr)
        return EXIT_ERROR
    ctx.pytest_evidence = evidence
    if pytest_rc == 1:
        print("Note: some tests failed; analysing the results anyway.")
    return EXIT_SUCCESS


def _print_large_suite_note(ctx: "PipelineContext", tests: int) -> None:
    """Print the big-suite capture-cost Note at most once per run."""
    note = js_runner.large_suite_note(tests)
    if note and not ctx.large_suite_noted:
        print(safe_display(note, limit=400))
        ctx.large_suite_noted = True


def _step_vitest(ctx: PipelineContext) -> int:
    explicit = None if ctx.requested_js_sources == [AUTO_SOURCE] else ctx.requested_js_sources
    pruning = None if ctx.js_whole_project else (ctx.js_roots if explicit else None)
    # The test count is only known from a previous run's report; later runs warn before capturing.
    _print_large_suite_note(ctx, js_runner.tests_reported(ctx.root / ".via" / "js"))
    result = js_runner.run_vitest(
        ctx.root, ctx.js_plan, ctx.js_args, explicit_roots=pruning, timeout=ctx.js_timeout,
    )
    ctx.js_result = result
    if not result.ok:
        if ctx.forced_js:
            print(f"Error: JavaScript run failed: {safe_display(result.reason)}", file=sys.stderr)
            return EXIT_ERROR
        print(js_runner.not_run_line(result.reason))
        return EXIT_SUCCESS
    _print_large_suite_note(ctx, result.tests_ran)  # first run of a big suite: nothing was known beforehand
    if result.unmapped_files:
        print(js_runner.unmapped_warning(result.unmapped_files))
    if result.exit_code == 1:
        print("Note: some JavaScript tests failed; analysing the results anyway.")
    if explicit is None:
        # vitest's own coverage.include outranks tsconfig/index but is only known once its config has loaded
        roots, notes = parse_include_patterns(
            _coverage_include_from_run(ctx.root), str(ctx.root), base=ctx.js_plan.detection.rel_dir,
        )
        for note in notes:
            print(note)
        if roots:
            ctx.js_roots, ctx.js_whole_project = roots, False
            print(f"Auto-detected JS sources: {safe_display_list(roots)} (from vitest coverage.include)")
    return EXIT_SUCCESS


def _step_import(ctx: PipelineContext) -> int:
    if not ctx.python_ran:
        return EXIT_SUCCESS
    return import_contexts(
        str(ctx.root), str(ctx.root / ".coverage"), _pytest_evidence=ctx.pytest_evidence,
    )


def _step_import_js(ctx: PipelineContext) -> int:
    result = ctx.js_result
    if result is None or not result.ok:
        return EXIT_SUCCESS
    return import_js_contexts(
        str(ctx.root),
        explicit_roots=None if ctx.js_whole_project else (ctx.js_roots or None),
        whole_project=ctx.js_whole_project,
        rel_dir=ctx.js_plan.detection.rel_dir,
    )


def _playwright_command(root: Path) -> list[str] | None:
    node = shutil.which('node')
    modules = root / 'node_modules'
    try:
        cli = (modules / 'playwright' / 'cli.js').resolve(strict=True)
        cli.relative_to(root.resolve())
        cli.relative_to(modules.resolve())
    except (OSError, RuntimeError, ValueError):
        return None
    return [node, str(cli), 'test', '--reporter=json'] if node and cli.is_file() else None


def _interrupt_playwright(signum, _frame) -> None:
    raise SystemExit(128 + signum)


def _run_playwright_capture(store: DatabaseStore, root: Path, *, measure_js: bool = False) -> dict:
    if sys.platform != 'linux' or not Path('/proc/self/environ').is_file():
        return record_playwright_unavailable(store, 'unsupported-platform')
    cmd = _playwright_command(root)
    if cmd is None:
        return record_playwright_unavailable(store, 'tool-unavailable')
    with TemporaryDirectory(prefix='via-playwright-') as private:
        revisions = capture_requirement_revisions(str(root), 'playwright')
        report = Path(private) / 'results.json'
        env = dict(os.environ)
        env.pop(PILOT_DIR_ENV, None)
        env.pop(PILOT_ID_ENV, None)
        browser_source = None
        if measure_js:
            browser_source = BrowserSourceCapture(Path(private), secrets.token_hex(16), read_app_source(root))
            env.update({PILOT_DIR_ENV: private, PILOT_ID_ENV: browser_source.capture_id})
        env.update({
            PLAYWRIGHT_REPORT_ENV: str(report),
            'TMPDIR': private,
            'VIA_PLAYWRIGHT_DB': str(Path(private) / 'index.db'),
            'VIA_PLAYWRIGHT_ARTIFACTS': str(Path(private) / 'ux'),
            'VIA_PYTHON': sys.executable,
            'PATH': os.pathsep.join([str(Path(sys.executable).parent), env.get('PATH', os.defpath)]),
        })
        previous = {}
        try:
            if current_thread() is main_thread():
                for signum in (signal.SIGTERM, signal.SIGHUP):
                    previous[signum] = signal.signal(signum, _interrupt_playwright)
            child = _run_child(
                [*cmd, '--output', str(Path(private) / 'artifacts')],
                cwd=str(root), env=env, group_timeout=PLAYWRIGHT_TIMEOUT,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return record_playwright_unavailable(store, 'run-timeout')
        except OSError:
            return record_playwright_unavailable(store, 'launch-failed')
        finally:
            # Playwright starts its web server and browsers in separate process groups.
            try:
                js_runner.sweep_descendants(report, env_var=PLAYWRIGHT_REPORT_ENV)
            finally:
                for signum, handler in previous.items():
                    signal.signal(signum, handler)
        if child.returncode in (-signal.SIGINT, -signal.SIGTERM, 130):
            return import_playwright_results(store, report, scope='partial', selection='interrupted')
        if child.returncode not in (0, 1):
            return record_playwright_unavailable(store, 'launch-failed')
        return import_playwright_results(
            store, report, scope='complete', evidence_revisions=revisions, browser_source=browser_source,
        )


def _step_playwright(ctx: PipelineContext) -> int:
    with DatabaseStore(str(ctx.root / '.via' / 'index.db'), str(ctx.root)) as store:
        store.initialize_schema()
        event = _run_playwright_capture(store, ctx.root, measure_js=ctx.playwright_js)
        ctx.playwright_completed = event['status'] == 'complete'
        if ctx.playwright_completed:
            print(f"Imported Playwright results: {event['tests']} tests")
            if any(row['status'] == 'fail' for row in store.get_runner_test_runs('playwright')):
                print("Note: some Playwright tests failed; reporting their results.")
        else:
            reason = PLAYWRIGHT_REASONS.get(event.get('reason'), 'no valid complete results')
            print(f"Note: Playwright did not publish a complete capture: {reason}.")
    # Save the report even when this optional capture is unavailable.
    return EXIT_SUCCESS


def _scope_text(roots: list[str], whole_project: bool, requested: list[str]) -> str:
    """The `Source scope:` text of one language: its roots, or which kind of whole-project run it was."""
    if whole_project:
        return 'whole project (fallback)' if requested == [AUTO_SOURCE] else 'whole project (--source .)'
    return ', '.join(roots) if roots else 'not recorded'


def _python_run_info(ctx: PipelineContext) -> dict:
    if ctx.run_python and ctx.python_ran:
        info = {'ran': True, 'scope': _scope_text(ctx.cov_sources, ctx.whole_project, ctx.requested_sources)}
        if not ctx.whole_project and ctx.cov_sources:
            info['roots'] = list(ctx.cov_sources)  # the report scopes its symbol safety net to these
        return info
    if not ctx.run_python:
        return {'ran': False, 'reason': 'disabled', 'detail': 'disabled by --js-only', 'fix': 'via coverage run'}
    return {'ran': False, 'reason': 'no-tests', 'detail': 'pytest collected no tests', 'fix': 'add Python tests (test_*.py)'}


def _javascript_run_info(ctx: PipelineContext) -> dict | None:
    """What the report should say about JavaScript; None when the project shows no JavaScript intent."""
    plan = ctx.js_plan
    if plan is None or not (plan.detection.vitest_intent or ctx.run_js):
        return None
    if ctx.no_js:
        return {'ran': False, 'reason': 'disabled', 'detail': 'disabled by --no-js', 'fix': 'via coverage run'}
    if not ctx.run_js:
        cause = plan.not_runnable.cause if plan.not_runnable else 'not runnable'
        fix = plan.not_runnable.fix if plan.not_runnable else None
        reason = 'not-installed' if 'install' in cause.lower() or 'not found' in cause.lower() else 'not-runnable'
        return {'ran': False, 'reason': reason, 'detail': cause, 'fix': fix}
    result = ctx.js_result
    if result is None or not result.ok:
        return {
            'ran': False, 'reason': 'run-failed', 'detail': result.reason if result else 'vitest did not run',
            'fix': 'via coverage run --js-only',
        }
    info = {
        'ran': True,
        'versions': dict(result.versions),
        'scope': _scope_text(ctx.js_roots, ctx.js_whole_project, ctx.requested_js_sources),
        'explicit': ctx.requested_js_sources != [AUTO_SOURCE],  # --js-source bypasses the auto exclusions
    }
    if not ctx.js_whole_project and ctx.js_roots:
        info['roots'] = list(ctx.js_roots)  # final roots (after any vitest coverage.include): the report scopes to these
    return info


def _report_run_info(ctx: PipelineContext) -> dict:
    """Per-language account of this invocation for the report (reason is a closed enum, detail is sanitised there)."""
    info = {'python': _python_run_info(ctx)}
    javascript = _javascript_run_info(ctx)
    if javascript is not None:
        info['javascript'] = javascript
    return info


def _step_report(ctx: PipelineContext) -> int:
    return generate_coverage_report(
        str(ctx.root),
        output_path=ctx.output_path,
        slow_threshold=ctx.slow_threshold,
        coverage_file=str(ctx.root / ".coverage"),
        slow_threshold_js=ctx.slow_threshold_js,
        run_info=_report_run_info(ctx),
    )


Step = tuple[str, Callable[[PipelineContext], int]]


def pipeline_steps(run_python: bool = True, run_js: bool = False, run_playwright: bool = False) -> list[Step]:
    """The ordered, titled steps of `via coverage run` for the languages in play (numbering is computed from this list)."""
    mixed = run_python and run_js
    steps: list[Step] = [("Indexing project...", _step_index)]
    if run_python:
        steps.append(("Running tests with per-test coverage...", _step_pytest))
    if run_js:
        steps.append(("Running JavaScript tests (vitest) with per-test coverage...", _step_vitest))
    if run_python:
        steps.append((
            "Importing Python per-test coverage..." if mixed else "Importing per-test coverage...", _step_import,
        ))
    if run_js:
        steps.append(("Importing JavaScript per-test coverage...", _step_import_js))
    if run_playwright:
        steps.append(("Running Playwright and importing test outcomes...", _step_playwright))
    steps.append(("Generating report...", _step_report))
    return steps


def _prepare_workspace(root: Path, *, clear_python: bool = True) -> bool:
    """Verify `.via` is safe and clear stale outputs before anything runs (C6/C7)."""
    try:
        ensure_via_dir(root)
        if clear_python:
            (root / ".via" / TEST_RUNS_JSON_NAME).unlink(missing_ok=True)
            _remove_stale_coverage_files(root)
    except (UnsafePathError, OSError) as exc:
        print(f"Error: cannot prepare the project workspace: {safe_display(exc)}", file=sys.stderr)
        return False
    return True


def _forced_js_error(plan: js_runner.JsPlan) -> str:
    """Why a forced `--js-only` run cannot start."""
    if plan.not_runnable:
        return f"JavaScript cannot run: {plan.not_runnable.cause}. Fix: {plan.not_runnable.fix}"
    if plan.detection.unsupported:
        return f"JavaScript cannot run: {plan.detection.unsupported} is not supported (only vitest is)"
    return (
        "JavaScript cannot run: no vitest found (package.json does not list vitest "
        "and there is no vitest.config.*). Fix: npm install --save-dev vitest"
    )


_PYTEST_CONFIG_MARKERS = (
    ("pytest.ini", None), ("conftest.py", None), ("pyproject.toml", "[tool.pytest"),
    ("setup.cfg", "[tool:pytest]"), ("tox.ini", "[pytest]"),
)
_PY_SCAN_SKIP = frozenset({"node_modules", "venv", ".venv", "env", "site-packages", "dist", "build", "__pycache__"})
_PY_SCAN_LIMIT = 20000


def detect_python_tests(root: Path) -> bool:
    """True when the project shows Python intent: a pytest config, a root conftest.py or any `.py` file.

    (Any `.py`, not only `test_*.py`: pytest may collect other names through `python_files`. A JS project
    with a stray script then still runs pytest, whose "no tests" exit is handled in `_step_pytest`.)

    Reads at most a few small config files and walks at most `_PY_SCAN_LIMIT` directory entries (hidden and
    vendored directories skipped); nothing is executed.
    """
    for name, marker in _PYTEST_CONFIG_MARKERS:
        path = root / name
        if not path.is_file():
            continue
        if marker is None:
            return True
        try:
            if marker in path.read_text(encoding="utf-8", errors="replace")[:1_000_000]:
                return True
        except OSError:
            continue
    seen = 0
    for _, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _PY_SCAN_SKIP and not d.startswith(".")]
        seen += len(files) + len(dirs)
        if any(f.endswith('.py') for f in files):
            return True
        if seen > _PY_SCAN_LIMIT:
            break
    return False


NO_PYTHON_NOTE = "Note: Python skipped: no pytest tests were found"


def _nothing_to_run(plan: js_runner.JsPlan) -> str:
    fix = plan.not_runnable.fix if plan.not_runnable else (
        "add Python tests (test_*.py) or a Vitest project (npm install --save-dev vitest)"
    )
    return f"Error: nothing to run: no Python files and no runnable JavaScript tests were found. Fix: {fix}"


def _decide_javascript(
    root: Path, no_js: bool, forced: bool, python_found: bool, *, playwright: bool = False,
) -> tuple[bool, js_runner.JsPlan | None, bool] | None:
    """Detect both languages, print the `Detected:` line and notices.

    Returns (run_js, plan, run_python), or None when there is nothing to run (the error is printed).
    Without `--no-js`/`--no-python`, a project with Vitest but no pytest tests runs JavaScript only.
    """
    plan = js_runner.plan_javascript(root)
    run_python = not forced
    if no_js:
        run_python = not forced and (python_found or not playwright)
        if run_python:
            print(js_runner.detected_line(True, None))
        if plan.detection.vitest_intent:
            print(js_runner.not_run_line("disabled by --no-js"))
        return False, plan, run_python
    if forced and not plan.runnable and not playwright:
        print(f"Error: {_forced_js_error(plan)}", file=sys.stderr)
        return None
    if not forced and not python_found:
        if not plan.runnable and not playwright:
            print(js_runner.detected_line(False, plan) if plan.detection.framework else "Detected: no Python or JavaScript tests")
            print(_nothing_to_run(plan), file=sys.stderr)
            return None
        run_python = False
    if run_python or plan.runnable or not playwright:
        print(js_runner.detected_line(run_python, plan))
    if not run_python and not forced and plan.runnable:
        print(NO_PYTHON_NOTE)
    if plan.detection.others:
        print(
            f"Note: more than one JavaScript project found; using {safe_display(plan.detection.rel_dir)}, "
            f"not {safe_display(', '.join(plan.detection.others))}"
        )
    if plan.not_runnable:
        print(js_runner.skipped_line(plan.not_runnable, python=run_python))
    return plan.runnable, plan, run_python


def _ignored_option_notes(no_js, no_python, sources, js_sources, js_args, js_timeout, pytest_args) -> list[str]:
    """Notes for options that cannot take effect because their language is switched off."""
    notes = []
    if no_js and (js_sources or js_args or js_timeout is not None):
        notes.append("Note: --js-source, --js-arg and --js-timeout are ignored with --no-js")
    if no_python and (sources or list(pytest_args)):
        notes.append("Note: --source and the arguments after `--` (pytest) are ignored with --js-only")
    return notes


def _check_options(
    no_js: bool, no_python: bool, js_args: Iterable[str], *, playwright: bool = False,
) -> list[str] | None:
    """Reject contradictory or unsafe language options (printing why); return the validated `--js-arg` list."""
    if no_js and no_python and not playwright:
        print("Error: --no-js and --no-python skip every language; nothing to run", file=sys.stderr)
        return None
    try:
        return js_runner.validate_js_args(js_args)
    except js_runner.InvalidJsArg as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return None


def run_pipeline(
    project_root: str,
    output_path: str = DEFAULT_REPORT_PATH,
    sources: Iterable[str] | None = None,
    slow_threshold: float = DEFAULT_SLOW_THRESHOLD,
    pytest_args: Iterable[str] = (),
    *,
    no_js: bool = False,
    no_python: bool = False,
    js_sources: Iterable[str] | None = None,
    slow_threshold_js: float = DEFAULT_SLOW_THRESHOLD_JS,
    js_args: Iterable[str] = (),
    js_timeout: float | None = None,
    playwright: bool = False,
    playwright_js: bool = False,
) -> int:
    """Run the whole per-test coverage analysis: index, pytest and/or vitest, import, report.

    Test failures do not abort the pipeline (a failing test is still data);
    pytest usage errors or "no tests collected" do. Sources default to `auto`;
    an explicit `--source` / `--js-source` overrides (each affects one language
    only) and `.` measures the whole project. JavaScript runs automatically
    when Vitest is detected and runnable; `--no-js` opts out and `--js-only`
    makes a missing tool an error instead of a skip.
    """
    root = Path(project_root).resolve()
    playwright = playwright or playwright_js
    extra_js_args = _check_options(no_js, no_python, js_args, playwright=playwright)
    if extra_js_args is None:
        return EXIT_ERROR
    for note in _ignored_option_notes(no_js, no_python, sources, js_sources, js_args, js_timeout, pytest_args):
        print(note)
    requested = _parse_requested_sources(sources, str(root)) if not no_python else [AUTO_SOURCE]
    if requested is None:
        return EXIT_USAGE
    requested_js = _parse_requested_js_sources(js_sources, str(root)) if not no_js else [AUTO_SOURCE]
    if requested_js is None:
        return EXIT_USAGE

    python_found = not no_python and ((no_js and not playwright) or detect_python_tests(root))
    decision = _decide_javascript(root, no_js, forced=no_python, python_found=python_found, playwright=playwright)
    if decision is None:
        return EXIT_ERROR
    run_js, plan, run_python = decision
    if run_python and not _pytest_cov_available():
        print("Error: pytest-cov is required. Install it with: pip install 'via-index[coverage]'", file=sys.stderr)
        return EXIT_ERROR
    if not _prepare_workspace(root, clear_python=not playwright or run_python):
        return EXIT_ERROR

    ctx = PipelineContext(
        root, output_path, requested, slow_threshold, list(pytest_args),
        run_python=run_python, run_js=run_js, forced_js=not run_python, js_plan=plan,
        requested_js_sources=requested_js, js_args=extra_js_args, js_timeout=js_timeout,
        slow_threshold_js=slow_threshold_js, no_js=no_js, run_playwright=playwright,
        playwright_js=playwright_js,
    )
    steps = pipeline_steps(run_python=run_python, run_js=run_js, run_playwright=playwright)
    for number, (title, run_step) in enumerate(steps, start=1):
        print(f"[{number}/{len(steps)}] {title}", flush=True)
        rc = run_step(ctx)
        if rc != EXIT_SUCCESS:
            return rc
    return EXIT_ERROR if playwright and not ctx.playwright_completed else EXIT_SUCCESS
