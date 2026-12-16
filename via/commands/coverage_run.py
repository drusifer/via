"""`via coverage run`: index -> pytest with per-test coverage -> import -> report (Sprint 29).

TLDR:
    The self-contained replacement for the `make test-coverage` recipe. Also
    owns Python source-root resolution (ADR-29-10): `--source` defaults to
    `auto`, found from the via index (read-only, bounded, untrusted); an
    explicit `--source` overrides and `--source .` measures the whole project
    through a generated `.via/coveragerc`. The pipeline is a list of numbered
    steps so later phases can add (e.g. JavaScript) steps.
"""

import os
import re
import sqlite3
import subprocess  # nosec B404 - fixed argv lists with sys.executable, no shell
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .coverage import TEST_RUNS_JSON_NAME, import_contexts
from .coverage_rc import RCFILE_ENV, UnsafeCoverageConfig, check_rcfile_env, write_fallback_rc
from .coverage_report import DEFAULT_REPORT_PATH, DEFAULT_SLOW_THRESHOLD, generate_coverage_report
from .source_roots import (
    MAX_ROOTS,
    NON_SOURCE_DIRS,
    WHOLE_PROJECT,
    InvalidSourceRoot,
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
SOURCE_HELP = (
    "Python roots to measure (repeatable). `--source auto` (the default) auto-detects both "
    "Python and JS roots; `--source PKG` affects Python only and `--js-source DIR` JS only; "
    "use `--source . --js-source .` to measure the whole project"
)


@dataclass
class DiscoveryResult:
    """Outcome of index-based Python source discovery."""

    roots: list[str] = field(default_factory=list)
    dropped: int = 0
    truncated: bool = False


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


def _step_index(ctx: PipelineContext) -> int:
    index_cmd = [sys.executable, "-m", "via", "index", "."]
    # argv list, sys.executable, no shell
    if subprocess.run(index_cmd, cwd=str(ctx.root)).returncode != 0:  # nosec B603
        print("Error: indexing failed", file=sys.stderr)
        return EXIT_ERROR
    ctx.cov_sources, ctx.whole_project = _resolve_sources(ctx.root, ctx.requested_sources)
    ctx.child_env = _child_env(ctx.root)
    if ctx.whole_project:
        args = _whole_project_rc_args(ctx.root, ctx.child_env)
        if args is None:
            return EXIT_ERROR
        ctx.cov_config_args = args
    return EXIT_SUCCESS


def _step_pytest(ctx: PipelineContext) -> int:
    pytest_cmd = [
        sys.executable, "-m", "pytest", "-p", "via.pytest_plugin",
        *[f"--cov={src}" for src in ctx.cov_sources],
        *ctx.cov_config_args,
        "--cov-branch", "--cov-context=test",
        *ctx.pytest_args,
    ]
    # argv list, sys.executable, validated roots, no shell
    pytest_rc = subprocess.run(pytest_cmd, cwd=str(ctx.root), env=ctx.child_env).returncode  # nosec B603
    if pytest_rc not in (0, 1):  # 1 == some tests failed; anything else is a run problem
        print(f"Error: pytest exited with code {pytest_rc}", file=sys.stderr)
        return EXIT_ERROR
    if pytest_rc == 1:
        print("Note: some tests failed; analysing the results anyway.")
    return EXIT_SUCCESS


def _step_import(ctx: PipelineContext) -> int:
    return import_contexts(str(ctx.root), str(ctx.root / ".coverage"))


def _step_report(ctx: PipelineContext) -> int:
    return generate_coverage_report(
        str(ctx.root),
        output_path=ctx.output_path,
        slow_threshold=ctx.slow_threshold,
        coverage_file=str(ctx.root / ".coverage"),
    )


Step = tuple[str, Callable[[PipelineContext], int]]


def pipeline_steps() -> list[Step]:
    """The ordered, titled steps of `via coverage run` (numbering is computed from this list)."""
    return [
        ("Indexing project...", _step_index),
        ("Running tests with per-test coverage...", _step_pytest),
        ("Importing per-test coverage...", _step_import),
        ("Generating report...", _step_report),
    ]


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


def run_pipeline(
    project_root: str,
    output_path: str = DEFAULT_REPORT_PATH,
    sources: Iterable[str] | None = None,
    slow_threshold: float = DEFAULT_SLOW_THRESHOLD,
    pytest_args: Iterable[str] = (),
) -> int:
    """Run the whole per-test coverage analysis: index, pytest, import, report.

    Test failures do not abort the pipeline (a failing test is still data);
    pytest usage errors or "no tests collected" do. Sources default to `auto`
    (top-level packages found in the index); an explicit `--source` overrides
    and `--source .` measures the whole project.
    """
    root = Path(project_root).resolve()
    if not _pytest_cov_available():
        print("Error: pytest-cov is required. Install it with: pip install 'via-index[coverage]'", file=sys.stderr)
        return EXIT_ERROR

    requested = _parse_requested_sources(sources, str(root))
    if requested is None:
        return EXIT_USAGE
    if not _prepare_workspace(root):
        return EXIT_ERROR

    ctx = PipelineContext(root, output_path, requested, slow_threshold, list(pytest_args))
    steps = pipeline_steps()
    for number, (title, run_step) in enumerate(steps, start=1):
        print(f"[{number}/{len(steps)}] {title}")
        rc = run_step(ctx)
        if rc != EXIT_SUCCESS:
            return rc
    return EXIT_SUCCESS
