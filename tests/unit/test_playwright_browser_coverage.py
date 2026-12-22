"""Admission and linking for the bounded Chromium source pilot."""

import hashlib
import json
import os

import pytest

from via.commands.coverage import build_registry
from via.commands.coverage_unified import build_unified_quality_data
from via.commands.playwright_browser_coverage import (
    APP_URL, BrowserSourceCapture, load_browser_lines,
)
from via.commands.playwright_results import import_playwright_results
from via.core.discovery import FileDiscovery
from via.core.playwright_source import APP_PATH, APP_SOURCE_LIMIT, PILOT_CASES
from via.db.store import DatabaseStore
from via.services.indexing import IndexingService


def _capture(tmp_path, source=b'function run() {\n  return 1;\n}\n'):
    root = tmp_path / 'repo'
    asset = root / APP_PATH
    asset.parent.mkdir(parents=True)
    asset.write_bytes(source)
    private = tmp_path / 'private'
    private.mkdir()
    capture = BrowserSourceCapture(private, 'managed-test-run', source)
    return root, asset, capture


def _artifact(capture, title_path, sources, *, capture_id=None):
    path = capture.directory / f'{PILOT_CASES[title_path]}.json'
    path.write_text(json.dumps({'version': 1, 'capture': capture_id or capture.capture_id, 'sources': sources}))


def _details(title_path):
    return {'project': 'chromium', 'spec_path': 'tests/e2e/app.spec.js', 'title_path': list(title_path),
            'repeat_index': 0, 'attempts': [{'retry': 0}]}


def _entry(capture, *, url=APP_URL, lines=(2,), digest=None):
    return {'url': url, 'sha256': digest or hashlib.sha256(capture.source).hexdigest(), 'lines': list(lines)}


def test_admits_only_exact_managed_current_source_and_preserves_measured_zero(tmp_path):
    root, asset, capture = _capture(tmp_path)
    query, control = PILOT_CASES
    _artifact(capture, query, [_entry(capture, lines=(1, 2)), _entry(capture, lines=(2, 3))])
    _artifact(capture, control, [_entry(capture, lines=())])
    assert load_browser_lines(root, _details(query), capture) == ('measured', {1, 2, 3})
    assert load_browser_lines(root, _details(control), capture) == ('measured', set())
    asset.write_bytes(capture.source + b'// changed')
    assert load_browser_lines(root, _details(query), capture) == ('unavailable', set())
    assert load_browser_lines(root, _details(query), None) == ('not-collected', set())


def test_rejects_third_party_inline_stale_and_foreign_launch(tmp_path):
    root, _, capture = _capture(tmp_path)
    query = next(iter(PILOT_CASES))
    for entry in (
        _entry(capture, url='https://example.com/static/app.js'),
        _entry(capture, url='http://localhost:18765/'),
        _entry(capture, digest='0' * 64),
        _entry(capture, lines=(999,)),
    ):
        _artifact(capture, query, [entry])
        assert load_browser_lines(root, _details(query), capture) == ('unavailable', set())
    _artifact(capture, query, [_entry(capture)], capture_id='previous-run')
    assert load_browser_lines(root, _details(query), capture) == ('unavailable', set())
    assert load_browser_lines(root, {**_details(query), 'repeat_index': 1}, capture) == ('not-collected', set())


