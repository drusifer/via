"""JavaScript (Vitest) detection, tool resolution and per-test capture runs (Sprint 29, ADR-29-1/-8).

TLDR:
    Two separate questions (R1): does this project *intend* to use Vitest
    (package.json lists it, or a vitest.config.* exists) and *can it run* here
    (node on PATH, `node_modules/.bin/vitest` inside the project)? A single
    `vitest run` executes with a generated wrapper config and a setup file that
    snapshot V8 precise coverage after every test. Safety rules (Switch C1-C7,
    C12-C14): never `npx`/`npm`, argv lists with `shell=False`, always
    `vitest run`, bounded run time with process-group kill, the child
    environment is the parent's plus via's own variables, and every generated
    file is written through `via.core.safe_write`.
"""

import errno
import json
import math
import os
import re
import shutil
import signal
import stat
import subprocess  # nosec B404 - fixed argv lists, shell=False
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from via.core.safe_display import safe_display
from .source_roots import (
    AGENT_TOOL_DIRS,
    HARNESS_RANGES_NAME,
    HARNESS_SETUP_NAME,
    HARNESS_WRAPPER_NAME,
    JS_NON_SOURCE_DIRS,
    NON_SOURCE_DIRS,
)
from via.core.safe_write import UnsafePathError, ensure_via_subdir, write_via_file

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "js"
SETUP_NAME = HARNESS_SETUP_NAME
WRAPPER_NAME = HARNESS_WRAPPER_NAME
PACKAGED_JS = (SETUP_NAME, WRAPPER_NAME, HARNESS_RANGES_NAME)
RESULTS_NAME = "results.json"
ROOTS_NAME = "roots.json"
COV_DIR_NAME = "cov"
CONFIG_NAME = "config.json"
MIN_VITEST_MAJOR = 4  # the source-map lookup in the setup file relies on Vitest 4+ internals
SWEEP_ENV = "VIA_JS_OUT"
DEFAULT_TIMEOUT_SECONDS = 600.0
MAX_TIMEOUT_SECONDS = 24 * 3600.0
TIMEOUT_ENV = "VIA_JS_TIMEOUT"
MAX_PACKAGE_JSON_BYTES = 1024 * 1024
MAX_RESULTS_BYTES = 64 * 1024 * 1024
MAX_JS_ARGS = 64
MAX_JS_ARG_LENGTH = 1024
# Variables via adds to the child environment (C4); any pre-existing value is replaced.
ENV_OUT = "VIA_JS_OUT"
ENV_ROOTS = "VIA_JS_ROOTS"
ENV_USER_CONFIG = "VIA_USER_CONFIG"
VIA_ENV_VARS = (ENV_OUT, ENV_ROOTS, ENV_USER_CONFIG)

VITEST_CONFIG_NAMES = tuple(f"vitest.config.{ext}" for ext in ("js", "mjs", "cjs", "ts", "mts", "cts"))
VITE_CONFIG_NAMES = tuple(f"vite.config.{ext}" for ext in ("js", "mjs", "cjs", "ts", "mts", "cts"))
_UNSUPPORTED_FRAMEWORKS = ("jest", "mocha")
_WORKER_FILE = re.compile(r"[0-9]+-[0-9a-f]+\.json")
_SAFE_VERSION = re.compile(r"[0-9A-Za-z.+\-]{1,32}")

# Flags a user must not override through --js-arg (C2). Compared normalised: no dashes, lower case.
_DENIED_LONG = frozenset({
    "config", "root", "dir", "outputfile", "reporter", "setupfiles", "pool", "isolate", "watch",
    "ui", "browser", "inspect", "inspectbrk", "standalone", "pooloptions", "environment",
    "globalsetup", "workspace", "project", "changed", "shard",
})
_DENIED_SHORT = frozenset({"c", "r", "w"})


class InvalidJsArg(ValueError):
    """Raised for a `--js-arg` value that would override via's own run configuration."""


