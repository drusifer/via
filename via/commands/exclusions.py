"""What is never production source: the one definition the importer, the report and discovery share.

TLDR:
    `is_excluded_path` is the Python rule, `is_js_production_path` the JavaScript one. Both are pure
    functions over a project-relative POSIX path; the directory lists they use live here and nowhere else.
"""

import re

# Directory names that are never Python production source (also used by discovery).
NON_SOURCE_DIRS = frozenset({
    'tests', 'test', 'testing', '.venv', 'venv', 'env', 'node_modules', 'site-packages',
    'build', 'dist', '__pycache__', '.git', '.via', '.tox',
})

# Extensions of JS/TS source the importer reads and the body-range tightening understands.
JS_SOURCE_SUFFIXES = frozenset({'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts'})
# Test/coverage output folders that ship JS (Python coverage HTML, Playwright, Storybook): never source.
JS_OUTPUT_DIRS_EXTRA = frozenset({'htmlcov', 'playwright-report', 'test-results', 'storybook-static'})
JS_NON_SOURCE_DIRS = frozenset({
    'tests', 'test', '__tests__', 'e2e', '__mocks__', 'node_modules', 'dist', 'build', 'coverage',
    '.git', '.via', 'out', 'target',
}) | JS_OUTPUT_DIRS_EXTRA
# Agent and skill tool folders (ADR-30-2). `agents` is the only non-hidden member and is matched ONLY as the
# first path segment, so `src/agents/planner.js` (real application code) stays measured. The hidden members are
# already excluded by the hidden-directory rule; they are listed so the closed list is explicit and pinned.
AGENT_TOOL_DIRS = frozenset({
    'agents',
    '.agents', '.claude', '.codex', '.continue', '.cursor', '.gemini',
    '.windsurf', '.aider', '.roo', '.cline', '.kiro',
})
# via's own Vitest harness (shipped in via/data/js); matched by basename at any depth so it is excluded wherever
# the package is vendored.
HARNESS_SETUP_NAME = 'via_vitest_setup.mjs'
HARNESS_RANGES_NAME = 'via_v8_ranges.mjs'
TOOL_HARNESS_FILES = frozenset({HARNESS_SETUP_NAME, HARNESS_RANGES_NAME})
JS_TEST_FILE = re.compile(r'\.(test|spec)\.[cm]?[jt]sx?$')


def is_excluded_path(rel_path: str) -> bool:
    """True when a project-relative POSIX path is in the standard Python exclusion set."""
    dirs = [p for p in rel_path.replace('\\', '/').split('/') if p][:-1]
    if not dirs:
        return False
    return (
        dirs[0] in NON_SOURCE_DIRS
        or any((d.startswith('.') and d != '..') or d.endswith('.egg-info') for d in dirs)
    )


def is_js_production_path(rel_path: str) -> bool:
    """True when a project-relative POSIX path is JavaScript/TypeScript production source (ADR-30-2).

    Never production: test-named files, any directory in `JS_NON_SOURCE_DIRS` or a hidden one, a top-level
    agent folder (`AGENT_TOOL_DIRS`, first segment only), and via's own harness files.
    """
    path = rel_path.replace('\\', '/')
    parts = [p for p in path.split('/') if p]
    if JS_TEST_FILE.search(path) or (parts and parts[-1] in TOOL_HARNESS_FILES):
        return False
    if len(parts) > 1 and parts[0] in AGENT_TOOL_DIRS:
        return False
    return not any(p in JS_NON_SOURCE_DIRS or (p.startswith('.') and p != '..') for p in parts[:-1])
