"""validate_source_root accepts only in-project, shell/argv-safe roots (C9/C19)."""

import os

import pytest

from via.commands.source_roots import (
    InvalidSourceRoot,
    is_excluded_path,
    validate_source_root,
)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "src" / "lib").mkdir(parents=True)
    (tmp_path / "mod.py").write_text("x = 1\n")
    return tmp_path


@pytest.mark.parametrize("value", ["pkg", "pkg/sub", "src/lib", "pkg/", "mod", "src.lib"])
def test_accepts_in_project_roots(project, value):
    assert validate_source_root(value, str(project))


@pytest.mark.parametrize(
    "value",
    [
        "a,b",            # comma
        "a:b",            # colon (also drive letters)
        "C:pkg",
        "a=b",            # equals
        "my pkg",         # space
        "pkg\t",          # tab
        "pkg\x1b[0m",     # control
        "pkg\n",          # newline
        "pkg\x00",        # NUL
        "-pkg",           # leading dash (argv option injection)
        "--cov-config=x",
        "../outside",     # traversal
        "pkg/../src",
        "/etc",           # absolute
        "a\\b",           # backslash
        "pkg//sub",       # empty segment
        "./pkg",          # dot segment
        ".",              # whole-project only when explicitly allowed
        "",
        "x" * 5000,
        "node_modules",
        "pkg/.git",
        ".via",
        "does-not-exist",
    ],
)
def test_rejects_hostile_or_unusable_roots(project, value):
    with pytest.raises(InvalidSourceRoot):
        validate_source_root(value, str(project))


def test_dot_is_accepted_only_as_whole_project(project):
    assert validate_source_root(".", str(project), allow_whole_project=True) == "."


def test_symlink_out_of_project_is_rejected(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    os.symlink(outside, project / "escape")

    with pytest.raises(InvalidSourceRoot):
        validate_source_root("escape", str(project))


def test_symlink_inside_project_is_accepted(project):
    os.symlink(project / "pkg", project / "alias")

    assert validate_source_root("alias", str(project)) == "alias"


def test_error_message_never_echoes_the_value(project):
    with pytest.raises(InvalidSourceRoot) as info:
        validate_source_root("evil\x1b[31m,x", str(project))

    assert "evil" not in str(info.value)


@pytest.mark.parametrize(
    "rel, excluded",
    [
        ("tests/test_a.py", True),
        (".venv/lib/x.py", True),
        ("venv/x.py", True),
        ("node_modules/a/b.js", True),
        (".git/x.py", True),
        (".via/x.py", True),
        ("build/x.py", True),
        ("dist/x.py", True),
        ("foo.egg-info/x.py", True),
        (".tox/x.py", True),
        (".hidden/x.py", True),
        ("pkg/core.py", False),
        ("pkg/tests/helper.py", False),
        ("setup.py", False),
        ("../site-packages/x.py", False),
    ],
)
def test_is_excluded_path(rel, excluded):
    assert is_excluded_path(rel) is excluded


# --- Sprint 30 pins: one list per concern, Python scope untouched (ADR-30-2) ----------------------

def test_the_python_exclusion_lists_are_unchanged():
    from via.commands import source_roots

    assert source_roots.NON_SOURCE_DIRS == frozenset({
        'tests', 'test', 'testing', '.venv', 'venv', 'env', 'node_modules', 'site-packages',
        'build', 'dist', '__pycache__', '.git', '.via', '.tox',
    })
    assert source_roots.STANDARD_OMIT_PATTERNS == (
        'tests/*', '.venv/*', 'venv/*', 'node_modules/*', '.git/*', '.via/*',
        'build/*', 'dist/*', '*.egg-info/*', '.tox/*',
    )
    assert not source_roots.is_excluded_path('agents/tools/x.py')


def test_python_discovery_ignores_agent_folders_without_a_package(tmp_path):
    import sqlite3

    from via.commands.source_roots import discover_source_packages_ex

    for directory in ('agents/tools', '.agents/skills/p', 'pkg'):
        (tmp_path / directory).mkdir(parents=True)
    (tmp_path / '.via').mkdir()
    conn = sqlite3.connect(tmp_path / '.via' / 'index.db')
    conn.execute("CREATE TABLE files (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL)")
    conn.executemany("INSERT INTO files (path) VALUES (?)", [
        ('agents/tools/x.py',), ('.agents/skills/p/__init__.py',), ('pkg/__init__.py',),
    ])
    conn.commit()
    conn.close()

    assert discover_source_packages_ex(str(tmp_path)).roots == ['pkg']


def test_the_javascript_exclusion_lists_are_closed_and_pinned():
    from pathlib import Path

    from via.commands import js_runner, source_roots
    from via.commands.capture_install import GENERATED_FILES
    from via.commands.source_roots import (
        AGENT_TOOL_DIRS,
        JS_NON_SOURCE_DIRS,
        JS_OUTPUT_DIRS_EXTRA,
        TOOL_HARNESS_FILES,
    )

    assert AGENT_TOOL_DIRS == frozenset({
        'agents', '.agents', '.claude', '.codex', '.continue', '.cursor', '.gemini',
        '.windsurf', '.aider', '.roo', '.cline', '.kiro',
    })
    assert JS_OUTPUT_DIRS_EXTRA == frozenset({'htmlcov', 'playwright-report', 'test-results', 'storybook-static'})
    assert JS_OUTPUT_DIRS_EXTRA <= JS_NON_SOURCE_DIRS
    assert 'agents' not in JS_NON_SOURCE_DIRS  # first-segment rule only: src/agents/ stays measured
    assert set(GENERATED_FILES) == TOOL_HARNESS_FILES
    assert TOOL_HARNESS_FILES == {p.name for p in (Path(source_roots.__file__).parent.parent / 'data' / 'js').glob('*.mjs')}
    assert js_runner._SKIP_DIRS >= JS_NON_SOURCE_DIRS | AGENT_TOOL_DIRS
    assert source_roots.HARNESS_SETUP_NAME == js_runner.SETUP_NAME


def test_the_default_report_never_lands_in_scanned_source():
    from via.commands.coverage_report import DEFAULT_REPORT_PATH
    from via.commands.source_roots import JS_NON_SOURCE_DIRS

    assert DEFAULT_REPORT_PATH.split('/')[0] in JS_NON_SOURCE_DIRS
    assert DEFAULT_REPORT_PATH.endswith('.html')
