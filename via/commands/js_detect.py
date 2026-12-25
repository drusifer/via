"""JavaScript test intent and the Vitest capture layout under `.via/js` (read-only; nothing here runs anything).

TLDR:
    `detect_javascript` answers one question: does this project intend to use Vitest
    (package.json lists it, or a `vitest.config.*` exists)? `RESULTS_NAME`, `COV_DIR_NAME` and
    `count_worker_files` name and count what the project's own Vitest run wrote with the setup file
    that `via install` generated. The importer and the missing-input guidance share them.
"""

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .exclusions import AGENT_TOOL_DIRS, JS_NON_SOURCE_DIRS, NON_SOURCE_DIRS

RESULTS_NAME = "results.json"
COV_DIR_NAME = "cov"
MAX_PACKAGE_JSON_BYTES = 1024 * 1024
MAX_SUBDIRS = 200

VITEST_CONFIG_NAMES = tuple(f"vitest.config.{ext}" for ext in ("js", "mjs", "cjs", "ts", "mts", "cts"))
_UNSUPPORTED_FRAMEWORKS = ("jest", "mocha")
_WORKER_FILE = re.compile(r"[0-9]+-[0-9a-f]+\.json")
# One exclusion list for the whole feature: `exclusions` owns it.
_SKIP_DIRS = JS_NON_SOURCE_DIRS | NON_SOURCE_DIRS | AGENT_TOOL_DIRS


@dataclass
class JsDetection:
    """What the project intends to use."""

    framework: str | None = None      # 'vitest', or 'jest'/'mocha' (unsupported), or None
    vitest_intent: bool = False
    js_dir: str | None = None          # absolute directory holding package.json/vitest config (root or a subdir)
    others: tuple[str, ...] = ()       # further JS project dirs found but not used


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


def _detect_in(directory: Path, root_real: str) -> JsDetection:
    deps = _declared_dependencies(_read_package_json(directory))
    vitest_config = _config_inside_root(directory, VITEST_CONFIG_NAMES, root_real)
    if "vitest" in deps or vitest_config:
        return JsDetection("vitest", True)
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
    """Detect JavaScript test intent by reading package.json and listing config names.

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
        found.others = tuple(d.name for d, _ in vitest_dirs[1:])
        return found
    return here if here.framework else next((det for _, det in nested if det.framework), here)


def count_worker_files(js_dir: Path) -> int:
    """Number of well-formed worker artifacts (`<pid>-<hex>.json`, regular files only; `.tmp` ignored)."""
    cov = js_dir / COV_DIR_NAME
    try:
        entries = list(os.scandir(cov))
    except OSError:
        return 0
    return sum(1 for e in entries if _WORKER_FILE.fullmatch(e.name) and e.is_file(follow_symlinks=False))