@dataclass
class JsDetection:
    """What the project intends to use (no tools resolved yet)."""

    framework: str | None = None      # 'vitest', or 'jest'/'mocha' (unsupported), or None
    vitest_intent: bool = False
    user_config: str | None = None     # absolute path of the project's own vitest/vite config
    js_dir: str | None = None          # absolute directory holding package.json/vitest config (root or a subdir)
    rel_dir: str = ""                  # js_dir relative to the project root ("" when it is the root)
    others: tuple[str, ...] = ()       # further JS project dirs found but not used

    @property
    def unsupported(self) -> str | None:
        return self.framework if self.framework in _UNSUPPORTED_FRAMEWORKS else None


@dataclass
class JsTooling:
    """Resolved, runnable tools."""

    node: str
    vitest_bin: str
    vitest_version: str | None = None
    node_version: str | None = None


@dataclass
class NotRunnable:
    """Why detected JavaScript cannot run here, and the command to print (never run) as the fix."""

    cause: str
    fix: str


@dataclass
class JsPlan:
    """Detection plus resolution, ready to print and run."""

    detection: JsDetection
    tooling: JsTooling | None = None
    not_runnable: NotRunnable | None = None

    @property
    def runnable(self) -> bool:
        return self.tooling is not None


@dataclass
class JsRunResult:
    """Outcome of one capture run."""

    ok: bool = False
    reason: str = ""
    exit_code: int | None = None
    tests_ran: int = 0
    worker_files: int = 0
    versions: dict[str, str] = field(default_factory=dict)
    unmapped_files: int = 0


# --- Detection and resolution --------------------------------------------------------------------

def _read_package_json(root: Path) -> dict:
    path = root / "package.json"
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_PACKAGE_JSON_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _declared_dependencies(package: dict) -> set[str]:
    names: set[str] = set()
    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        section = package.get(key)
        if isinstance(section, dict):
            names.update(str(name) for name in section)
    return names


def _config_inside_root(root: Path, names: Iterable[str], root_real: str) -> str | None:
    for name in names:
        candidate = root / name
        if candidate.is_file():
            real = os.path.realpath(candidate)
            if os.path.commonpath([real, root_real]) == root_real:
                return real
    return None


# One exclusion list for the whole feature: source_roots owns it (shared with the setup file via config.json).
_SKIP_DIRS = JS_NON_SOURCE_DIRS | NON_SOURCE_DIRS | AGENT_TOOL_DIRS
MAX_SUBDIRS = 200


def _detect_in(directory: Path, root_real: str) -> JsDetection:
    deps = _declared_dependencies(_read_package_json(directory))
    vitest_config = _config_inside_root(directory, VITEST_CONFIG_NAMES, root_real)
    if "vitest" in deps or vitest_config:
        user_config = vitest_config or _config_inside_root(directory, VITE_CONFIG_NAMES, root_real)
        return JsDetection("vitest", True, user_config)
    for framework in _UNSUPPORTED_FRAMEWORKS:
        if framework in deps:
            return JsDetection(framework)
    return JsDetection()


def _subdirectories(root: Path, root_real: str) -> list[Path]:
    found: list[Path] = []
    try:
        with os.scandir(root) as entries:
            for position, entry in enumerate(sorted(entries, key=lambda e: e.name)):
                if position >= MAX_SUBDIRS:
                    break
                if entry.name in _SKIP_DIRS or entry.name.startswith(".") or not entry.is_dir(follow_symlinks=False):
                    continue
                if os.path.commonpath([os.path.realpath(entry.path), root_real]) == root_real:
                    found.append(Path(entry.path))
    except OSError:
        return []
    return found


def detect_javascript(project_root: str | Path) -> JsDetection:
    """Detect JavaScript test intent by reading package.json and listing config names (nothing is executed).

    The project root wins; failing that, the first immediate subdirectory (for example `web/`) that
    declares Vitest is used, and any further ones are reported in `others`.
    """
    root = Path(project_root)
    root_real = os.path.realpath(root)
    here = _detect_in(root, root_real)
    if here.vitest_intent:
        here.js_dir = str(root)
        return here
    nested = [(d, _detect_in(d, root_real)) for d in _subdirectories(root, root_real)]
    vitest_dirs = [(d, det) for d, det in nested if det.vitest_intent]
    if vitest_dirs:
        directory, found = vitest_dirs[0]
        found.js_dir = str(directory)
        found.rel_dir = directory.name
        found.others = tuple(d.name for d, _ in vitest_dirs[1:])
        return found
    return here if here.framework else next((det for _, det in nested if det.framework), here)


