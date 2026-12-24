"""Helpers for the named coverage fixture projects (Sprint 29 Task 2.0, R6).

Projects live in ``tests/fixtures/coverage_projects/<name>``; see the README there.
"""

import os
import shutil
import subprocess
from pathlib import Path

from via.commands.capture_install import generate_files

REPO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = REPO_ROOT / "tests" / "fixtures" / "coverage_projects"
REPO_NODE_MODULES = REPO_ROOT / "node_modules"
VITEST_BIN = REPO_NODE_MODULES / ".bin" / "vitest"

PROJECT_NAMES = (
    "py_only", "js_only", "mixed", "node_missing",
    "py_src_layout", "js_src_layout", "monorepo", "nothing_found",
)

NODE_AVAILABLE = shutil.which("node") is not None and VITEST_BIN.exists()


def copy_project(name, dest, link_node_modules=False):
    """Copy fixture *name* into *dest* (created) and return its path.

    With ``link_node_modules`` a ``node_modules`` symlink to the repo's own is created
    inside *dest* (never in the committed tree) so vitest resolves.
    """
    if name not in PROJECT_NAMES:
        raise ValueError(f"unknown coverage fixture project: {name}")
    dest = Path(dest) / name
    shutil.copytree(PROJECTS_DIR / name, dest)
    if any(dest.rglob("vitest.config.ts")):  # the owner's one-time `via install`; their configs list the setup file
        generate_files(str(dest))
    if link_node_modules:
        link_vitest_modules(dest)
    return dest


def link_vitest_modules(project_dir):
    """Give *project_dir* (or its ``web/`` for mixed) a project-local ``node_modules`` that runs the repo's vitest.

    ``via coverage run`` refuses a ``node_modules`` (or ``.bin/vitest``) that resolves outside the project,
    so a plain symlink to the repo's directory no longer works: ``vitest`` itself is copied (3 MB) and
    every other package is a symlink into the repo's own ``node_modules``.
    """
    target = Path(project_dir) / "node_modules"
    target.mkdir()
    for entry in REPO_NODE_MODULES.iterdir():
        if entry.name not in (".bin", "vitest"):
            (target / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
    shutil.copytree(REPO_NODE_MODULES / "vitest", target / "vitest", symlinks=True)
    (target / ".bin").mkdir()
    (target / ".bin" / "vitest").symlink_to("../vitest/vitest.mjs")
    return target


def path_without_node(path=None):
    """Return a PATH string with every directory providing node or npm removed."""
    kept = []
    for entry in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep):
        if not entry:
            continue
        if any(os.access(os.path.join(entry, tool), os.X_OK) for tool in ("node", "nodejs", "npm", "npx")):
            continue
        kept.append(entry)
    return os.pathsep.join(kept)


def run_vitest(project_dir, *args, timeout=60):
    """Run the repo's vitest binary directly (no npx) inside *project_dir*."""
    return subprocess.run(
        [str(VITEST_BIN), "run", "--reporter=json", *args],
        capture_output=True, text=True, cwd=str(project_dir), timeout=timeout,
    )
