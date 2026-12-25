"""Unified Python + JavaScript test-quality payload (Sprint 29, Task 4.1; ADR-29-4, ADR-29-7).

TLDR:
    `build_unified_quality_data` loops over the languages in play, analysing
    each through its `TestLanguageAdapter` (slow threshold, rows, KPIs) and
    merges them into one payload: `tests[]` (each with its `lang`), `kpis`,
    `languages` (status, reason, tool versions, scope), `coverage` (the retained
    run history and the checked-in baseline) and `coverage_projection`, the
    runner-independent view the report renders.

    A language that was not run in this invocation is never silent: its entry
    says so (`status` 'stale' with the last run time, or 'no-data') and carries a
    closed-enum `reason` plus a sanitised detail (no raw stderr, no absolute
    paths, no environment values).
"""

import copy
import json
import os
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from via.commands import coverage_history
from via.commands.coverage_inputs import SHARED_RUN
from via.commands.coverage_report import (
    DEFAULT_SLOW_THRESHOLD,
    DEFAULT_SLOW_THRESHOLD_JS,
    _FLAG_RANK,
    _read_symbol_edges,
    _resolve_shared_fixture_attribution,
    _summarize_kpis,
)
from via.commands.test_languages import ADAPTERS, TestLanguageAdapter
from via.commands.coverage_projection import Capture, build_projection, compact_projection, projection_snapshot
from via.db.store import DatabaseStore
from via.services.indexing import PARSE_WARNINGS_KEY

LANGUAGE_ORDER = ('python', 'javascript')
JS_DEFAULT_INCLUDE = '**/*.{test,spec}.?(c|m)[jt]s?(x)'
JS_IMPORT_FOOTER_KEY = 'js_import_footer'  # written by coverage_js_import.FOOTER_METADATA_KEY
MAX_DETAIL = 200
MAX_NOTES = 10
_FAILED_STATUSES = frozenset({'fail', 'error'})
_SKIPPED_STATUSES = frozenset({'skip', 'todo'})
_STATUS_AWARE = frozenset({'javascript'})  # Python keeps its golden-pinned classification; its rows still carry the flags


def _clean_text(value: Any, root: Optional[Path] = None, limit: int = MAX_DETAIL) -> Optional[str]:
    """Report-safe one-line text: no control characters, no project or home path, capped (C11d, C15)."""
    if not isinstance(value, str) or not value:
        return None
    text = value
    home = os.path.expanduser('~')
    for needle, replacement in ((str(root) if root else '', '.'), (home, '~')):
        if len(needle) > 1:
            text = text.replace(needle, replacement)
    text = ''.join(' ' if unicodedata.category(ch) in ('Cc', 'Cf', 'Zl', 'Zp', 'Cs') else ch for ch in text)
    text = ' '.join(text.split())
    if len(text) > limit:
        text = text[: limit - 1] + '…'
    return text or None


def _python_versions() -> Dict[str, str]:
    import platform

    versions = {'python': platform.python_version()}
    for name in ('pytest', 'coverage'):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return versions


def _versions_text(versions: Dict[str, str]) -> Optional[str]:
    order = ('pytest', 'coverage', 'python', 'vitest', 'node')
    parts = [f"{name} {versions[name]}" for name in order if name in versions]
    return ', '.join(parts) or None


def _empty_mod_cov() -> Dict[str, Any]:
    return {'cov_pct': 0.0, 'stmts': 0, 'miss_stmts': 0, 'branches': 0, 'miss_branches': 0, 'low_modules': []}


