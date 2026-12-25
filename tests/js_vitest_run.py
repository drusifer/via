"""Run a project's own Vitest with via's capture setup, as a project owner's `via:vitest` task does.

Test helper only: VIA itself never starts a test runner. The capture tests use it to produce real
worker files and `results.json`, which the harness and importer tests then read.
"""

import json
import os
import re
import shutil
import signal
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from via.commands.capture_install import vitest_flags
from via.commands.js_detect import COV_DIR_NAME, RESULTS_NAME, count_worker_files, detect_javascript
from via.core.safe_write import ensure_via_subdir

TIMEOUT_SECONDS = 600
_WORKER_FILE = re.compile(r"[0-9]+-[0-9a-f]+\.json")


@dataclass
class VitestRun:
    ok: bool = False
    reason: str = ""
    exit_code: int | None = None
    tests_ran: int = 0
    worker_files: int = 0
    unmapped_files: int = 0


def vitest_command(root: Path) -> list[str]:
    """`node <project vitest> run`: the project's own Vitest, never `npx`."""
    js_dir = Path(detect_javascript(root).js_dir or root)
    node = shutil.which("node")
    link = js_dir / "node_modules" / ".bin" / "vitest"
    assert node and os.path.lexists(link), "node and the project's Vitest are required"
    return [node, os.path.realpath(link), "run"]


def _prepare_workspace(root: Path) -> Path:
    """Empty `.via/js/cov` (unlinking symlinks, never following them) and drop the old results."""
    js_dir = ensure_via_subdir(root, ("js",))
    with os.scandir(ensure_via_subdir(root, ("js", COV_DIR_NAME))) as entries:
        for entry in entries:
            if not entry.is_dir(follow_symlinks=False):
                os.unlink(entry.path)
    results = js_dir / RESULTS_NAME
    if os.path.lexists(results):
        os.unlink(results)
    return js_dir


def _tests_reported(js_dir: Path) -> int:
    path = js_dir / RESULTS_NAME
    try:
        total = json.loads(path.read_text(encoding="utf-8")).get("numTotalTests", 0)
    except (OSError, ValueError, AttributeError):
        return 0
    return total if isinstance(total, int) and total > 0 else 0


def _unmapped_files(js_dir: Path) -> int:
    total = 0
    for path in sorted((js_dir / COV_DIR_NAME).glob("*.json")):
        if not _WORKER_FILE.fullmatch(path.name) or not stat.S_ISREG(os.lstat(path).st_mode):
            continue
        value = json.loads(path.read_text(encoding="utf-8")).get("unmapped_files", 0)
        total += value if isinstance(value, int) and value > 0 else 0
    return total


def run_vitest(root: Path) -> VitestRun:
    """One `vitest run` with per-test capture; output streams to the terminal; never raises on a test failure."""
    js_dir = _prepare_workspace(root)
    argv = [*vitest_command(root), *vitest_flags(str(js_dir / RESULTS_NAME))]
    env = {key: value for key, value in os.environ.items() if key != "VIA_CAPTURE"}
    env["VIA_CAPTURE"] = "1"
    cwd = detect_javascript(root).js_dir or str(root)
    proc = subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True)
    try:
        code = proc.wait(timeout=TIMEOUT_SECONDS)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # children a test left behind
        except OSError:
            pass
        proc.wait()
    result = VitestRun(exit_code=code, tests_ran=_tests_reported(js_dir), worker_files=count_worker_files(js_dir))
    if code not in (0, 1):
        result.reason = f"vitest exited with code {code}"
    elif not result.tests_ran and not result.worker_files:
        result.reason = "vitest ran no tests"
    elif result.tests_ran and not result.worker_files:
        result.reason = "capture produced no data"
    else:
        result.unmapped_files = _unmapped_files(js_dir)
        result.ok = True
    return result
