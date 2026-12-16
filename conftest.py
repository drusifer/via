"""Root pytest conftest.

TLDR:
    Two independent things:
    1. Redirects test subprocess.run(['via', ...]) calls to run in-process
       (tests/via_runner.py) instead of spawning a real subprocess. This was
       previously invisible to `pytest --cov` (coverage.py can't see inside a
       subprocess), so ~1/3 of the suite falsely looked untested under
       per-test coverage. Long-running server/daemon invocations (`mcp
       serve`, `index -w`, or any call passing stdin `input=`) are left as
       real subprocesses since they need genuine process semantics.
    2. Captures per-test outcome (pass/fail/error/skip) and total duration for
       every test in the session, writing them to .via/test_runs.json at
       session end. Consumed by `via coverage import-contexts` (Sprint 27) to
       populate the test_runs table alongside per-test coverage attribution.
"""

import base64
import json
import os
import subprocess
from pathlib import Path

from tests.via_runner import run_via

_real_subprocess_run = subprocess.run


def _via_invocation_args(cmd):
    """Return the via CLI args if *cmd* invokes via, else None."""
    if not cmd:
        return None
    if cmd[0] == 'via':
        return list(cmd[1:])
    if len(cmd) >= 3 and Path(str(cmd[0])).stem.startswith('python') and cmd[1] == '-m' and cmd[2] == 'via':
        return list(cmd[3:])
    return None


def _patched_subprocess_run(cmd, *args, **kwargs):
    via_args = _via_invocation_args(cmd)
    is_long_running = (
        via_args is not None
        and (via_args[:2] == ['mcp', 'serve'] or '-w' in via_args or '--watch' in via_args)
    )
    if via_args is not None and not is_long_running and 'input' not in kwargs:
        cwd = kwargs.get('cwd') or os.getcwd()
        return run_via(cwd, *via_args)
    return _real_subprocess_run(cmd, *args, **kwargs)


subprocess.run = _patched_subprocess_run

pytest_plugins = ["via.pytest_plugin"]

_BASE_COV_PROCESS_CONFIG: str | None = None


def _set_subprocess_coverage_context(context: str | None) -> None:
    """Update coverage.py's serialized subprocess config with the active test context."""
    global _BASE_COV_PROCESS_CONFIG
    raw = os.environ.get('COVERAGE_PROCESS_CONFIG')
    if not raw:
        return
    if _BASE_COV_PROCESS_CONFIG is None:
        _BASE_COV_PROCESS_CONFIG = raw
    if context is None:
        os.environ['COVERAGE_PROCESS_CONFIG'] = _BASE_COV_PROCESS_CONFIG
        return
    try:
        data = json.loads(base64.b64decode(_BASE_COV_PROCESS_CONFIG))
        data['context'] = context
        os.environ['COVERAGE_PROCESS_CONFIG'] = base64.b64encode(
            json.dumps(data).encode()
        ).decode()
    except Exception:
        pass


def pytest_runtest_setup(item):
    _set_subprocess_coverage_context(f'{item.nodeid}|run')


def pytest_runtest_teardown(item, nextitem):
    _set_subprocess_coverage_context(None)