def _clean_version(value: object) -> str | None:
    return value if isinstance(value, str) and _SAFE_VERSION.fullmatch(value) else None


def _vitest_version(node_modules_real: str) -> str | None:
    try:
        data = json.loads(Path(node_modules_real, "vitest", "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _clean_version(data.get("version")) if isinstance(data, dict) else None


def _node_version(node: str) -> str | None:
    try:
        # argv list, resolved node binary, no shell; version probe only
        done = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10, shell=False)  # nosec B603
    except (OSError, subprocess.SubprocessError):
        return None
    return _clean_version(done.stdout.strip()) if done.returncode == 0 else None


def _major(version: str | None) -> int | None:
    match = re.match(r"(\d+)\.", version or "")
    return int(match.group(1)) if match else None


def resolve_tooling(js_dir: str | Path, project_root: str | Path | None = None) -> JsTooling | NotRunnable:
    """Resolve `node` and the JS project's own `node_modules/.bin/vitest` (C1); never installs or fetches anything.

    The binary's real path must sit inside the project root (and inside its `node_modules`): a
    symlinked or hoisted `node_modules` that leaves the project is refused for now.
    """
    root = Path(js_dir)
    root_real = os.path.realpath(project_root if project_root is not None else js_dir)
    node = shutil.which("node")
    if node is None:
        return NotRunnable("node was not found on PATH", "install Node.js (https://nodejs.org), then run: npm install")
    modules = root / "node_modules"
    link = modules / ".bin" / "vitest"
    missing = NotRunnable("vitest is not installed (node_modules/.bin/vitest not found)", "npm install")
    if not modules.is_dir() or not os.path.lexists(link):
        return missing
    modules_real = os.path.realpath(modules)
    real = os.path.realpath(link)
    inside = lambda path, base: os.path.commonpath([path, base]) == base  # noqa: E731
    if not (inside(real, root_real) and inside(real, modules_real)) or not os.path.isfile(real):
        return NotRunnable(
            "node_modules/.bin/vitest does not resolve inside the project",
            "npm install inside the project (symlinked, hoisted and monorepo node_modules layouts are not supported yet)",
        )
    version = _vitest_version(modules_real)
    major = _major(version)
    if major is not None and major < MIN_VITEST_MAJOR:
        return NotRunnable(
            f"vitest {version} is too old (per-test capture needs {MIN_VITEST_MAJOR} or newer)",
            "npm install --save-dev vitest@latest",
        )
    return JsTooling(node, real, version, _node_version(node))


def plan_javascript(project_root: str | Path) -> JsPlan:
    """Detect by intent, then resolve tools (R1). Nothing is resolved for projects without Vitest intent."""
    detection = detect_javascript(project_root)
    if not detection.vitest_intent:
        return JsPlan(detection)
    resolved = resolve_tooling(detection.js_dir or project_root, project_root)
    if isinstance(resolved, NotRunnable):
        return JsPlan(detection, not_runnable=resolved)
    return JsPlan(detection, tooling=resolved)


# --- User-facing lines ---------------------------------------------------------------------------

def detected_line(python: bool, plan: JsPlan | None) -> str:
    """The `Detected:` line. A project without JS intent prints exactly `Detected: Python (pytest)`."""
    parts = ["Python (pytest)"] if python else []
    suffix = ""
    if plan is not None:
        if plan.detection.unsupported:
            parts.append(f"JavaScript ({plan.detection.unsupported})")
            suffix = " - unsupported, skipping"
        elif plan.detection.vitest_intent:
            if plan.tooling is not None:
                version = f" {plan.tooling.vitest_version}" if plan.tooling.vitest_version else ""
                parts.append(f"JavaScript (vitest{version})")
            else:
                parts.append("JavaScript (vitest)")
                suffix = f" - not runnable: {plan.not_runnable.cause}" if plan.not_runnable else ""
    return "Detected: " + ", ".join(parts) + suffix


def skipped_line(not_runnable: NotRunnable, python: bool = True) -> str:
    tail = " Continuing Python-only." if python else ""
    return f"JavaScript skipped: {not_runnable.cause}. Fix: {not_runnable.fix}.{tail}"


def not_run_line(reason: str) -> str:
    return f"JavaScript: not run ({reason})"


# --- --js-arg validation (C2) --------------------------------------------------------------------

def _normalise_flag(token: str) -> tuple[bool, str]:
    """Return (is_long, normalised-name) for a flag-like token; the value part after `=` is dropped."""
    long_flag = token.startswith("--")
    name = token[2:] if long_flag else token[1:]
    name = name.split("=", 1)[0]
    if long_flag:
        name = name.split(".", 1)[0]  # `--outputFile.json=x` is still --outputFile
        if name.startswith("no-"):
            name = name[3:]
    return long_flag, name.replace("-", "").replace("_", "").lower()


def validate_js_args(values: Iterable[str] | None) -> list[str]:
    """Check `--js-arg` values; raise `InvalidJsArg` for anything that could replace via's configuration.

    Deliberately a deny-list, not an allow-list: vitest's option set changes between releases, so an
    allow-list would either block legitimate filters and run options or go stale. The list covers the
    flags that move config, root, reporters, pools, setup or coverage, in long form (any dash/case style,
    `--no-` prefix, dotted `--flag.sub=`) and in short form (a single-dash cluster containing `c`, `r` or
    `w`, such as `-uc`, is rejected whole). `--js-arg` is for test filters and run options only.
    """
    args = list(values or [])
    if len(args) > MAX_JS_ARGS:
        raise InvalidJsArg(f"more than {MAX_JS_ARGS} --js-arg values")
    for value in args:
        if not isinstance(value, str) or not value or len(value) > MAX_JS_ARG_LENGTH or any(
            ord(ch) < 32 or ord(ch) == 127 for ch in value
        ):
            raise InvalidJsArg("a --js-arg value is empty, too long or contains control characters")
        if not value.startswith("-") or value == "-":
            continue
        long_flag, name = _normalise_flag(value)
        if long_flag and (name in _DENIED_LONG or name.startswith("coverage")):
            raise InvalidJsArg(f"--js-arg {safe_display(value)} would override via's own configuration")
        if not long_flag and any(letter in _DENIED_SHORT for letter in name.split("=", 1)[0]):
            raise InvalidJsArg(f"--js-arg {safe_display(value)} would override via's own configuration")
    return args


# --- Workspace and run ---------------------------------------------------------------------------

def clamp_timeout(value: object) -> float | None:
    """A finite timeout in [1 s, 24 h], or None when *value* is not a usable number (nan, inf, <= 0, text)."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(seconds) or seconds <= 0:
        return None
    return min(max(seconds, 1.0), MAX_TIMEOUT_SECONDS)


def _timeout_seconds(explicit: float | None) -> float:
    if explicit is not None:
        return clamp_timeout(explicit) or DEFAULT_TIMEOUT_SECONDS
    return clamp_timeout(os.environ.get(TIMEOUT_ENV, "")) or DEFAULT_TIMEOUT_SECONDS


def _remove_generated(path: Path) -> None:
    """Delete a generated regular file; refuse anything else at a name via owns (C6)."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(info.st_mode):
        raise UnsafePathError(f"refusing non-regular file at {path.name}")
    os.unlink(path)


def config_json() -> str:
    """Settings the static setup file reads: the single exclusion list lives in source_roots."""
    return json.dumps({"excluded_segments": sorted(JS_NON_SOURCE_DIRS)})


def prepare_workspace(root: Path) -> Path:
    """Create a clean `.via/js` (C6/C12): fresh setup + wrapper, emptied `cov/`, no stale results."""
    js_dir = ensure_via_subdir(root, ("js",))
    cov_dir = ensure_via_subdir(root, ("js", COV_DIR_NAME))
    with os.scandir(cov_dir) as entries:
        for entry in entries:
            if entry.is_file(follow_symlinks=False):
                os.unlink(entry.path)
    for name in (RESULTS_NAME, ROOTS_NAME, CONFIG_NAME):
        _remove_generated(js_dir / name)
    write_via_file(root, ("js", CONFIG_NAME), config_json())
    for name in PACKAGED_JS:
        write_via_file(root, ("js", name), (DATA_DIR / name).read_bytes())
    return js_dir


def build_argv(tooling: JsTooling, wrapper: Path, js_args: Iterable[str] = ()) -> list[str]:
    """`[node, vitest, 'run', '--config', wrapper, ...]`: `run` is mandatory, watch mode is impossible (C3)."""
    return [tooling.node, tooling.vitest_bin, "run", "--config", str(wrapper), *js_args]


def build_env(js_dir: Path, explicit_roots: list[str] | None, user_config: str | None) -> dict[str, str]:
    """Parent environment (stale via variables dropped) plus only `VIA_JS_OUT` and, when set, roots/config (C4)."""
    env = {key: value for key, value in os.environ.items() if key not in VIA_ENV_VARS}
    env[ENV_OUT] = str(js_dir)
    if explicit_roots:
        env[ENV_ROOTS] = json.dumps(explicit_roots)
    if user_config:
        env[ENV_USER_CONFIG] = user_config
    return env


def _kill_group(proc: subprocess.Popen) -> None:
    """SIGKILL the child's process group (it leads its own session); tolerate an already-empty group."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # pragma: no cover - non-POSIX
            proc.kill()
    except (OSError, ProcessLookupError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:  # pragma: no cover - SIGKILL cannot be ignored
        pass


def sweep_descendants(js_dir: Path, *, env_var: str = SWEEP_ENV) -> int:
    """Kill leftover processes of this run that escaped the group (a test that `setsid`/`detached`).

    On Linux, scan /proc for the run's inherited environment marker. Unreadable entries are skipped.
    """
    needle = b"\0" + os.fsencode(f"{env_var}={js_dir}") + b"\0"
    killed = 0
    open_pid = getattr(os, "pidfd_open", None)
    send_signal = getattr(signal, "pidfd_send_signal", None)
    try:
        entries = os.listdir("/proc")
    except OSError:
        return 0
    for name in entries:
        if not name.isdigit() or int(name) == os.getpid():
            continue
        pid = int(name)
        pidfd = None
        try:
            if open_pid is not None and send_signal is not None:
                try:
                    pidfd = open_pid(pid)
                except OSError as exc:
                    if exc.errno != errno.ENOSYS:
                        continue
            # Pin process identity before reading its marker when the kernel supports it.
            with open(f"/proc/{name}/environ", "rb") as handle:
                data = handle.read(1 << 20)
            if needle in b"\0" + data:
                if pidfd is None:
                    os.kill(pid, signal.SIGKILL)
                else:
                    send_signal(pidfd, signal.SIGKILL)
                killed += 1
        except OSError:
            continue
        finally:
            if pidfd is not None:
                os.close(pidfd)
    return killed


def count_worker_files(js_dir: Path) -> int:
    """Number of well-formed worker artifacts (`<pid>-<hex>.json`, regular files only; `.tmp` ignored)."""
    cov = js_dir / COV_DIR_NAME
    try:
        entries = list(os.scandir(cov))
    except OSError:
        return 0
    return sum(1 for e in entries if _WORKER_FILE.fullmatch(e.name) and e.is_file(follow_symlinks=False))


def count_unmapped_files(js_dir: Path) -> int:
    """Files whose lines could not be mapped back to source (workers record `unmapped_files`)."""
    cov = js_dir / COV_DIR_NAME
    total = 0
    try:
        entries = list(os.scandir(cov))
    except OSError:
        return 0
    for entry in entries:
        if not (_WORKER_FILE.fullmatch(entry.name) and entry.is_file(follow_symlinks=False)):
            continue
        try:
            if entry.stat(follow_symlinks=False).st_size > MAX_RESULTS_BYTES:
                continue
            value = json.loads(Path(entry.path).read_text(encoding="utf-8")).get("unmapped_files", 0)
        except (OSError, ValueError, RecursionError, AttributeError):
            continue
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            total += value
    return total


LARGE_SUITE_TESTS = 500  # above this many tests the per-test capture cost is worth a heads-up


def large_suite_note(tests: int) -> str | None:
    """A one-line heads-up for big suites (capture costs roughly 7 ms per test on jsdom), else None.

    `--js-arg` can narrow a run: test-file paths and `-t <name>` filters are allowed arguments.
    """
    if tests <= LARGE_SUITE_TESTS:
        return None
    seconds = f"{tests * 0.007:.0f}"
    return (
        f"Note: JS capture adds about {seconds} s for {tests} tests (about 7 ms per test on jsdom suites). "
        "Use --no-js to skip JavaScript or --js-arg to narrow the run."
    )


def unmapped_warning(count: int) -> str:
    return (
        f"Warning: JavaScript line numbers could not be mapped to source for {count} file(s) "
        "(unsupported vitest version?); per-test coverage for them may point at the wrong lines"
    )


def tests_reported(js_dir: Path) -> int:
    """Total tests Vitest's JSON reporter says it ran (0 when the report is missing or unreadable)."""
    path = js_dir / RESULTS_NAME
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_RESULTS_BYTES:
            return 0
        total = json.loads(path.read_text(encoding="utf-8")).get("numTotalTests", 0)
    except (OSError, ValueError, RecursionError, AttributeError):
        return 0
    return total if isinstance(total, int) and not isinstance(total, bool) and total > 0 else 0


def run_vitest(
    root: Path,
    plan: JsPlan,
    js_args: Iterable[str] = (),
    explicit_roots: list[str] | None = None,
    timeout: float | None = None,
) -> JsRunResult:
    """Run one `vitest run` with per-test capture. Output streams to the terminal; never raises on run failure."""
    tooling = plan.tooling
    if tooling is None:
        return JsRunResult(reason="vitest is not runnable")
    versions = {"node": tooling.node_version or "unknown", "vitest": tooling.vitest_version or "unknown"}
    try:
        js_dir = prepare_workspace(root)
    except (UnsafePathError, OSError) as exc:
        return JsRunResult(reason=f"cannot prepare .via/js: {safe_display(exc)}", versions=versions)
    argv = build_argv(tooling, js_dir / WRAPPER_NAME, js_args)
    env = build_env(js_dir, explicit_roots, plan.detection.user_config)
    run_cwd = plan.detection.js_dir or str(root)
    limit = _timeout_seconds(timeout)
    sys.stdout.flush()
    sys.stderr.flush()
    # argv list: resolved node + project-local vitest, `run` subcommand, shell=False, no network tool
    proc = subprocess.Popen(  # nosec B603
        argv, cwd=run_cwd, env=env, shell=False, start_new_session=True,
    )
    try:
        code = proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        sweep_descendants(js_dir)
        return JsRunResult(reason=f"vitest timed out after {limit:g}s and was stopped", versions=versions)
    except BaseException:
        _kill_group(proc)
        sweep_descendants(js_dir)
        raise
    _kill_group(proc)  # background children a test left behind
    sweep_descendants(js_dir)
    result = JsRunResult(exit_code=code, versions=versions)
    if code not in (0, 1):
        result.reason = f"vitest exited with code {code}"
        return result
    result.tests_ran = tests_reported(js_dir)
    result.worker_files = count_worker_files(js_dir)
    if not result.tests_ran and not result.worker_files:
        result.reason = "vitest ran no tests (see its output above)"
        return result
    if result.tests_ran and not result.worker_files:
        result.reason = "capture produced no data (tests ran but no per-test coverage was recorded)"
        return result
    result.unmapped_files = count_unmapped_files(js_dir)
    result.ok = True
    return result