def _merge_kpis(parts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Blend per-language KPIs: counts and durations add; one language is returned as is."""
    if len(parts) == 1:
        return copy.deepcopy(parts[0])
    merged = copy.deepcopy(parts[0])
    for other in parts[1:]:
        for key, value in other.items():
            if key == 'slow_threshold':
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                merged[key] = round(merged.get(key, 0) + value, 1) if isinstance(value, float) else merged.get(key, 0) + value
    total = merged['total_dur']
    merged['slow_pct_time'] = round(100.0 * merged['slow_dur'] / total, 1) if total else 0.0
    return merged


class _Analysis:
    """One language's analysed data."""

    def __init__(self, adapter: TestLanguageAdapter):
        self.adapter = adapter
        self.tests: List[Dict[str, Any]] = []
        self.kpis: Dict[str, Any] = {}
        self.mod_cov: Dict[str, Any] = _empty_mod_cov()
        self.last_run: Optional[str] = None


def _analyze(
    adapter: TestLanguageAdapter,
    store: DatabaseStore,
    data_ref: Any,
    threshold: float,
) -> _Analysis:
    """Read one language's tests with that language's own threshold and KPIs."""
    result = _Analysis(adapter)
    lang = adapter.language
    status_aware = lang in _STATUS_AWARE
    eff = adapter.test_efficiency(store)

    native_available = adapter.native_coverage and data_ref and os.path.isfile(data_ref)
    result.mod_cov = adapter.module_coverage(data_ref, store.index_root) if native_available else _empty_mod_cov()

    assert_cache: Dict[str, Any] = {}
    ast_by_tid = {row['test_id']: adapter.test_ast_info(row['test_id'], store.index_root, assert_cache) for row in eff}
    shared_attr = _resolve_shared_fixture_attribution(eff, ast_by_tid)

    for row in eff:
        tid = row['test_id']
        status = row['status']
        failed = status in _FAILED_STATUSES
        skipped = status in _SKIPPED_STATUSES
        dur = float(row['duration_seconds'] or 0.0)
        cov = int(row['covered_symbol_count'] or 0)
        mocks_only = row['mocks_only']  # None: not available (JavaScript)
        asserts, smells, smell_detail, _ = ast_by_tid[tid]
        shared_fixture = shared_attr.get(tid)
        parsed = adapter.parse_test_id(tid)
        tfile = parsed[0] if parsed else tid.split('::', 1)[0]
        # The quality flags (slow, low coverage, overlap, smelly) belong to the selected view: coverage_projection sets them.
        flag = 'failed' if failed else 'skipped' if skipped else 'ok'
        result.tests.append({
            'test_id': tid,
            'file': tfile,
            'status': status,
            'dur': round(dur, 4),
            'cov': cov,
            'asserts': asserts,
            'smells': smells,
            'smell_detail': smell_detail,
            'shared_fixture': shared_fixture,
            'mocks_only': mocks_only,
            'flag': flag,
            'lang': lang,
            'failed': failed,
            'skipped': skipped,
        })

    counted = [t for t in result.tests if not (status_aware and t['skipped']) and not t['test_id'].endswith(f'::{SHARED_RUN}')]
    result.kpis = _summarize_kpis(counted, threshold)
    result.kpis['skipped_count'] = sum(1 for t in result.tests if t['skipped'])
    stamps = [str(r['last_run_at']) for r in eff if r.get('last_run_at')]
    result.last_run = _clean_text(max(stamps), limit=40) if stamps else None
    return result


def _plan_languages(store: DatabaseStore, data_file: Optional[str]) -> List[Dict[str, Any]]:
    """The languages that have imported data, each with its test-row count."""
    counts = {lang: store.count_test_runs(lang, runner=ADAPTERS[lang].runner) for lang in LANGUAGE_ORDER}
    have_file = bool(data_file) and os.path.isfile(data_file)
    plan: List[Dict[str, Any]] = []
    for lang in LANGUAGE_ORDER:
        rows = counts[lang]
        if lang == 'javascript' and rows == 0:
            continue
        if lang == 'python' and rows == 0 and not have_file and counts['javascript'] > 0:
            continue
        plan.append({'lang': lang, 'ran': True, 'rows': rows})
    return plan


def _language_entry(
    item: Dict[str, Any],
    analysis: _Analysis,
    threshold: float,
    python_versions: Dict[str, str],
) -> Dict[str, Any]:
    adapter = ADAPTERS[item['lang']]()
    ran = item['ran']
    versions = python_versions if adapter.language == 'python' else {}
    return {
        'id': adapter.language,
        'label': adapter.label,
        'name': adapter.name,
        'tests': len(analysis.tests),
        'ran': ran,
        'status': 'ran' if ran else 'stale',
        'reason': None if ran else 'not-detected',
        'detail': None,
        'fix': None,
        'tool_version': _versions_text(versions),
        'tool_versions': versions,
        'slow_threshold': threshold,
        'last_run': analysis.last_run,
        'include': JS_DEFAULT_INCLUDE if adapter.language == 'javascript' else None,
        'assertion_note': adapter.assertion_note,
        'safety_net_note': copy.deepcopy(adapter.safety_net_note),
    }


def _read_notes(store: DatabaseStore, root: Path) -> Tuple[int, List[str]]:
    """(parse warning count, JavaScript import footer lines) as persisted by the indexer and importer."""
    try:
        warnings = json.loads(store.get_metadata(PARSE_WARNINGS_KEY) or '{}')
        count = len(warnings) if isinstance(warnings, (dict, list)) else 0
    except ValueError:
        count = 0
    try:
        raw = json.loads(store.get_metadata(JS_IMPORT_FOOTER_KEY) or '[]')
    except ValueError:
        raw = []
    notes = [t for t in (_clean_text(n, root, 300) for n in raw[:MAX_NOTES]) if t] if isinstance(raw, list) else []
    return count, notes


def _browser_rows(store: DatabaseStore, root: Path) -> List[Dict[str, Any]]:
    rows = []
    for run in store.get_runner_test_runs('playwright'):
        details = run['details']
        if not details:
            continue  # a result-less identity has no navigable Playwright outcome
        title = _clean_text(' › '.join(details['title_path']), root, limit=2048)
        outcome_label = {'flaky': 'Flaky', 'skipped': 'Skipped', 'unexpected': 'Failed'}.get(details['outcome'])
        if outcome_label is None:
            outcome_label = 'Expected failure' if details['expected_status'] != 'passed' else 'Passed'
        rows.append({
            'test_id': run['test_id'], 'title': title, 'file': details['spec_path'],
            'lang': 'javascript', 'runner': 'playwright',
            'project': _clean_text(details.get('project_name') or details['project'], root, limit=512),
            'repeat_index': details['repeat_index'], 'dur': run['duration_seconds'],
            'outcome': details['outcome'], 'status': run['status'],
            'outcome_label': outcome_label,
            'expected_status': details['expected_status'], 'final_status': details['final_status'],
            'attempts': details['attempts'], 'coverage_status': 'not-collected',
            'cov': None, 'asserts': None,
        })
    return sorted(rows, key=lambda row: (row['file'], row['title'] or '', row['test_id']))


def _runner_summary(tests: List[Dict[str, Any]], browser_capture: dict) -> Dict[str, Any]:
    summary = {}
    for row in tests:
        runner = row['runner']
        counts = summary.setdefault(runner, {'tests': 0, 'duration': 0.0, 'outcomes': {}})
        counts['tests'] += 1
        counts['duration'] += row['dur']
        outcome = row.get('outcome') or row['status']
        counts['outcomes'][outcome] = counts['outcomes'].get(outcome, 0) + 1
    for counts in summary.values():
        counts['duration'] = round(counts['duration'], 4)
    browser = summary.setdefault('playwright', {'tests': 0, 'duration': 0.0, 'outcomes': {}})
    browser.update(browser_capture)
    return summary


def _project_symbols(store, tests, edge_map, plan, browser_capture, thresholds):
    """Translate native collector state into the common projection input contract."""
    requested = set(ADAPTERS)  # Indexed source can be available even without a collector.
    seen = Counter()
    rows = {}
    scope_ids = {}
    for item in plan:
        lang = item['lang']
        adapter = ADAPTERS[lang]()
        search = adapter.production_symbols(store)
        scope_ids[adapter.runner] = (item, {row['id'] for row in search})
        rows.update({row['id']: (lang, row) for row in search})
    for lang in sorted(requested):
        adapter = ADAPTERS[lang]()
        rows.update({row['id']: (lang, row) for row in adapter.production_symbols(store)})
    targets = []
    for sym_id, (lang, row) in sorted(rows.items(), key=lambda item: (
        item[1][1]['file_path'], item[1][1]['line_number'] or 0, item[0],
    )):
        path = row['file_path']
        label = '.'.join(filter(None, (row['parent_name'], row['symbol_name'])))
        kind = row['symbol_type']
        base = f'{path}:{kind}:{label}'
        seen[base] += 1
        targets.append({'id': sym_id, 'key': f'{base}#{seen[base]}', 'kind': 'symbols', 'type': kind,
                        'path': path, 'line': row['line_number'], 'label': label, 'language': lang,
                        'tests': edge_map.get(sym_id, [])})
    by_id = {row['id']: index for index, row in enumerate(targets)}
    capabilities = {}
    for runner, (item, ids) in scope_ids.items():
        state = 'measured' if item['ran'] else 'stale' if item['rows'] else 'unavailable'
        capabilities[runner] = Capture(state, frozenset({item['lang']}), ('.',),
                                       frozenset(by_id[i] for i in ids if i in by_id), thresholds[item['lang']])
    if browser_capture:  # Playwright reports outcomes only: it measures no source
        capabilities['playwright'] = Capture('unavailable', frozenset({'javascript'}), (), frozenset(),
                                             thresholds['javascript'])
    sources = {'captured': ('Collector scopes', None), 'project': ('Indexed production', None)}
    return build_projection(tests, targets, capabilities, sources)


def build_unified_quality_data(
    store: DatabaseStore,
    branch_data_file: Optional[str],
    slow_threshold: float = DEFAULT_SLOW_THRESHOLD,
    slow_threshold_js: float = DEFAULT_SLOW_THRESHOLD_JS,
) -> Dict[str, Any]:
    """Assemble the test-quality payload for every language that has imported data.

    `coverage` carries the retained run history (the latest run last) and the checked-in baseline, if any.
    """
    root = Path(store.index_root)
    plan = _plan_languages(store, branch_data_file)
    capture_plan = copy.deepcopy(plan)
    browser_capture = store.get_runner_capture('playwright')
    if not browser_capture and not any(item['rows'] for item in plan):
        raise ValueError(
            'No imported test results to report. For Python per-test coverage, '
            'capture with `--cov-branch --cov-context=test` and import with `via coverage import-contexts`.'
        )
    browser = _browser_rows(store, root) if browser_capture else []
    if browser_capture and (not branch_data_file or not os.path.isfile(branch_data_file)):
        # Report saved browser results without treating a missing pytest artifact as a new Python run.
        plan = [item for item in plan if item['lang'] != 'python' or item['rows']]
        for item in plan:
            if item['lang'] == 'python':
                item['ran'] = False
        capture_plan = [item for item in capture_plan if item['lang'] != 'python' or item['rows']]
        for item in capture_plan:
            if item['lang'] == 'python':
                item['ran'] = False
    thresholds = {'python': slow_threshold, 'javascript': slow_threshold_js}

    analyses: Dict[str, _Analysis] = {}
    for item in plan:
        lang = item['lang']
        analyses[lang] = _analyze(
            ADAPTERS[lang](), store, branch_data_file if lang == 'python' else store, thresholds[lang],
        )

    python_versions = _python_versions()
    entries = [
        _language_entry(item, analyses[item['lang']], thresholds[item['lang']], python_versions) for item in plan
    ]
    active = [a for lang in LANGUAGE_ORDER if (a := analyses.get(lang))]
    tests = sorted(
        (t for a in active for t in a.tests),
        key=lambda r: (_FLAG_RANK[r['flag']], -r['dur'], r['cov']),
    )
    kpis = _merge_kpis([a.kpis for a in active]) if active else _summarize_kpis([], slow_threshold)
    primary = active[0] if active else None
    edges = _read_symbol_edges(store, [*tests, *browser])
    real_tests = [row for row in tests if not row['test_id'].endswith(f'::{SHARED_RUN}')]  # a shared-run row is not a test
    runner_summary = {}
    published_digest = None
    runner_scope = None
    if browser_capture:
        for row in tests:
            row['runner'] = ADAPTERS[row['lang']].runner
        runner_summary = _runner_summary([*real_tests, *browser], browser_capture)
        published_digest = browser_capture.get('published', {}).get('digest')
        if published_digest:
            runner_scope = sorted({*(ADAPTERS[item['lang']].runner for item in plan), 'playwright'})

    labels = {'pass': 'Passed', 'fail': 'Failed', 'error': 'Error', 'skip': 'Skipped'}
    capture_status = {test_id: state for item in active
                      for test_id, state in item.adapter.symbol_capture_status(store).items()}
    cases = [{**row, 'runner': ADAPTERS[row['lang']].runner,
              'outcome_label': labels.get(row['status'], 'Outcome unavailable'),
              'coverage_status': 'not-collected' if row['skipped'] else capture_status.get(row['test_id'], 'measured')}
             for row in tests]
    cases.extend({**row, 'failed': row['status'] in _FAILED_STATUSES, 'skipped': row['status'] == 'skip'}
                 for row in browser)
    common = _project_symbols(store, cases, edges, capture_plan, browser_capture, thresholds)
    common['cases'] = [[row['runner'], row['outcome_label']] for row in cases]
    latest = browser_capture.get('latest', {})
    if latest.get('status') == 'rejected':
        suffix = _clean_text(latest.get('reason'), root, 120)
        common['capture_notes'] = [{'runner': 'playwright',
                                    'text': 'Latest capture rejected' + (f' ({suffix})' if suffix else '')
                                    + '. Showing saved outcomes without new coverage credit.'}]
    common['diagnostics'] = [diagnostic for item in active
                             if (diagnostic := item.adapter.native_diagnostic(item.mod_cov))]
    overview = common['selections']['symbols|all|all|captured']
    chosen = overview['totals']
    kpis.update(total_tests=chosen['tests'], total_dur=chosen['duration'], slow_count=chosen['slow'],
                flagged_total=chosen['flagged'], flagged_count=chosen['flagged'])
    history = {}
    if primary is not None or published_digest:
        history = coverage_history.update_history(
            root,
            coverage_history.fingerprint(
                branch_data_file if 'python' in analyses else None, root / '.via' / 'js' / 'cov',
                playwright_digest=published_digest,
                runner_scope=runner_scope,
            ),
            projection_snapshot(common, cases),
        )
    parse_warnings, import_notes = _read_notes(store, root)
    common['notes'] = ([f'{parse_warnings} files had parser diagnostics'] if parse_warnings else []) + import_notes
    compact_projection(common)
    payload = {
        'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'kpis': kpis,
        'coverage': history,
        'tests': [*tests, *browser],
        'languages': entries,
        'coverage_projection': common,
    }
    if runner_summary:
        payload['runner_summary'] = runner_summary
    return payload
