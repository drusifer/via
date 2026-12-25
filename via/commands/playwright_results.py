"""Validate and import local Playwright JSON results into the shared test inventory."""

import hashlib
import json
import sqlite3
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_int_in,
    load_untrusted_json,
)
from via.db.store import DatabaseStore

from .exclusions import JS_SOURCE_SUFFIXES

RUNNER = 'playwright'
LANGUAGE = 'javascript'
MAX_REPORT_BYTES = 16 * 1024 * 1024
MAX_CASES = 20_000
MAX_ATTEMPTS = 32
MAX_REPEATS = 256
MAX_PROJECTS = 128
MAX_DURATION_MS = 24 * 60 * 60 * 1000
MAX_TITLE_LENGTH = 512
MAX_TITLE_DEPTH = 16
MAX_TITLE_PATH_BYTES = 4096
MAX_PATH_LENGTH = 1024
NATIVE_STATUSES = frozenset({'passed', 'failed', 'skipped', 'timedOut', 'interrupted'})
OUTCOMES = frozenset({'expected', 'unexpected', 'skipped', 'flaky'})
OUTCOME_STATUS = {'expected': 'pass', 'flaky': 'pass', 'unexpected': 'fail', 'skipped': 'skip'}


class _Rejected(ValueError):
    """An artifact issue identified by a fixed, printable reason code."""


@dataclass(frozen=True)
class _Case:
    test_id: str
    status: str
    duration_seconds: float
    details: dict[str, Any]


def _object(value: object) -> dict:
    if not isinstance(value, dict):
        raise _Rejected('invalid-artifact')
    return value


def _items(value: object, maximum: int = MAX_CASES) -> list:
    if not isinstance(value, list) or len(value) > maximum:
        raise _Rejected('invalid-artifact')
    return value


def _text(value: object, maximum: int, *, allow_empty: bool = False) -> str:
    if allow_empty and value == '':
        return ''
    if not is_clean_string(value, maximum) or any(
        unicodedata.category(ch) in {'Cf', 'Zl', 'Zp'} for ch in value
    ):
        raise _Rejected('invalid-text')
    return value


