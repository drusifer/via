"""The one definition of what is never production source (Python rule, JavaScript rule, pinned lists)."""

from pathlib import Path

import pytest

from via.commands import exclusions, js_detect
from via.commands.capture_install import GENERATED_FILES
from via.commands.exclusions import (
    AGENT_TOOL_DIRS,
    JS_NON_SOURCE_DIRS,
    JS_OUTPUT_DIRS_EXTRA,
    TOOL_HARNESS_FILES,
    is_excluded_path,
)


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


def test_the_python_exclusion_list_is_pinned():
    assert exclusions.NON_SOURCE_DIRS == frozenset({
        'tests', 'test', 'testing', '.venv', 'venv', 'env', 'node_modules', 'site-packages',
        'build', 'dist', '__pycache__', '.git', '.via', '.tox',
    })
    assert not is_excluded_path('agents/tools/x.py')


def test_the_javascript_exclusion_lists_are_closed_and_pinned():
    assert AGENT_TOOL_DIRS == frozenset({
        'agents', '.agents', '.claude', '.codex', '.continue', '.cursor', '.gemini',
        '.windsurf', '.aider', '.roo', '.cline', '.kiro',
    })
    assert JS_OUTPUT_DIRS_EXTRA == frozenset({'htmlcov', 'playwright-report', 'test-results', 'storybook-static'})
    assert JS_OUTPUT_DIRS_EXTRA <= JS_NON_SOURCE_DIRS
    assert 'agents' not in JS_NON_SOURCE_DIRS  # first-segment rule only: src/agents/ stays measured
    assert set(GENERATED_FILES) == TOOL_HARNESS_FILES
    assert TOOL_HARNESS_FILES == {p.name for p in (Path(exclusions.__file__).parent.parent / 'data' / 'js').glob('*.mjs')}
    assert js_detect._SKIP_DIRS >= JS_NON_SOURCE_DIRS | AGENT_TOOL_DIRS


def test_the_default_report_never_lands_in_scanned_source():
    from via.commands.coverage_report import DEFAULT_REPORT_PATH

    assert DEFAULT_REPORT_PATH.split('/')[0] in JS_NON_SOURCE_DIRS
    assert DEFAULT_REPORT_PATH.endswith('.html')