def test_managed_publication_shares_ordinary_links_and_keeps_zero_distinct_from_unavailable(tmp_path):
    root, asset, capture = _capture(tmp_path)
    spec = root / 'tests/e2e/app.spec.js'
    spec.parent.mkdir(parents=True)
    spec.write_text('// native reporter identity')
    future_source = root / 'future.js'
    future_source.write_text('function other() { return true; }\n')
    query, control = PILOT_CASES
    _artifact(capture, query, [_entry(capture)])
    _artifact(capture, control, [_entry(capture, lines=())])
    reporter = tmp_path / 'results.json'
    reporter.write_text(json.dumps({
        'config': {'rootDir': str(spec.parent), 'projects': [{'id': 'chromium', 'name': 'chromium', 'repeatEach': 1}]},
        'errors': [], 'stats': {'startTime': '2026-12-21T12:00:00Z', 'expected': 2,
                                'unexpected': 0, 'flaky': 0, 'skipped': 0},
        'suites': [{'file': spec.name, 'suites': [
            {'title': suite, 'specs': [{'file': spec.name, 'title': title, 'tests': [{
                'projectId': 'chromium', 'projectName': 'chromium', 'expectedStatus': 'passed', 'status': 'expected',
                'results': [{'status': 'passed', 'duration': 20, 'retry': 0}],
            }]}]} for suite, title in (query, control)
        ]}],
    }))
    with DatabaseStore(str(tmp_path / 'index.db'), str(root)) as store:
        store.initialize_schema()
        IndexingService(store, build_registry()).index(str(root))
        symbol = store.get_symbol_id('run', 'function', str(asset))
        vitest = 'tests/ui.test.js::run'
        vitest_symbol = store.get_or_create_test_symbol(vitest, 'javascript', 'vitest')
        store.upsert_test_run(vitest, 'pass', 0.2, '2026-12-21T12:00:00', language='javascript', runner='vitest')
        store.insert_relationship(symbol, vitest_symbol, 'covered-by')
        assert import_playwright_results(store, reporter, scope='complete', browser_source=capture)['tests'] == 2
        cases = {tuple(row['details']['title_path']): row['test_id'] for row in store.get_runner_test_runs('playwright')}
        assert store.get_test_covered_symbol_ids('javascript', runner='playwright') == {cases[query]: {symbol}}
        data = build_unified_quality_data(store, None, update_history=False)
        rows = {row['test_id']: row for row in data['tests']}
        assert (rows[cases[query]]['coverage_status'], rows[cases[query]]['cov']) == ('measured', 1)
        assert (rows[cases[control]]['coverage_status'], rows[cases[control]]['cov']) == ('measured', 0)
        entries = [entry for entry in data['symbols'] if entry[0] == f'{APP_PATH}:run']
        assert len(entries) == 1
        assert {data['tests'][index]['test_id'] for index in entries[0][2]} == {cases[query], vitest}
        assert data['coverage_by_lang']['javascript']['covered_symbols'] == 1
        future_id = 'playwright:future-source'
        future_test = store.get_or_create_test_symbol(future_id, 'javascript', 'playwright')
        future_symbol = store.get_symbol_id('other', 'function', str(future_source))
        store.insert_relationship(future_symbol, future_test, 'covered-by')
        before = asset.stat()
        edited = capture.source.replace(b'return 1', b'return 2')
        asset.write_bytes(edited)
        os.utime(asset, ns=(before.st_atime_ns, before.st_mtime_ns))
        stale = build_unified_quality_data(store, None, update_history=False)
        stale_rows = {row['test_id']: row for row in stale['tests']}
        assert (stale_rows[cases[query]]['coverage_status'], stale_rows[cases[query]]['cov']) == ('unavailable', None)
        entry = next(row for row in stale['symbols'] if row[0] == f'{APP_PATH}:run')
        assert [stale['tests'][index]['test_id'] for index in entry[2]] == [vitest]
        assert list(store.query_relationships('covered-by', object_pattern=cases[query])) == []
        assert list(store.query_relationships('covered-by', object_pattern=cases[query], invert=True)) == []
        assert list(store.query_relationships_chained([
            {'relationship_type': 'covered-by', 'object_pattern': cases[query]},
            {'relationship_type': 'covered-by', 'object_pattern': vitest},
        ])) == []
        assert [row.symbol_name for row in store.query_negative_relationships(
            'covered-by', subject_pattern='run', object_pattern=cases[query],
        )] == ['run']
        assert [row.symbol_name for row in store.query_relationships('covered-by', object_pattern=vitest)] == ['run']
        assert [row.symbol_name for row in store.query_relationships('covered-by', object_pattern=future_id)] == ['other']
        assert store.get_test_run(cases[query])['status'] == 'pass'
        replacement_capture = BrowserSourceCapture(capture.directory, 'new-capture', edited)
        _artifact(replacement_capture, query, [_entry(replacement_capture)])
        _artifact(replacement_capture, control, [_entry(replacement_capture, lines=())])
        import_playwright_results(store, reporter, scope='complete', browser_source=replacement_capture)
        assert store.get_test_covered_symbol_ids('javascript', runner='playwright') == {}
        after_stale_import = store.get_test_run(cases[query], include_details=True)
        assert after_stale_import['details']['browser_js'] == 'unavailable'
        import_playwright_results(store, reporter, scope='complete')
        assert store.get_test_covered_symbol_ids('javascript', runner='playwright') == {}
        assert store.get_test_covered_symbol_ids('javascript', runner='vitest') == {vitest: {symbol}}