def _enum(value: object, allowed: frozenset[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise _Rejected('invalid-outcome')
    return value


def _timestamp(value: object) -> str:
    stamp = _text(value, 40)
    try:
        parsed = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if parsed.utcoffset() is not None:
            return parsed.astimezone(timezone.utc).isoformat(timespec='milliseconds')
    except (ValueError, OverflowError):
        pass
    raise _Rejected('invalid-timestamp')


def _under_root(path: Path, root: Path) -> Path:
    try:
        real = path.resolve(strict=True)
        real.relative_to(root)
        return real
    except (OSError, RuntimeError, ValueError):
        raise _Rejected('unsafe-spec-path') from None


def _spec_path(value: object, reporter_root: Path, root: Path) -> str:
    path = _text(value, MAX_PATH_LENGTH)
    if '\\' in path or ':' in path or any(part in ('', '.', '..') for part in path.split('/')):
        raise _Rejected('unsafe-spec-path')
    if Path(path).suffix.lower() not in JS_SOURCE_SUFFIXES:
        raise _Rejected('unsafe-spec-path')
    real = _under_root(reporter_root / path, root)
    if not real.is_file():
        raise _Rejected('unsafe-spec-path')
    return _text(real.relative_to(root).as_posix(), MAX_PATH_LENGTH)


def _projects(config: dict) -> dict[str, tuple[str, int]]:
    projects = {}
    for item in _items(config.get('projects'), MAX_PROJECTS):
        project = _object(item)
        key = _text(project.get('id'), MAX_TITLE_LENGTH)
        name = _text(project.get('name'), MAX_TITLE_LENGTH, allow_empty=True)
        repeats = project.get('repeatEach')
        if key in projects or not is_int_in(repeats, 1, MAX_REPEATS):
            raise _Rejected('invalid-project')
        projects[key] = (name, repeats)
    if not projects:
        raise _Rejected('invalid-project')
    return projects


def _specs(suite: dict, titles: tuple[str, ...] = ()):
    for item in _items(suite.get('specs', [])):
        spec = _object(item)
        title_path = (*titles, _text(spec.get('title'), MAX_TITLE_LENGTH))
        if len(title_path) > MAX_TITLE_DEPTH or sum(len(title.encode()) for title in title_path) > MAX_TITLE_PATH_BYTES:
            raise _Rejected('invalid-title-path')
        yield spec, title_path
    for item in _items(suite.get('suites', [])):
        child = _object(item)
        title = _text(child.get('title'), MAX_TITLE_LENGTH, allow_empty=True)
        if len(titles) >= MAX_TITLE_DEPTH:
            raise _Rejected('invalid-title-path')
        yield from _specs(child, (*titles, title))


def _attempt(value: object, retry: int) -> tuple[str, float]:
    item = _object(value)
    native = _enum(item.get('status'), NATIVE_STATUSES)
    duration = item.get('duration')
    if (not is_int_in(item.get('retry'), retry, retry)
            or type(duration) not in (int, float) or not 0 <= duration <= MAX_DURATION_MS):
        raise _Rejected('invalid-attempt')
    if native == 'failed':
        for error in [item.get('error'), *_items(item.get('errors', []), MAX_ATTEMPTS)]:
            message = error.get('message') if isinstance(error, dict) else None
            if isinstance(message, str) and "launch: executable doesn't exist" in message[:512].lower():
                raise _Rejected('browser-unavailable')
    return native, duration


def _reported_outcome(expected: str, attempts: list[tuple[str, float]]) -> str:
    observed = [status for status, _ in attempts if status not in ('skipped', 'interrupted')]
    if not observed:
        return 'skipped'
    if all(status == expected for status in observed):
        return 'expected'
    expected_skip = expected == 'skipped' and any(status == 'skipped' for status, _ in attempts)
    if expected not in observed and not expected_skip:
        return 'unexpected'
    return 'flaky'


def _case(
    test: dict, project: str, project_name: str, path: str, titles: tuple[str, ...],
    repeat: int,
) -> _Case:
    expected = _enum(test.get('expectedStatus'), NATIVE_STATUSES)
    outcome = _enum(test.get('status'), OUTCOMES)
    attempts = [_attempt(item, retry) for retry, item in enumerate(_items(test.get('results'), MAX_ATTEMPTS))]
    if outcome != _reported_outcome(expected, attempts):
        raise _Rejected('inconsistent-outcome')
    if any(status == 'interrupted' for status, _ in attempts) or (not attempts and expected != 'skipped'):
        raise _Rejected('incomplete-run')
    final =attempts[-1][0] if attempts else 'skipped'
    status = 'error' if final == 'interrupted' else OUTCOME_STATUS[outcome]
    details = {
        'project': project, 'spec_path': path, 'title_path': list(titles), 'repeat_index': repeat,
        'outcome': outcome, 'expected_status': expected, 'final_status': final,
        'attempts': [
            {'retry': retry, 'status': native, 'duration_seconds': millis / 1000}
            for retry, (native, millis) in enumerate(attempts)
        ],
    }
    if project_name != project:
        details['project_name'] = project_name
    key = json.dumps([project, path, titles, repeat], ensure_ascii=False, separators=(',', ':'))
    test_id = f'{RUNNER}:{hashlib.sha256(key.encode()).hexdigest()}'
    return _Case(test_id, status, sum(millis for _, millis in attempts) / 1000, details)


def _parse_report(document: object, root: Path) -> tuple[str, list[_Case]]:
    report = _object(document)
    errors = _items(report.get('errors'))
    for error in errors:
        message = error.get('message') if isinstance(error, dict) else None
        if isinstance(message, str) and 'config.webServer' in message[:512]:
            raise _Rejected('server-setup')
    if errors:
        raise _Rejected('runner-error')
    config = _object(report.get('config'))
    reporter_path = Path(_text(config.get('rootDir'), MAX_PATH_LENGTH))
    if not reporter_path.is_absolute():
        raise _Rejected('unsafe-spec-path')
    reporter_root = _under_root(reporter_path, root)
    if not reporter_root.is_dir():
        raise _Rejected('unsafe-spec-path')
    if config.get('shard') is not None:
        raise _Rejected('incomplete-run')
    projects = _projects(config)
    stats = _object(report.get('stats'))
    started = _timestamp(stats.get('startTime'))
    outcomes: Counter[str] = Counter()
    groups: dict[tuple[str, str, tuple[str, ...]], set[int]] = {}
    cases = []
    count = 0
    paths: dict[str, str] = {}
    for item in _items(report.get('suites')):
        suite = _object(item)
        file = _text(suite.get('file'), MAX_PATH_LENGTH)
        if file not in paths:
            paths[file] = _spec_path(file, reporter_root, root)
        for spec, titles in _specs(suite):
            if spec.get('file') != file:
                raise _Rejected('unsafe-spec-path')
            for value in _items(spec.get('tests'), MAX_PROJECTS * MAX_REPEATS):
                count += 1
                if count > MAX_CASES:
                    raise _Rejected('too-many-tests')
                test = _object(value)
                project = _text(test.get('projectId'), MAX_TITLE_LENGTH)
                if project not in projects or test.get('projectName') != projects[project][0]:
                    raise _Rejected('invalid-project')
                name, repeats = projects[project]
                # Built-in JSON can merge repeats into one spec and omit indices.
                # Only a producer with the TestCase repeat index can disambiguate those entries.
                repeat = test.get('repeatEachIndex', 0 if repeats == 1 else None)
                if not is_int_in(repeat, 0, repeats - 1):
                    raise _Rejected('ambiguous-repeat')
                indices = groups.setdefault((project, paths[file], titles), set())
                if repeat in indices:
                    raise _Rejected('duplicate-test')
                indices.add(repeat)
                cases.append(_case(test, project, name, paths[file], titles, repeat))
                outcomes[test['status']] += 1
    if not count:
        raise _Rejected('empty-results')
    if any(len(indices) != projects[key[0]][1] for key, indices in groups.items()):
        raise _Rejected('incomplete-repeats')
    if any(not is_int_in(stats.get(outcome), outcomes[outcome], outcomes[outcome]) for outcome in OUTCOMES):
        raise _Rejected('inconsistent-stats')
    return started, sorted(cases, key=lambda case: case.test_id)


def _digest(cases: list[_Case]) -> str:
    digest = hashlib.sha256()
    for case in cases:
        data = json.dumps([case.test_id, case.status, case.duration_seconds, case.details],
                          ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        digest.update(data.encode())
        digest.update(b'\n')
    return digest.hexdigest()


def _publish(store: DatabaseStore, cases: list[_Case], event: dict) -> None:
    store.begin_transaction(immediate=True)
    try:
        capture = store.get_runner_capture(RUNNER)
        if event['status'] == 'complete':
            for case in cases:
                store.get_or_create_test_symbol(case.test_id, LANGUAGE, RUNNER)
            store.clear_runner_covered_by(RUNNER)
            store.clear_test_runs(runner=RUNNER)
            for case in cases:
                written = store.upsert_test_run(
                    case.test_id, case.status, case.duration_seconds, event['started_at'],
                    language=LANGUAGE, runner=RUNNER, details=case.details,
                )
                if not written:
                    raise sqlite3.IntegrityError("test run ID is already owned by another runner")
            capture['published'] = event
            store.prune_runner_test_symbols(RUNNER)
        capture['latest'] = event
        store.set_runner_capture(RUNNER, capture)
        store.commit_transaction()
    except BaseException:
        store.rollback_transaction()
        raise


def import_playwright_results(store: DatabaseStore, report_path: str | Path) -> dict:
    """Import a complete Playwright JSON report using an initialized store whose index root is the project.

    A rejected report updates freshness only; a valid one replaces the published outcomes.
    """
    cases = []
    event: dict[str, Any] = {}
    try:
        document = load_untrusted_json(report_path, MAX_REPORT_BYTES)
        started, cases = _parse_report(document, Path(store.index_root).resolve())
        event.update(status='complete', started_at=started, tests=len(cases), digest=_digest(cases))
    except UntrustedJsonError:
        event.update(status='rejected', reason='invalid-artifact')
    except _Rejected as exc:
        event.update(status='rejected', reason=str(exc))
    try:
        _publish(store, cases, event)
    except sqlite3.IntegrityError:
        # The attempted publication rolled back. A failed claim must not look current.
        event = {'status': 'rejected', 'reason': 'identity-conflict'}
        _publish(store, [], event)
    return event


