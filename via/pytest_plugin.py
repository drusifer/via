"""Pytest plugin that records per-test outcome/duration for `via coverage`.

TLDR:
    Writes .via/test_runs.json (status/duration/last-run per test id) at
    session end. `via coverage run` loads it with `-p via.pytest_plugin`;
    `via coverage import-contexts` imports it into the test_runs table.
    Shipped in the package so any project can be analysed without a
    project-specific conftest.py.
"""

import json
import sys
import time

from via.core.safe_write import UnsafePathError, write_via_file

_TEST_RUNS: dict = {}

_STATUS_BY_OUTCOME = {
    'passed': 'pass',
    'failed': 'fail',
    'skipped': 'skip',
}


def pytest_runtest_logreport(report):
    entry = _TEST_RUNS.setdefault(
        report.nodeid, {'duration': 0.0, 'status': None}
    )
    entry['duration'] += report.duration

    if report.when == 'call':
        entry['status'] = _STATUS_BY_OUTCOME.get(report.outcome, 'error')  # plugin outcomes such as `rerun` are not a result
    elif report.when in ('setup', 'teardown') and report.outcome == 'failed':
        # A setup/teardown failure means the test body may never have run —
        # record 'error' unless a 'call' phase already reported a real result.
        if entry['status'] is None:
            entry['status'] = 'error'
    elif report.when == 'setup' and report.outcome == 'skipped':
        if entry['status'] is None:
            entry['status'] = 'skip'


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
    try:
        write_via_file(str(session.config.rootdir), ('test_runs.json',), json.dumps(payload, indent=2))
    except (UnsafePathError, OSError) as exc:
        print(f"via: could not write .via/test_runs.json: {exc}", file=sys.stderr)