def test_indexed_revision_backfill_and_same_mtime_replacement(tmp_path):
    root, asset, capture = _capture(tmp_path)
    with DatabaseStore(str(tmp_path / 'index.db'), str(root)) as store:
        store.initialize_schema()
        service = IndexingService(store, build_registry())
        service.index(str(root))
        store.conn.execute('ALTER TABLE files DROP COLUMN indexed_sha256')
        store.set_metadata('schema_version', '13')
        browser_id = 'playwright:v13-browser'
        browser_symbol = store.get_or_create_test_symbol(browser_id, 'javascript', 'playwright')
        source_symbol = store.get_symbol_id('run', 'function', str(asset))
        store.insert_relationship(source_symbol, browser_symbol, 'covered-by')
        assert list(store.query_relationships('covered-by', object_pattern=browser_id)) == []
        assert store.get_current_playwright_source_digest() is None
        store.initialize_schema()
        assert store.get_current_playwright_source_digest() is None
        service.index(str(root))
        assert store.get_current_playwright_source_digest() == capture.source_digest
        assert service.index(str(root)).indexed_files == 0
        before = asset.stat()
        replacement = capture.source.replace(b'return 1', b'return 2')
        asset.write_bytes(replacement)
        os.utime(asset, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert store.get_current_playwright_source_digest() is None
        assert service.index(str(root)).indexed_files == 1
        assert store.get_current_playwright_source_digest() == hashlib.sha256(replacement).hexdigest()
        asset.unlink()
        outside = tmp_path / 'outside.js'
        outside.write_bytes(replacement)
        asset.symlink_to(outside)
        assert store.get_current_playwright_source_digest() is None


def test_large_app_keeps_normal_symbols_without_measurement_or_reindex_loop(tmp_path):
    root, asset, _ = _capture(tmp_path, b'function run() { return 1; }\n//' + b'x' * APP_SOURCE_LIMIT)
    with DatabaseStore(str(tmp_path / 'index.db'), str(root)) as store:
        store.initialize_schema()
        service = IndexingService(store, build_registry())
        service.index(str(root))
        assert store.get_symbol_id('run', 'function', str(asset)) is not None
        assert store.get_current_playwright_source_digest() is None
        assert service.index(str(root)).indexed_files == 0


@pytest.mark.parametrize('prefix', [b'function run() { return 1; }\n', b''])
def test_unchanged_app_diagnostics_keep_recovered_symbols_and_links(tmp_path, prefix):
    broken = prefix + b'!;\n'
    root, asset, _ = _capture(tmp_path, broken)
    with DatabaseStore(str(tmp_path / 'index.db'), str(root)) as store:
        store.initialize_schema()
        service = IndexingService(store, build_registry())
        initial = service.index(str(root))
        assert initial.parse_warnings
        assert store.get_current_playwright_source_digest() is None
        if prefix:
            symbol = store.get_symbol_id('run', 'function', str(asset))
            assert symbol is not None
            vitest = store.get_or_create_test_symbol('tests/ui.test.js::run', 'javascript', 'vitest')
            store.insert_relationship(symbol, vitest, 'covered-by')
        unchanged = service.index(str(root))
        assert unchanged.indexed_files == 0
        assert unchanged.parse_warnings == initial.parse_warnings
        if prefix:
            assert store.get_symbol_id('run', 'function', str(asset)) == symbol
            assert store.get_test_covered_symbol_ids('javascript', runner='vitest') == {
                'tests/ui.test.js::run': {symbol},
            }
        before = asset.stat()
        fixed = prefix + b'0;\n'
        asset.write_bytes(fixed)
        os.utime(asset, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert service.index(str(root)).indexed_files == 1
        assert store.get_current_playwright_source_digest() == hashlib.sha256(fixed).hexdigest()


@pytest.mark.parametrize('watch', [False, True])
def test_reindex_retires_app_measurement_but_preserves_published_outcomes(tmp_path, watch):
    root, asset, capture = _capture(tmp_path)
    query, control = PILOT_CASES
    with DatabaseStore(str(tmp_path / 'index.db'), str(root)) as store:
        store.initialize_schema()
        service = IndexingService(store, build_registry())
        service.index(str(root))
        store.set_runner_capture('playwright', {'published': {'status': 'complete'}})
        for test_id, titles in [('playwright:query', query), ('playwright:status', control),
                                ('playwright:other', ('Other Suite', 'other asset'))]:
            store.upsert_test_run(test_id, 'pass', 0.2, '2026-12-21T12:00:00',
                                  language='javascript', runner='playwright', details={
                **_details(titles), 'outcome': 'expected', 'expected_status': 'passed', 'final_status': 'passed',
                'browser_js': 'measured', 'browser_js_sha256': capture.source_digest,
            })
        test_symbol = store.get_or_create_test_symbol('playwright:query', 'javascript', 'playwright')
        store.insert_relationship(store.get_symbol_id('run', 'function', str(asset)), test_symbol, 'covered-by')
        assert service.index(str(root)).indexed_files == 0
        data = build_unified_quality_data(store, None, update_history=False)
        rows = {row['test_id']: row for row in data['tests']}
        assert rows['playwright:query']['cov'] == 1
        assert (rows['playwright:status']['coverage_status'], rows['playwright:status']['cov']) == ('measured', 0)
        if watch:
            file_info = FileDiscovery(str(root), {'.js'}).discover()[0]
            service.reindex_file(file_info)
        else:
            service.index(str(root), force=True)
        assert store.get_current_playwright_source_digest() == capture.source_digest
        data = build_unified_quality_data(store, None, update_history=False)
        rows = {row['test_id']: row for row in data['tests']}
        assert (rows['playwright:query']['coverage_status'], rows['playwright:query']['cov']) == ('unavailable', None)
        assert (rows['playwright:status']['coverage_status'], rows['playwright:status']['cov']) == ('unavailable', None)
        assert rows['playwright:other']['coverage_status'] == 'measured'
        assert all(row['status'] == 'pass' for row in rows.values())
