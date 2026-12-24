"""Unified Python + JavaScript test-quality payload (Sprint 29, Task 4.1; ADR-29-4, ADR-29-7).

TLDR:
    `build_unified_quality_data` loops over the languages in play, analysing
    each through its `TestLanguageAdapter`: its own overlap pool (a Python and a
    JavaScript test never overlap), slow threshold, classification and KPIs. The
    results are merged into one additive payload: `tests[].lang`, `symbols[]`
    (4th element = lang for non-Python), `kpis_by_lang`, `coverage_by_lang`,
    `languages` (status, reason, tool versions, scope) and report-wide notes.
    A Python-only project yields the pre-language payload plus the additive keys.

    A language that was not run in this invocation is never silent: its entry
    says so (`status` 'stale' with the last run time, or 'no-data') and carries a
    closed-enum `reason` plus a sanitised detail (no raw stderr, no absolute
    paths, no environment values).
"""

import copy
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from via.commands import coverage_history
from via.commands.coverage_breadth import build_breadth_by_lang
from via.commands.coverage_inputs import SHARED_RUN
from via.commands.coverage_metrics import classify_test as _classify_test
from via.commands.coverage_report import (
    DEFAULT_SLOW_THRESHOLD,
    DEFAULT_SLOW_THRESHOLD_JS,
    _FLAG_RANK,
    _build_symbol_test_index,
    _compute_symbol_safety_net,
    _compute_unique_counts,
    _nearest_faster_overlap,
    _read_symbol_edges,
    _resolve_shared_fixture_attribution,
    _summarize_kpis,
)
from via.commands.source_roots import MAX_ROOT_LENGTH, MAX_ROOTS
from via.commands.test_languages import ADAPTERS, TestLanguageAdapter
from via.commands.coverage_projection import Capture, build_projection, compact_projection, projection_snapshot
from via.db.store import DatabaseStore
from via.core.playwright_source import APP_PATH
from via.services.indexing import PARSE_WARNINGS_KEY

LANGUAGE_ORDER = ('python', 'javascript')
LANGUAGE_ALLOW_LIST = frozenset(LANGUAGE_ORDER)
REASONS = frozenset({
    'disabled', 'not-installed', 'not-runnable', 'run-failed', 'no-tests', 'not-detected', 'unknown',
})
DEFAULT_FIX = {
    'disabled': 'via coverage run',
    'not-installed': 'npm install --save-dev vitest',
    'not-runnable': 'via coverage run --js-only',
    'run-failed': 'via coverage run --js-only',
    'no-tests': 'via coverage run',
}
JS_DEFAULT_INCLUDE = '**/*.{test,spec}.?(c|m)[jt]s?(x)'
JS_IMPORT_FOOTER_KEY = 'js_import_footer'  # written by coverage_js_import.FOOTER_METADATA_KEY
MAX_DETAIL = 200
MAX_NOTES = 10
TOOL_NAMES = frozenset({'python', 'pytest', 'coverage', 'node', 'vitest'})
_SAFE_VERSION = re.compile(r'[0-9A-Za-z.+\-]{1,32}')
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


def _clean_versions(raw: Any) -> Dict[str, str]:
    """Allow-listed tool names with version-shaped values only (no install paths)."""
    if not isinstance(raw, dict):
        return {}
    return {
        name: (value if isinstance(value, str) and _SAFE_VERSION.fullmatch(value) else 'unknown')
        for name, value in raw.items()
        if name in TOOL_NAMES
    }


def _python_versions() -> Dict[str, str]:
    import platform

    versions = {'python': platform.python_version()}
    for name in ('pytest', 'coverage'):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return _clean_versions(versions)


def _versions_text(versions: Dict[str, str]) -> Optional[str]:
    order = ('pytest', 'coverage', 'python', 'vitest', 'node')
    parts = [f"{name} {versions[name]}" for name in order if name in versions]
    return ', '.join(parts) or None


