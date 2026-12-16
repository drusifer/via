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
import sqlite3
import stat
import subprocess  # nosec B404 - fixed argv lists with sys.executable, no shell
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .coverage import TEST_RUNS_JSON_NAME, import_contexts
from .coverage_rc import RCFILE_ENV, UnsafeCoverageConfig, check_rcfile_env, write_fallback_rc
from .coverage_report import DEFAULT_REPORT_PATH, DEFAULT_SLOW_THRESHOLD, generate_coverage_report
from . import js_runner
from .source_roots import (
    MAX_ROOTS,
    NON_SOURCE_DIRS,
    WHOLE_PROJECT,
    DiscoveryResult,
    InvalidSourceRoot,
    JsRootsResolution,
    parse_include_patterns,
    resolve_js_roots,
    validate_source_root,
)
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.safe_display import safe_display, safe_display_list
from via.core.safe_write import UnsafePathError, ensure_via_dir

AUTO_SOURCE = 'auto'
EXIT_USAGE = 2
INDEX_ROW_LIMIT = 200000
WHOLE_PROJECT_NOTE = (
    "Note: no Python sources auto-detected; measuring the whole project "
    "(use --source/--js-source to choose)"
)
DEFAULT_SLOW_THRESHOLD_JS = 0.1
RUN_EPILOG = (
    "`via coverage run` now runs Vitest automatically when it finds it (opt out with --no-js).\n"
    "Arguments after `--` go to pytest only; use --js-arg for vitest."
)
JS_SOURCE_HELP = (
    "JS/TS roots to measure (repeatable; default auto: vitest coverage.include, tsconfig include, "
    "then the index; `.` measures the whole JS project). Affects JavaScript only"
)
SOURCE_HELP = (
    "Python roots to measure (repeatable). `--source auto` (the default) auto-detects both "
    "Python and JS roots; `--source PKG` affects Python only and `--js-source DIR` JS only; "
    "use `--source . --js-source .` to measure the whole project"
)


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


def _top_level_roots(pkg_dirs: set[str]) -> list[str]:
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
    candidates = _top_level_roots(pkg_dirs)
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


def _run_child(cmd: list[str], **kwargs):
    """Run a child process after flushing our own buffered output, so the order seen on a pipe is deterministic."""
    sys.stdout.flush()
    sys.stderr.flush()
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


def _step_pytest(ctx: PipelineContext) -> int:
    pytest_cmd = [
        sys.executable, "-m", "pytest", "-p", "via.pytest_plugin",
        *[f"--cov={src}" for src in ctx.cov_sources],
        *ctx.cov_config_args,
        "--cov-branch", "--cov-context=test",
        *ctx.pytest_args,
    ]
    pytest_rc = _run_child(pytest_cmd, cwd=str(ctx.root), env=ctx.child_env).returncode
    if pytest_rc not in (0, 1):  # 1 == some tests failed; anything else is a run problem
        print(f"Error: pytest exited with code {pytest_rc}", file=sys.stderr)
        return EXIT_ERROR
    if pytest_rc == 1:
        print("Note: some tests failed; analysing the results anyway.")
    return EXIT_SUCCESS


def _step_vitest(ctx: PipelineContext) -> int:
    explicit = None if ctx.requested_js_sources == [AUTO_SOURCE] else ctx.requested_js_sources
    pruning = None if ctx.js_whole_project else (ctx.js_roots if explicit else None)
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
    if result.exit_code == 1:
        print("Note: some JavaScript tests failed; analysing the results anyway.")
    if explicit is None:
        # vitest's own coverage.include outranks tsconfig/index but is only known once its config has loaded
        roots, notes = parse_include_patterns(
            _coverage_include_from_run(ctx.root), str(ctx.root), base=ctx.js_plan.detection.rel_dir,
        )
        if roots:
            for note in notes:
                print(note)
            ctx.js_roots, ctx.js_whole_project = roots, False
            print(f"Auto-detected JS sources: {safe_display_list(roots)} (from vitest coverage.include)")
    return EXIT_SUCCESS


