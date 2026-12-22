"""Pytest plugin that records per-test outcome/duration for `via coverage`.

TLDR:
    Writes .via/test_runs.json (status/duration/last-run per test id) at
    session end. `via coverage run` loads it with `-p via.pytest_plugin`;
    `via coverage import-contexts` imports it into the test_runs table.
    Shipped in the package so any project can be analysed without a
    project-specific conftest.py.
"""

import json
import os
import sys
import time
from pathlib import Path

from via.core.pytest_evidence import (
    PYTEST_EVIDENCE_CAPTURE_ENV,
    PYTEST_EVIDENCE_PLAN_ENV,
    pytest_session_revisions as _session_revisions,
)
from via.core.safe_write import UnsafePathError, write_via_file

_TEST_RUNS: dict = {}
_EVIDENCE_REVISIONS: dict = {}

_STATUS_BY_OUTCOME = {
    'passed': 'pass',
    'failed': 'fail',
    'skipped': 'skip',
}


def pytest_sessionstart(session):
    global _EVIDENCE_REVISIONS
    plan = os.environ.get(PYTEST_EVIDENCE_PLAN_ENV)
    _EVIDENCE_REVISIONS = _session_revisions(str(session.config.rootpath), plan) if plan else {}


def pytest_runtest_logreport(report):
    entry = _TEST_RUNS.setdefault(
        report.nodeid, {'duration': 0.0, 'status': None}
    )
    entry['duration'] += report.duration

    if report.when == 'call':
        entry['status'] = _STATUS_BY_OUTCOME.get(report.outcome, 'error')  # plugin outcomes such as `rerun` are not a result
        entry['expected_failure'] = hasattr(report, 'wasxfail')
    elif report.when in ('setup', 'teardown') and report.outcome == 'failed':
        # A setup/teardown failure means the test body may never have run —
        # record 'error' unless a 'call' phase already reported a real result.
        if entry['status'] is None:
            entry['status'] = 'error'
    elif report.when == 'setup' and report.outcome == 'skipped':
        if entry['status'] is None:
            entry['status'] = 'skip'


def _complete_capture(session, exitstatus) -> bool:
    """Only a completed default-scope session supplies whole-test assertion evidence."""
    config = session.config
    if exitstatus not in (0, 1) or session.testscollected != len(_TEST_RUNS):
        return False
    if any(config.getoption(option, default=None) for option in (
        'keyword', 'markexpr', 'lf', 'stepwise', 'deselect', 'collectonly',
        'ignore', 'ignore_glob', 'pyargs', 'maxfail', 'continue_on_collection_errors',
    )):
        return False
    base = Path(config.invocation_params.dir)
    defaults = config.getini('testpaths') or ['.']
    expected = {(Path(config.rootpath) / path).resolve() for path in defaults}
    return {(base / arg).resolve() for arg in config.args} == expected


def pytest_sessionfinish(session, exitstatus):
    if not _TEST_RUNS:
        return
    now = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())
    payload = {
        test_id: {
            'status': data['status'] or 'error',
            'duration_seconds': data['duration'],
            'last_run_at': now,
        }
        for test_id, data in _TEST_RUNS.items()
    }
    if _EVIDENCE_REVISIONS and hasattr(session, 'testscollected'):
        complete = _complete_capture(session, exitstatus)
        for test_id, run in payload.items():
            if test_id.split('::', 1)[0] in _EVIDENCE_REVISIONS:
                run.update(
                    evidence_complete=complete,
                    evidence_capture_id=os.environ.get(PYTEST_EVIDENCE_CAPTURE_ENV),
                    expected_failure=_TEST_RUNS[test_id].get('expected_failure', False),
                    evidence_revisions=_EVIDENCE_REVISIONS,
                )
    try:
        write_via_file(str(session.config.rootdir), ('test_runs.json',), json.dumps(payload, indent=2))
    except (UnsafePathError, OSError) as exc:
        print(f"via: could not write .via/test_runs.json: {exc}", file=sys.stderr)