def _clean_roots(value: Any) -> Optional[List[str]]:
    """The run's source roots (either language): clean, project-relative, de-duplicated and bounded; None when unusable."""
    if not isinstance(value, list):
        return None
    roots: List[str] = []
    for item in value:
        if not isinstance(item, str) or not item or len(item) > MAX_ROOT_LENGTH or '\\' in item or '\x00' in item:
            continue
        item = item[:-1] if item.endswith('/') else item
        if item.startswith('/') or any(seg in ('', '.', '..') for seg in item.split('/')):
            continue
        if item not in roots:
            roots.append(item)
        if len(roots) >= MAX_ROOTS:
            break
    return roots or None


def normalize_run_info(raw: Optional[Dict[str, Any]], root: Path) -> Optional[Dict[str, Dict[str, Any]]]:
    """Validate what the pipeline says about each language; unknown values degrade, they never raise."""
    if raw is None:
        return None
    clean: Dict[str, Dict[str, Any]] = {}
    for lang in LANGUAGE_ORDER:
        info = raw.get(lang)
        if not isinstance(info, dict):
            continue
        reason = info.get('reason')
        clean[lang] = {
            'ran': bool(info.get('ran')),
            'reason': reason if reason in REASONS else ('unknown' if reason else None),
            'detail': _clean_text(info.get('detail'), root),
            'fix': _clean_text(info.get('fix'), root),
            'versions': _clean_versions(info.get('versions')),
            'include': _clean_text(info.get('include'), root, 120),
            'scope': _clean_text(info.get('scope'), root),
            'roots': _clean_roots(info.get('roots')),
            'explicit': lang == 'javascript' and info.get('explicit') is True,  # roots came from --js-source
        }
    return clean


def _empty_mod_cov() -> Dict[str, Any]:
    return {'cov_pct': 0.0, 'stmts': 0, 'miss_stmts': 0, 'branches': 0, 'miss_branches': 0, 'low_modules': []}