def _step_import(ctx: PipelineContext) -> int:
    return import_contexts(str(ctx.root), str(ctx.root / ".coverage"))


def _step_import_js(ctx: PipelineContext) -> int:
    result = ctx.js_result
    if result is None or not result.ok:
        return EXIT_SUCCESS
    print(
        f"Captured per-test coverage for {result.tests_ran} JavaScript test(s) in {result.worker_files} worker file(s); "
        "importing them into the index is not available yet."
    )
    return EXIT_SUCCESS


def _step_report(ctx: PipelineContext) -> int:
    if not ctx.run_python:
        print("Note: the HTML report is built from Python branch coverage today; "
              "a JavaScript-only report arrives with the unified report.")
        return EXIT_SUCCESS
    return generate_coverage_report(
        str(ctx.root),
        output_path=ctx.output_path,
        slow_threshold=ctx.slow_threshold,
        coverage_file=str(ctx.root / ".coverage"),
    )


Step = tuple[str, Callable[[PipelineContext], int]]


def pipeline_steps(run_python: bool = True, run_js: bool = False) -> list[Step]:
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
    steps.append(("Generating report...", _step_report))
    return steps


def _prepare_workspace(root: Path) -> bool:
    """Verify `.via` is safe and clear stale outputs before anything runs (C6/C7)."""
    try:
        ensure_via_dir(root)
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


def _decide_javascript(root: Path, no_js: bool, forced: bool, run_python: bool) -> tuple[bool, js_runner.JsPlan | None]:
    """Detect JavaScript, print the `Detected:` line and degradation notices; return (run_js, plan)."""
    plan = js_runner.plan_javascript(root)
    if no_js:
        print(js_runner.detected_line(run_python, None))
        if plan.detection.vitest_intent:
            print(js_runner.not_run_line("disabled by --no-js"))
        return False, plan
    if forced and not plan.runnable:
        print(f"Error: {_forced_js_error(plan)}", file=sys.stderr)
        return False, plan
    print(js_runner.detected_line(run_python, plan))
    if plan.detection.others:
        print(
            f"Note: more than one JavaScript project found; using {safe_display(plan.detection.rel_dir)}, "
            f"not {safe_display(', '.join(plan.detection.others))}"
        )
    if plan.not_runnable:
        print(js_runner.skipped_line(plan.not_runnable, python=run_python))
    return plan.runnable, plan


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
    if no_js and no_python:
        print("Error: --no-js and --no-python skip every language; nothing to run", file=sys.stderr)
        return EXIT_ERROR
    try:
        extra_js_args = js_runner.validate_js_args(js_args)
    except js_runner.InvalidJsArg as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    run_python = not no_python
    if run_python and not _pytest_cov_available():
        print("Error: pytest-cov is required. Install it with: pip install 'via-index[coverage]'", file=sys.stderr)
        return EXIT_ERROR

    requested = _parse_requested_sources(sources, str(root)) if run_python else [AUTO_SOURCE]
    if requested is None:
        return EXIT_USAGE
    requested_js = _parse_requested_js_sources(js_sources, str(root)) if not no_js else [AUTO_SOURCE]
    if requested_js is None:
        return EXIT_USAGE

    run_js, plan = _decide_javascript(root, no_js, forced=no_python, run_python=run_python)
    if no_python and not run_js:
        return EXIT_ERROR
    if not _prepare_workspace(root):
        return EXIT_ERROR

    ctx = PipelineContext(
        root, output_path, requested, slow_threshold, list(pytest_args),
        run_python=run_python, run_js=run_js, forced_js=no_python, js_plan=plan,
        requested_js_sources=requested_js, js_args=extra_js_args, js_timeout=js_timeout,
        slow_threshold_js=slow_threshold_js,
    )
    steps = pipeline_steps() if (run_python and not run_js) else pipeline_steps(run_python=run_python, run_js=run_js)
    for number, (title, run_step) in enumerate(steps, start=1):
        print(f"[{number}/{len(steps)}] {title}", flush=True)
        rc = run_step(ctx)
        if rc != EXIT_SUCCESS:
            return rc
    return EXIT_SUCCESS