def _merge_kpis(parts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Blend per-language KPIs: counts and durations add; one language is returned as is."""
    if len(parts) == 1:
        return copy.deepcopy(parts[0])
    merged = copy.deepcopy(parts[0])
    for other in parts[1:]:
        for key, value in other.items():
            if key == 'smell_counts':
                for code, count in value.items():
                    merged['smell_counts'][code] = merged['smell_counts'].get(code, 0) + count
            elif key == 'slow_threshold':
                continue
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                merged[key] = round(merged.get(key, 0) + value, 1) if isinstance(value, float) else merged.get(key, 0) + value
    total = merged['total_dur']
    merged['slow_pct_time'] = round(100.0 * merged['slow_dur'] / total, 1) if total else 0.0
    return merged


class _Analysis:
    """One language's analysed data."""

    def __init__(self, adapter: TestLanguageAdapter):
        self.adapter = adapter
        self.tests: List[Dict[str, Any]] = []
        self.files: List[Dict[str, Any]] = []
        self.kpis: Dict[str, Any] = {}
        self.mod_cov: Dict[str, Any] = _empty_mod_cov()
        self.sym_net: Dict[str, Any] = {}
        self.overlap_mode = 'branches'
        self.last_run: Optional[str] = None
        self.data_note: Optional[str] = None


def _analyze(
    adapter: TestLanguageAdapter,
    store: DatabaseStore,
    data_ref: Any,
    threshold: float,
    allow_missing_data: bool,
    source_roots: Optional[Sequence[str]] = None,
    explicit_roots: bool = False,
    legacy_metrics: bool = True,
) -> _Analysis:
    """Classify one language's tests with that language's own overlap pool, threshold and KPIs."""
    result = _Analysis(adapter)
    lang = adapter.language
    status_aware = lang in _STATUS_AWARE
    eff = adapter.test_efficiency(store)
    cov_sets = store.get_test_covered_symbol_ids(lang, runner=adapter.runner) if legacy_metrics else {}
    unique_by_test = _compute_unique_counts(cov_sets)

    try:
        overlap_sets: Dict[str, Set[Any]] = adapter.overlap_sets(data_ref) if legacy_metrics else {}
        native_available = adapter.native_coverage and data_ref and os.path.isfile(data_ref)
        mod_cov = (adapter.module_coverage(data_ref, store.index_root, roots=source_roots, explicit=explicit_roots)
                   if legacy_metrics or native_available else _empty_mod_cov())
    except ValueError:
        if not allow_missing_data:
            raise
        overlap_sets, mod_cov = {}, _empty_mod_cov()
        result.data_note = 'branch coverage data is not available for this stale run'
    result.mod_cov = mod_cov
    result.overlap_mode = 'branches' if legacy_metrics and adapter.native_coverage else 'symbols'
    result.sym_net = _compute_symbol_safety_net(store, lang, roots=source_roots, explicit=explicit_roots)

    dur_by_id = {t['test_id']: float(t['duration_seconds'] or 0.0) for t in eff}
    out_of_pool = {
        t['test_id'] for t in eff
        if status_aware and (t['status'] in _FAILED_STATUSES or t['status'] in _SKIPPED_STATUSES)
    }
    fast_pool = [
        (tid, s, dur_by_id[tid])
        for tid, s in overlap_sets.items()
        if s and tid in dur_by_id and tid not in out_of_pool
    ]
    assert_cache: Dict[str, Any] = {}
    ast_by_tid = {row['test_id']: adapter.test_ast_info(row['test_id'], store.index_root, assert_cache) for row in eff}
    shared_attr = _resolve_shared_fixture_attribution(eff, ast_by_tid)
    file_rollup: Dict[str, Dict[str, Any]] = {}

    for row in eff:
        tid = row['test_id']
        status = row['status']
        failed = status in _FAILED_STATUSES
        skipped = status in _SKIPPED_STATUSES
        dur = float(row['duration_seconds'] or 0.0)
        cov = int(row['covered_symbol_count'] or 0)
        sps = (cov / dur) if dur > 0 else None
        uniq = int(unique_by_test.get(tid, 0))
        mocks_only = row['mocks_only']  # None: not available (JavaScript)
        asserts, smells, smell_detail, _ = ast_by_tid[tid]
        shared_fixture = shared_attr.get(tid)
        parsed = adapter.parse_test_id(tid)
        tfile = parsed[0] if parsed else tid.split('::', 1)[0]

        if not legacy_metrics:
            peer, overlap_pct, subsumed = None, 0.0, False
            flag = 'failed' if failed else 'skipped' if skipped else 'ok'
        elif status_aware and (failed or skipped):
            peer, overlap_pct, subsumed = None, 0.0, False
            flag = 'failed' if failed else 'skipped'  # a failed test with coverage is never `ok`
        else:
            if dur >= threshold and cov > 0:
                peer, overlap_pct, subsumed = _nearest_faster_overlap(tid, dur, overlap_sets, fast_pool)
            else:
                peer, overlap_pct, subsumed = None, 0.0, False
            flag = _classify_test(
                dur, cov, sps, uniq, subsumed, overlap_pct, bool(mocks_only), threshold,
                has_smell=bool(smells), shared_fixture_cov=bool(shared_fixture),
            )
        result.tests.append({
            'test_id': tid,
            'file': tfile,
            'status': status,
            'dur': round(dur, 4),
            'cov': cov,
            'imp': row['imported_module_covered_count'],
            'uniq': uniq,
            'sps': round(sps, 1) if sps is not None else None,
            'asserts': asserts,
            'smells': smells,
            'smell_detail': smell_detail,
            'shared_fixture': shared_fixture,
            'mocks': row['mock_call_count'],
            'mocks_only': mocks_only,
            'overlap_pct': overlap_pct,
            'subsumed': subsumed,
            'peer': peer,
            'flag': flag,
            'lang': lang,
            'failed': failed,
            'skipped': skipped,
        })
        if (status_aware and skipped) or tid.endswith(f'::{SHARED_RUN}'):
            continue  # skipped tests are counted separately; a shared-run row is not a test: neither joins the rollups
        fr = file_rollup.setdefault(tfile, {
            'file': tfile, 'tests': 0, 'dur': 0.0, 'cov_sum': 0, 'unique_sum': 0, 'zero_cov': 0, 'slow_low': 0,
        })
        fr['tests'] += 1
        fr['dur'] += dur
        fr['cov_sum'] += cov
        fr['unique_sum'] += uniq
        if cov == 0 and not shared_fixture:
            fr['zero_cov'] += 1
        if flag != 'ok':
            fr['slow_low'] += 1

    result.files = [
        {
            **fr,
            'dur': round(fr['dur'], 2),
            'avg_cov': round(fr['cov_sum'] / fr['tests'], 1) if fr['tests'] else 0.0,
            'lang': lang,
        }
        for fr in file_rollup.values()
    ]
    counted = [t for t in result.tests if not (status_aware and t['skipped']) and not t['test_id'].endswith(f'::{SHARED_RUN}')]
    result.kpis = _summarize_kpis(counted, threshold)
    result.kpis['skipped_count'] = sum(1 for t in result.tests if t['skipped'])
    stamps = [str(r['last_run_at']) for r in eff if r.get('last_run_at')]
    result.last_run = _clean_text(max(stamps), limit=40) if stamps else None
    return result


def _plan_languages(
    store: DatabaseStore,
    data_file: Optional[str],
    run_info: Optional[Dict[str, Dict[str, Any]]],
    requested: Optional[Sequence[str]],
) -> List[Dict[str, Any]]:
    """Decide which languages take part, whether each ran in this invocation, and whether there is data to analyse."""
    counts = {lang: store.count_test_runs(lang, runner=ADAPTERS[lang].runner) for lang in LANGUAGE_ORDER}
    have_file = bool(data_file) and os.path.isfile(data_file)
    plan: List[Dict[str, Any]] = []
    for lang in LANGUAGE_ORDER:
        if requested is not None and lang not in requested:
            continue
        info = (run_info or {}).get(lang)
        rows = counts[lang]
        if info is not None:
            ran = info['ran']
        elif run_info is None:
            ran = True
        else:
            ran = False  # the pipeline said nothing about this language yet its data exists
        if info is None and lang == 'javascript' and rows == 0:
            continue
        if info is None and lang == 'python':
            only_js_data = (
                rows == 0 and not have_file and counts['javascript'] > 0
                and (requested is None or 'javascript' in requested)
            )
            if only_js_data or (run_info is not None and rows == 0):
                continue
        plan.append({'lang': lang, 'info': info, 'ran': ran, 'rows': rows, 'analyze': ran or rows > 0})
    return plan


def _language_entry(
    item: Dict[str, Any],
    analysis: Optional[_Analysis],
    threshold: float,
    root: Path,
    python_versions: Dict[str, str],
) -> Dict[str, Any]:
    adapter = ADAPTERS[item['lang']]()
    info = item['info'] or {}
    ran = item['ran']
    if ran:
        status = 'ran'
    else:
        status = 'stale' if analysis is not None else 'no-data'
    reason = None if ran else (info.get('reason') or ('not-detected' if item['info'] is None else 'unknown'))
    versions = info.get('versions') or (python_versions if adapter.language == 'python' else {})
    fix = info.get('fix') or (DEFAULT_FIX.get(reason) if reason else None)
    entry = {
        'id': adapter.language,
        'label': 'JavaScript (Chromium)' if item.get('browser_only') else adapter.label,
        'name': adapter.name,
        'tests': (len(analysis.tests) if analysis else 0) + item.get('measured_browser', 0),
        'ran': ran,
        'status': status,
        'reason': reason,
        'detail': None if ran else info.get('detail'),
        'fix': None if ran else fix,
        'tool_version': _versions_text(versions),
        'tool_versions': versions,
        'slow_threshold': threshold,
        'last_run': analysis.last_run if analysis else None,
        'include': (info.get('include') or JS_DEFAULT_INCLUDE) if adapter.language == 'javascript' else None,
        'source_scope': info.get('scope'),
        'assertion_note': adapter.assertion_note,
        'safety_net_note': copy.deepcopy(adapter.safety_net_note),
    }
    if analysis is not None and analysis.data_note:
        entry['data_note'] = analysis.data_note
    return entry


def _coverage_summary(analysis: _Analysis) -> Dict[str, Any]:
    net, mod = analysis.sym_net, analysis.mod_cov
    return {
        'kind': 'module' if analysis.adapter.language == 'python' else 'symbol',
        'cov_pct': mod['cov_pct'],
        'stmts': mod['stmts'],
        'miss_stmts': mod['miss_stmts'],
        'branches': mod['branches'],
        'miss_branches': mod['miss_branches'],
        'total_symbols': net['total_symbols'],
        'covered_symbols': net['covered_symbols'],
        'uncovered_symbols': net['uncovered_symbols'],
        'low_modules': mod['low_modules'],
        'uncovered_top': net['uncovered_top'],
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
    runs = store.get_runner_test_runs('playwright')
    recorded = any((run['details'] or {}).get('browser_js') == 'measured' for run in runs)
    digest = store.get_current_playwright_source_digest() if recorded else None
    symbols = store.get_test_covered_symbol_ids('javascript', runner='playwright') if recorded else {}
    for run in runs:
        details = run['details']
        if not details:
            continue  # an older/result-less identity has no navigable Playwright outcome
        title = _clean_text(' › '.join(details['title_path']), root, limit=2048)
        coverage_status = details.get('browser_js', 'not-collected')
        if coverage_status == 'measured' and (digest is None or details.get('browser_js_sha256') != digest):
            coverage_status = 'unavailable'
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
            'attempts': details['attempts'], 'coverage_status': coverage_status,
            'cov': len(symbols.get(run['test_id'], ())) if coverage_status == 'measured' else None,
            'uniq': None, 'sps': None, 'asserts': None, 'overlap_pct': None,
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


def _project_symbols(store, tests, edge_map, plan, browser_capture, threshold):
    """Translate native collector state into the common projection input contract."""
    requested = set(ADAPTERS)  # Indexed source can be available even without a collector.
    seen = Counter()
    rows = {}
    scope_ids = {}
    for item in plan:
        lang = item['lang']
        adapter = ADAPTERS[lang]()
        config = item['info'] or {}
        search = adapter.production_symbols(store, config.get('roots'), bool(config.get('explicit')))
        if not item.get('browser_only'):
            scope_ids[adapter.runner] = (item, {row['id'] for row in search}, config)
        rows.update({row['id']: (lang, row) for row in search})
    for lang in sorted(requested):
        adapter = ADAPTERS[lang]()
        rows.update({row['id']: (lang, row) for row in adapter.production_symbols(store)})
    targets = []
    for sym_id, (lang, row) in sorted(rows.items(), key=lambda item: (
        item[1][1]['file_path'], item[1][1]['line_number'] or 0, item[0],
    )):
        path = row['file_path']
        if path == 'via/pytest_plugin.py':
            continue
        label = '.'.join(filter(None, (row['parent_name'], row['symbol_name'])))
        kind = row['symbol_type']
        base = f'{path}:{kind}:{label}'
        seen[base] += 1
        targets.append({'id': sym_id, 'key': f'{base}#{seen[base]}', 'kind': 'symbols', 'type': kind,
                        'path': path, 'line': row['line_number'], 'label': label, 'language': lang,
                        'tests': edge_map.get(sym_id, [])})
    by_id = {row['id']: index for index, row in enumerate(targets)}
    capabilities = {}
    for runner, (item, ids, config) in scope_ids.items():
        state = 'measured' if item['ran'] else 'stale' if item['rows'] else 'unavailable'
        roots = tuple(sorted(config.get('roots') or ('.',)))
        capabilities[runner] = Capture(state, frozenset({item['lang']}), roots,
                                       frozenset(by_id[i] for i in ids if i in by_id), threshold)
    pilot = frozenset(i for i, target in enumerate(targets) if target['path'] == APP_PATH)
    if browser_capture:
        latest = browser_capture.get('latest') or browser_capture.get('published') or {}
        status = ('partial' if latest.get('status') == 'partial' else
                  'measured' if latest.get('status') == 'complete' and any(
                      row['runner'] == 'playwright' and row['coverage_status'] == 'measured' for row in tests
                  ) else 'unavailable')
        capabilities['playwright'] = Capture(status, frozenset({'javascript'}), (APP_PATH,), pilot, threshold)
    sources = {'captured': ('Collector scopes', None), 'project': ('Indexed production', None)}
    if pilot:
        sources['pilot'] = (APP_PATH, pilot)
    return build_projection(tests, targets, capabilities, sources)


def build_unified_quality_data(
    store: DatabaseStore,
    branch_data_file: Optional[str],
    slow_threshold: float = DEFAULT_SLOW_THRESHOLD,
    slow_threshold_js: float = DEFAULT_SLOW_THRESHOLD_JS,
    update_history: bool = True,
    run_info: Optional[Dict[str, Any]] = None,
    languages: Optional[Sequence[str]] = None,
    _current_summary_out: Optional[Dict[str, Any]] = None,
    legacy_metrics: bool = True,
) -> Dict[str, Any]:
    """Assemble the test-quality payload for every language in play.

    *run_info* (optional) is what the pipeline knows: per language `ran`,
    `reason`, `detail`, `fix`, `versions`, `include`, `scope`. Without it every
    language that has data counts as having run. *languages* restricts the
    languages considered (the Python-only wrapper passes `('python',)`).
    `_current_summary_out` captures the validated generation summary for publishing
    a refresh candidate after HTML succeeds, without embedding candidate points twice.
    """
    root = Path(store.index_root)
    info = normalize_run_info(run_info, root)
    plan = _plan_languages(store, branch_data_file, info, languages)
    capture_plan = copy.deepcopy(plan)
    browser_capture = (
        store.get_runner_capture('playwright') if languages is None or 'javascript' in languages else {}
    )
    if not legacy_metrics and not browser_capture and not any(item['rows'] for item in plan):
        raise ValueError(
            'No imported test results to report. For Python per-test coverage, '
            'capture with `--cov-branch --cov-context=test` and import with `via coverage import-contexts`.'
        )
    browser = _browser_rows(store, root) if browser_capture else []
    measured_browser = sum(row['coverage_status'] == 'measured' for row in browser)
    if measured_browser:
        js_item = next((item for item in plan if item['lang'] == 'javascript'), None)
        if not js_item or not js_item['analyze']:
            js_item = {
                'lang': 'javascript', 'ran': True, 'analyze': True, 'rows': 0, 'browser_only': True,
                'info': {'roots': [APP_PATH], 'explicit': True, 'scope': APP_PATH},
            }
            plan = [item for item in plan if item['lang'] != 'javascript'] + [js_item]
        js_item['measured_browser'] = measured_browser
        if js_item['info'] and js_item['info'].get('roots'):
            js_item['info']['roots'] = list(dict.fromkeys((*js_item['info']['roots'], APP_PATH)))
    if browser_capture and (not branch_data_file or not os.path.isfile(branch_data_file)) and run_info is None:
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
        if not item['analyze']:
            continue
        lang = item['lang']
        adapter = ADAPTERS[lang]()
        data_ref = branch_data_file if lang == 'python' else store
        source_info = item['info'] or {}
        analyses[lang] = _analyze(
            adapter, store, data_ref, thresholds[lang], allow_missing_data=not item['ran'],
            source_roots=source_info.get('roots'), explicit_roots=bool(source_info.get('explicit')),
            legacy_metrics=legacy_metrics,
        )
    if not analyses and not browser_capture:
        raise ValueError(
            "No test results to report. Fix: run `via coverage run` (Python and/or JavaScript tests) first."
        )

    python_versions = _python_versions()
    entries = [
        _language_entry(item, analyses.get(item['lang']), thresholds[item['lang']], root, python_versions)
        for item in plan
    ]
    active = [a for lang in LANGUAGE_ORDER if (a := analyses.get(lang))]
    tests = sorted(
        (t for a in active for t in a.tests),
        key=lambda r: (_FLAG_RANK[r['flag']], -r['dur'], r['cov']),
    )
    files = sorted((f for a in active for f in a.files), key=lambda x: -x['dur'])
    kpis_by_lang = {a.adapter.language: copy.deepcopy(a.kpis) for a in active}
    kpis = _merge_kpis([a.kpis for a in active]) if active else _summarize_kpis([], slow_threshold)
    primary = active[0] if active else None
    all_keys: Set[str] = set().union(*(a.sym_net['all_keys'] for a in active))
    covered_keys: Set[str] = set().union(*(a.sym_net['covered_keys'] for a in active))
    scope = {e['id']: e['source_scope'] for e in entries if e['source_scope']} or None

    coverage_by_lang = {a.adapter.language: _coverage_summary(a) for a in active}
    prod_rows = [{**r, 'lang': a.adapter.language} for a in active for r in a.sym_net['prod_rows']]
    edges = _read_symbol_edges(store, [*tests, *browser])
    symbols = _build_symbol_test_index(store, prod_rows, [*tests, *browser], edges=edges)
    breadth_by_lang = build_breadth_by_lang([*tests, *browser], symbols, entries)
    real_tests = [row for row in tests if not row['test_id'].endswith(f'::{SHARED_RUN}')]  # a shared-run row is not a test
    runner_summary = {}
    published_digest = None
    runner_results = None
    if browser_capture:
        for row in tests:
            row['runner'] = ADAPTERS[row['lang']].runner
        runner_summary = _runner_summary([*real_tests, *browser], browser_capture)
        published_digest = browser_capture.get('published', {}).get('digest')
        if published_digest:
            runner_results = {
                'scope': sorted({*(ADAPTERS[item['lang']].runner for item in plan
                                    if item['analyze'] and not item.get('browser_only')), 'playwright'}),
                'test_count': sum(counts['tests'] for counts in runner_summary.values()),
                'duration': round(sum(counts['duration'] for counts in runner_summary.values()), 4),
            }
    common, requirements, dom_coverage = None, {}, {}
    if languages is None:
        from .requirement_evidence import build_dom_coverage, build_requirement_results, project_assertion_coverage

        success_label = 'Passed'
        labels = {'pass': success_label, 'fail': 'Failed', 'error': 'Error', 'skip': 'Skipped'}
        capture_status = {test_id: state for item in active
                          for test_id, state in item.adapter.symbol_capture_status(store).items()}
        cases = [{**row, 'runner': ADAPTERS[row['lang']].runner,
                  'outcome_label': labels.get(row['status'], 'Outcome unavailable'),
                  'coverage_status': 'not-collected' if row['skipped'] else capture_status.get(row['test_id'], 'measured')}
                 for row in tests]
        cases.extend({**row, 'failed': row['status'] in _FAILED_STATUSES, 'skipped': row['status'] == 'skip'}
                     for row in browser)
        common = _project_symbols(store, cases, edges, capture_plan, browser_capture, slow_threshold)
        common['cases'] = [[row['runner'], row['outcome_label']] for row in cases]
        latest = browser_capture.get('latest', {})
        if latest.get('status') in ('partial', 'rejected'):
            note = latest.get('selection') if latest['status'] == 'partial' else latest.get('reason')
            suffix = _clean_text(note, root, 120)
            common['capture_notes'] = [{'runner': 'playwright',
                                        'text': f"Latest capture {latest['status']}" + (f' ({suffix})' if suffix else '')
                                        + '. Showing saved outcomes without new coverage credit.'}]
        common['diagnostics'] = [diagnostic for item in active
                                 if (diagnostic := item.adapter.native_diagnostic(item.mod_cov))]
        stale_runners = frozenset(ADAPTERS[item['lang']].runner for item in plan if not item['ran'])
        requirements = build_requirement_results(store, stale_runners=stale_runners)
        dom_coverage = build_dom_coverage(store, stale_runners=stale_runners)
        project_assertion_coverage(common, cases, requirements, dom_coverage)
        if not legacy_metrics:
            overview = common['selections']['symbols|all|all|captured']
            chosen = overview['totals']
            kpis.update(total_tests=chosen['tests'], total_dur=chosen['duration'], slow_count=chosen['slow'],
                        flagged_total=chosen['flagged'], flagged_count=chosen['flagged'])
            all_keys = {common['targets']['symbols'][i]['key'] for i in overview['measured_targets']}
            covered_keys = {common['targets']['symbols'][i]['key'] for i in overview['covered_targets']}
    if update_history and (primary is not None or published_digest):
        diff = coverage_history.update_history(
            root,
            coverage_history.fingerprint(
                branch_data_file if 'python' in analyses else None, root / '.via' / 'js' / 'cov',
                playwright_digest=published_digest,
                runner_scope=runner_results['scope'] if runner_results else None,
            ),
            ((overview['percentage'] or 0.0) if common is not None and not legacy_metrics else
             primary.mod_cov['cov_pct'] if primary is not None else 0.0),
            kpis,
            tests,
            files,
            all_keys,
            covered_keys,
            kpis_by_lang=kpis_by_lang,
            source_scope=scope,
            coverage_by_lang=coverage_by_lang,
            breadth_by_lang=breadth_by_lang,
            runner_results=runner_results,
            projection=projection_snapshot(common, cases) if common is not None else None,
        )
    else:
        diff = coverage_history.no_history()
    current = diff.pop('_baseline_candidate', None)
    if _current_summary_out is not None and current is not None:
        _current_summary_out.update(current)

    coverage_summary = {**(coverage_by_lang[primary.adapter.language] if primary else {}), **diff}
    coverage_summary.pop('kind', None)
    if common is not None and not legacy_metrics:
        coverage_summary.update(cov_pct=overview['percentage'], total_symbols=overview['measured'],
                                covered_symbols=overview['covered'],
                                uncovered_symbols=overview['measured'] - overview['covered'])
    parse_warnings, import_notes = _read_notes(store, root)
    payload = {
        'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'overlap_mode': primary.overlap_mode if primary else None,
        'overlap_modes': {a.adapter.language: a.overlap_mode for a in active},
        'kpis': kpis,
        'coverage': coverage_summary,
        'tests': [*tests, *browser],
        'files': files,
        'symbols': symbols,
        'breadth_by_lang': breadth_by_lang,
        # Additive multi-language keys (ADR-29-4).
        'lang': primary.adapter.language if primary else 'javascript',
        'kpis_by_lang': kpis_by_lang,
        'coverage_by_lang': coverage_by_lang,
        'languages': entries,
        'source_scope': scope,
        'parse_warnings': parse_warnings,
        'import_notes': import_notes if 'javascript' in analyses else [],
    }
    if runner_summary:
        payload['runner_summary'] = runner_summary
    if primary is None:
        payload['coverage_status'] = 'not-collected'
    if common is not None:
        common['notes'] = ([f'{parse_warnings} files had parser diagnostics'] if parse_warnings else []) + import_notes
        if not legacy_metrics:
            compact_projection(common)
        payload['coverage_projection'] = common
        if requirements:
            payload['requirements'] = requirements
        if dom_coverage:
            payload['dom_coverage'] = dom_coverage
    return payload
