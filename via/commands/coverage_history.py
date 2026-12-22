"""Run history and before/after comparison for the test-quality report (Sprint 29, Task 4.2).

TLDR:
    Keeps `.via/coverage_history.json` (current and previous snapshot) and turns
    the two into the report's comparison block: overall deltas, per-language
    deltas (`by_lang`), symbols that lost coverage, and a visible
    `source scope changed (was X, now Y)` message when the measured scope differs
    (this also covers the v0.2.0 switch from whole-project to `auto`). A
    snapshot written before languages existed is read as Python-only, and one
    written before scopes were recorded counts as an unknown scope.
    The fingerprint covers `.coverage` and the JavaScript capture files, so a
    JavaScript-only change rotates the snapshot too.
"""

import hashlib
import json
import math
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from via.commands.coverage_breadth import clean_breadth_bands, clean_breadth_by_lang
from via.commands.coverage_projection import DEFAULT_SELECTION, HISTORY_DETAIL_FIELDS
from via.core.safe_write import UnsafePathError, write_via_file
from via.core.untrusted_json import UntrustedJsonError, is_clean_string, load_untrusted_json

HISTORY_FILE = 'coverage_history.json'
LEGACY_SCOPE = 'not recorded'
_WORKER_FILE = re.compile(r'[0-9]+-[0-9a-f]+\.json')
_RECORDED_DATE = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z')
_LANGUAGE_NAMES = {'python': 'Python', 'javascript': 'JavaScript'}
_WHOLE_PROJECT = 'whole project'
_MAX_FINGERPRINT_FILE = 16 * 1024 * 1024
MAX_HISTORY_BYTES = 16 * 1024 * 1024
MAX_HISTORY_ITEMS = 200_000
MAX_RETAINED_RUNS = 20
MAX_SCATTER_POINTS_PER_RUN = 10_000
MAX_RETAINED_SCATTER_BYTES = 2 * 1024 * 1024
BASELINE_FILE = 'coverage-baseline.json'
BASELINE_CANDIDATE_FILE = 'coverage_baseline_candidate.json'
MAX_BASELINE_BYTES = MAX_RETAINED_SCATTER_BYTES + 128 * 1024
_FLAGS = frozenset({
    'failed', 'slow-zero', 'slow-low', 'slow-overlap', 'slow-0uniq', 'mocks-only', 'smelly-assert', 'ok', 'skipped',
})
_NUMBER_FIELDS = ('cov_pct', 'total_dur', 'slow_dur')
_COUNT_FIELDS = ('slow_count', 'flagged_count', 'total_tests', 'covered_symbols')


def _is_number(value: Any) -> bool:
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def _clean_scatter(value: Any) -> List[List[Any]]:
    """Only well-formed `[test_id, dur, cov, flag]` points; the report embeds them, so each one is checked."""
    if not isinstance(value, list):
        return []
    points = []
    for item in value[:MAX_HISTORY_ITEMS]:
        if (
            isinstance(item, list) and len(item) == 4 and is_clean_string(item[0], 1024)
            and _is_number(item[1]) and item[1] >= 0 and _is_number(item[2]) and item[2] >= 0
            and isinstance(item[3], str) and item[3] in _FLAGS
        ):
            points.append(item)
    return points


def _clean_by_lang(value: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(value, dict):
        return out
    for lang, entry in value.items():
        if lang in _LANGUAGE_NAMES and isinstance(entry, dict) and all(
            _is_number(entry.get(k)) for k in ('total_tests', 'total_dur', 'slow_dur', 'flagged_count')
        ):
            out[lang] = {k: entry[k] for k in ('total_tests', 'total_dur', 'slow_dur', 'flagged_count')}
    return out


def _clean_snapshot(raw: Any) -> Optional[Dict[str, Any]]:
    """A snapshot read from disk reduced to the fields that validate; None when it is not an object.

    A bad field is dropped (the comparison then uses its default), never raised on.
    """
    if not isinstance(raw, dict):
        return None
    if not _is_number(raw.get('total_dur')):
        return None  # not a usable snapshot: treat as no previous results
    snap: Dict[str, Any] = {k: raw[k] for k in _NUMBER_FIELDS if _is_number(raw.get(k))}
    snap.update({k: raw[k] for k in _COUNT_FIELDS if _is_number(raw.get(k))})
    keys = raw.get('covered_keys')
    if isinstance(keys, list):
        snap['covered_keys'] = [k for k in keys[:MAX_HISTORY_ITEMS] if is_clean_string(k, 2048)]
    files = raw.get('file_durations')
    if isinstance(files, dict):
        snap['file_durations'] = {
            k: v for k, v in list(files.items())[:MAX_HISTORY_ITEMS] if is_clean_string(k, 1024) and _is_number(v)
        }
    snap['scatter_points'] = _clean_scatter(raw.get('scatter_points'))
    raw_points = raw.get('scatter_points')
    snap['scatter_complete'] = (
        isinstance(raw_points, list) and len(snap['scatter_points']) == len(raw_points)
        and raw.get('scatter_complete') is not False
    )
    by_lang = _clean_by_lang(raw.get('by_lang'))
    if by_lang:
        snap['by_lang'] = by_lang
    if 'breadth_by_lang' in raw:
        snap['breadth_by_lang'] = clean_breadth_by_lang(raw['breadth_by_lang'])
    scope = raw.get('source_scope')
    if isinstance(scope, dict):
        clean = {k: v for k, v in scope.items() if k in _LANGUAGE_NAMES and is_clean_string(v, 2048)}
        if clean:
            snap['source_scope'] = clean
    runner_results = _clean_runner_results(raw.get('runner_results'))
    if runner_results:
        snap['runner_results'] = runner_results
    if common := _clean_projection(raw.get('projection')):
        snap['projection'] = common
    return snap


def _clean_projection(raw: Any) -> dict:
    """Validate new metric snapshots without converting older units."""
    if not isinstance(raw, dict) or raw.get('version') != 1 or not isinstance(raw.get('selections'), dict):
        return {}
    selections = {}
    for name, row in list(raw['selections'].items())[:128]:
        if not is_clean_string(name, 1024) or not isinstance(row, dict):
            continue
        key = row.get('key')
        counts = [row.get(k) for k in ('covered', 'measured', 'eligible')]
        if (not isinstance(key, str) or len(key) != 64 or any(c not in '0123456789abcdef' for c in key)
                or any(type(v) is not int for v in counts) or not 0 <= counts[0] <= counts[1] <= counts[2]):
            continue
        state = row.get('availability')
        if state not in ('measured', 'unavailable', 'partial', 'stale', 'empty'):
            continue
        percentage = row.get('percentage')
        item = {'key': key, 'covered': counts[0], 'measured': counts[1], 'eligible': counts[2],
                'availability': state, 'percentage': percentage if _valid_metric(percentage, rate=True) else None}
        totals = row.get('totals')
        if isinstance(totals, dict):
            item['totals'] = {k: totals[k] for k in ('tests', 'duration', 'measured_tests', 'flagged', 'slow')
                              if _valid_metric(totals.get(k))}
        scopes = row.get('scopes')
        if isinstance(scopes, list):
            item['scopes'] = [{**{'runner': s['runner'], 'status': s['status']}, 'roots': [
                root for root in s['roots'][:64] if is_clean_string(root, 1024)
            ]} for s in scopes[:24] if isinstance(s, dict) and is_clean_string(s.get('runner'), 64)
                and is_clean_string(s.get('status'), 32) and isinstance(s.get('roots'), list)]
        if (bands := clean_breadth_bands(row.get('breadth'))) is not None:
            item['breadth'] = bands
        if (points := _compact_scatter(row.get('scatter'))) is not None:
            item['scatter'] = points
        files = row.get('files')
        if isinstance(files, dict) and len(files) <= 10_000:
            item['files'] = {path: value for path, value in files.items()
                             if is_clean_string(path, 1024) and _valid_metric(value)}
        graph = (row.get('targets'), row.get('covered_targets'))
        if all(isinstance(values, list) and len(values) == count <= 10_000
               and all(is_clean_string(key, 2048) for key in values) and len(set(values)) == count
               for values, count in zip(graph, (counts[1], counts[0]))) and set(graph[1]).issubset(graph[0]):
            item['targets'], item['covered_targets'] = graph
        selections[name] = item
    return {'version': 1, 'selections': selections} if selections else {}


def _valid_metric(value: Any, rate: bool = False) -> bool:
    return _is_number(value) and value >= 0 and (not rate or value <= 100)


def _clean_runner_results(value: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(value, dict):
        return None
    scope = value.get('scope')
    count = value.get('test_count')
    duration = value.get('duration')
    if (
        not isinstance(scope, list) or not 1 <= len(scope) <= 3
        or not all(runner in ('pytest', 'vitest', 'playwright') for runner in scope)
        or len(set(scope)) != len(scope)
        or not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= MAX_HISTORY_ITEMS
        or not _valid_metric(duration)
    ):
        return None
    return {'scope': sorted(scope), 'test_count': count, 'duration': duration}


def compare_runner_results(before: Any, after: Any) -> Optional[Dict[str, Any]]:
    """Result counts and time are comparable only for identical runner scopes."""
    if not before and not after:
        return None
    if not before or not after or before['scope'] != after['scope']:
        return {'status': 'incompatible-scope'}
    return {
        'status': 'comparable',
        'test_count': _delta(before['test_count'], after['test_count'], 0),
        'duration': _delta(before['duration'], after['duration'], 4),
    }


def _recorded_date(recorded: Any) -> Optional[str]:
    try:
        if not isinstance(recorded, str) or not _RECORDED_DATE.fullmatch(recorded):
            raise ValueError
        datetime.fromisoformat(recorded[:-1] + '+00:00')
    except ValueError:
        return None
    return recorded


def _clean_coverage_summaries(coverage: Any) -> Dict[str, Any]:
    clean = {}
    if not isinstance(coverage, dict):
        return clean
    for lang in _LANGUAGE_NAMES:
        entry = coverage.get(lang)
        if isinstance(entry, dict) and entry.get('kind') in ('module', 'symbol'):
            clean[lang] = {'kind': entry['kind']}
            clean[lang].update({
                key: entry[key] for key in ('cov_pct', 'covered_symbols')
                if _valid_metric(entry.get(key), rate=key == 'cov_pct')
            })
    return clean


def _clean_summary(raw: Any) -> Optional[Dict[str, Any]]:
    """Aggregate metrics plus optional complete, compact graph points; no full test/file/symbol rows."""
    if not isinstance(raw, dict) or not _valid_metric(raw.get('total_dur')):
        return None
    summary = {
        key: raw[key] for key in (*_NUMBER_FIELDS, *_COUNT_FIELDS)
        if _valid_metric(raw.get(key), rate=key == 'cov_pct')
    }
    summary['recorded_at'] = _recorded_date(raw.get('recorded_at'))
    by_lang = _clean_by_lang(raw.get('by_lang'))
    if by_lang:
        summary['by_lang'] = by_lang
    if 'breadth_by_lang' in raw:
        summary['breadth_by_lang'] = clean_breadth_by_lang(raw['breadth_by_lang'])
    scope = raw.get('source_scope')
    if isinstance(scope, dict):
        summary['source_scope'] = {key: scope[key] for key in _LANGUAGE_NAMES if is_clean_string(scope.get(key), 2048)}
    runner_results = _clean_runner_results(raw.get('runner_results'))
    if runner_results:
        summary['runner_results'] = runner_results
    coverage = _clean_coverage_summaries(raw.get('coverage_by_lang'))
    if coverage:
        summary['coverage_by_lang'] = coverage
    points = _compact_scatter(raw.get('scatter_points')) if raw.get('scatter_complete') is not False else None
    if points is not None:
        summary['scatter_points'] = points
    if common := _clean_projection(raw.get('projection')):
        summary['projection'] = common
    return summary


def _compact_scatter(raw: Any) -> Optional[List[List[Any]]]:
    """Keep an entire small point set or none; never pass off partial capture as the whole baseline."""
    if not isinstance(raw, list) or len(raw) > MAX_SCATTER_POINTS_PER_RUN:
        return None
    points = _clean_scatter(raw)
    return points if len(points) == len(raw) else None


def _bound_scatter_history(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Preserve summaries and reserve default chart and file detail for the latest pair."""
    retained = [dict(run) for run in runs[-MAX_RETAINED_RUNS:]]
    preferred = []
    optional = []
    for offset, run in enumerate(reversed(retained)):
        optional.append((run, ('scatter_points',)))
        if (common := run.get('projection')) and isinstance(common.get('selections'), dict):
            retained_scopes = {}
            for key, row in common['selections'].items():
                kept = dict(row)
                for fields in HISTORY_DETAIL_FIELDS:
                    queue = preferred if offset < 2 and key == DEFAULT_SELECTION and len(fields) == 1 else optional
                    queue.append((kept, fields))
                retained_scopes[key] = kept
            run['projection'] = {'version': common['version'], 'selections': retained_scopes}
    remaining = MAX_RETAINED_SCATTER_BYTES
    for row, fields in preferred + optional:
        if not all(field in row for field in fields):
            continue
        value = row[fields[0]] if len(fields) == 1 else [row[field] for field in fields]
        size = len(json.dumps(value, separators=(',', ':')).encode('utf-8'))
        if size <= remaining:
            remaining -= size
        else:
            for field in fields:
                row.pop(field)
    return retained


def _summary(snapshot: Dict[str, Any], recorded_at: Optional[str] = None) -> Dict[str, Any]:
    raw = {**snapshot, 'recorded_at': recorded_at}
    if not raw.get('by_lang'):
        raw['by_lang'] = _prev_by_lang(snapshot)
    return _clean_summary(raw) or {}


def _summary_matches(snapshot: Dict[str, Any], summary: Dict[str, Any]) -> bool:
    """Match the authoritative latest pair without borrowing a timestamp from a different summary."""
    keys = (*_NUMBER_FIELDS, *_COUNT_FIELDS, 'by_lang', 'source_scope', 'runner_results')
    expected = _summary(snapshot)
    return all(expected.get(key) == summary.get(key) for key in keys)


def _retained_runs(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    prev, cur = state.get('previous'), state.get('current')
    runs = state.get('runs') or [_summary(s) for s in (prev, cur) if isinstance(s, dict)]
    if isinstance(cur, dict):
        if not runs or not _summary_matches(cur, runs[-1]):
            runs.append(_summary(cur))
        if isinstance(prev, dict) and (len(runs) < 2 or not _summary_matches(prev, runs[-2])):
            runs.insert(len(runs) - 1, _summary(prev))
    return _seed_pair_points(runs, cur, prev)


def _seed_pair_points(
    runs: List[Dict[str, Any]], cur: Optional[Dict[str, Any]], prev: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    for offset, snapshot in ((1, cur), (2, prev)):
        if isinstance(snapshot, dict) and len(runs) >= offset and _summary_matches(snapshot, runs[-offset]):
            summary = _summary(snapshot)
            points = summary.get('scatter_points')
            if points is not None:
                runs[-offset]['scatter_points'] = points
            if 'breadth_by_lang' in summary:
                runs[-offset]['breadth_by_lang'] = summary['breadth_by_lang']
    return _bound_scatter_history(runs)


def read_state(root: Path) -> Dict[str, Any]:
    """The history file as `{current_hash, current, previous}`; anything unreadable or malformed is "no history".

    The file is untrusted (a repository can ship `.via/`): no symlink is followed, the size is capped and every
    field is validated.
    """
    try:
        raw = load_untrusted_json(root / '.via' / HISTORY_FILE, MAX_HISTORY_BYTES)
    except (UntrustedJsonError, OSError, ValueError, RecursionError):
        return {}
    if not isinstance(raw, dict):
        return {}
    digest = raw.get('current_hash')
    state = {
        'current_hash': digest if is_clean_string(digest, 64) else None,
        'current': _clean_snapshot(raw.get('current')),
        'previous': _clean_snapshot(raw.get('previous')),
    }
    if isinstance(raw.get('runs'), list):
        state['runs'] = _bound_scatter_history([
            run for item in raw['runs'][-MAX_RETAINED_RUNS:] if (run := _clean_summary(item)) is not None
        ])
    return state


def _paths_alias(output: Path, reference: Path) -> bool:
    if output.absolute() == reference.absolute():
        return True
    try:
        if output.resolve() == reference.resolve():
            return True
        return output.exists() and reference.exists() and output.samefile(reference)
    except (OSError, RuntimeError):
        return False  # A broken reference is handled by read_baseline; it must not block unrelated output.


def is_baseline_output(root: Path, output: Path) -> bool:
    """Protect the reference even when an output names a symlink or hardlink alias."""
    return _paths_alias(output, root / BASELINE_FILE)


def is_reserved_output(root: Path, output: Path) -> bool:
    return is_baseline_output(root, output) or _paths_alias(output, root / '.via' / BASELINE_CANDIDATE_FILE)


def read_baseline(root: Path) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Read an optional versioned reference, never write or repair the checked-in file."""
    path = root / BASELINE_FILE
    try:
        path.lstat()
    except FileNotFoundError:
        return None, None
    except OSError:
        return None, 'Checked-in baseline unavailable: file not readable; using rolling history.'
    try:
        raw = load_untrusted_json(path, MAX_BASELINE_BYTES)
        if not isinstance(raw, dict) or type(raw.get('version')) is not int or raw['version'] != 1:
            raise ValueError('unsupported version')
        snapshot = _clean_summary(raw.get('snapshot'))
        if snapshot is None:
            raise ValueError('invalid summary')
        return _bound_scatter_history([snapshot])[0], None
    except (UntrustedJsonError, OSError, ValueError, RecursionError):
        return None, 'Checked-in baseline unavailable: invalid, unsafe or unsupported version; using rolling history.'


def write_baseline_candidate(root: Path, snapshot: Dict[str, Any]) -> bool:
    """Publish a runtime refresh candidate after successful HTML generation; never advance the reference."""
    clean = _clean_summary(snapshot)
    if clean is None or is_baseline_output(root, root / '.via' / BASELINE_CANDIDATE_FILE):
        return False
    clean = _bound_scatter_history([clean])[0]
    encoded = json.dumps({'version': 1, 'snapshot': clean}, separators=(',', ':'))
    if len(encoded.encode('utf-8')) > MAX_BASELINE_BYTES:
        return False
    try:
        write_via_file(root, (BASELINE_CANDIDATE_FILE,), encoded)
    except (UnsafePathError, OSError):
        return False
    return True


def _write_state(root: Path, state: Dict[str, Any]) -> None:
    """Write the history without following links; a refusal only means no history is kept this run."""
    try:
        if is_baseline_output(root, root / '.via' / HISTORY_FILE):
            return
        encoded = json.dumps(state, separators=(',', ':'))
        if len(encoded.encode('utf-8')) > MAX_HISTORY_BYTES and isinstance(state.get('runs'), list):
            for run in state['runs']:
                run.pop('scatter_points', None)
            encoded = json.dumps(state, separators=(',', ':'))
        if len(encoded.encode('utf-8')) > MAX_HISTORY_BYTES:
            return  # Keep any existing readable history rather than writing a file the next run refuses.
        write_via_file(root, (HISTORY_FILE,), encoded)
    except (UnsafePathError, OSError):
        pass


def _hash_file(digest, path: str) -> None:
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)


def _js_capture_files(js_cov_dir: Optional[Path]) -> List[Path]:
    """Regular, non-link worker files of the JavaScript capture, in name order."""
    if js_cov_dir is None:
        return []
    try:
        names = sorted(n for n in os.listdir(js_cov_dir) if _WORKER_FILE.fullmatch(n))
    except OSError:
        return []
    found = []
    for name in names:
        path = Path(js_cov_dir) / name
        try:
            info = os.lstat(path)
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and info.st_size <= _MAX_FINGERPRINT_FILE:
            found.append(path)
    return found


def fingerprint(
    data_file: Optional[str], js_cov_dir: Optional[Path] = None, *, playwright_digest: Optional[str] = None,
    runner_scope: Optional[List[str]] = None,
) -> str:
    """16 hex characters over `.coverage` bytes and the JavaScript capture bytes.

    Without JavaScript files the value equals the pre-language fingerprint, so
    an existing history is not rotated by upgrading.
    """
    digest = hashlib.sha256()
    if data_file and os.path.isfile(data_file):
        _hash_file(digest, data_file)
    for path in _js_capture_files(js_cov_dir):
        digest.update(b'\0js\0' + path.name.encode('ascii'))
        try:
            _hash_file(digest, str(path))
        except OSError:
            continue
    if isinstance(playwright_digest, str) and re.fullmatch(r'[a-f0-9]{64}', playwright_digest):
        digest.update(b'\0playwright\0' + playwright_digest.encode('ascii'))
        for runner in runner_scope or ():
            digest.update(b'\0' + runner.encode('ascii'))
    return digest.hexdigest()[:16]


def scope_text(scope: Optional[Dict[str, str]]) -> Optional[str]:
    """`Python: via; JavaScript: src` for a recorded scope, None when no scope was recorded."""
    if not scope:
        return None
    known = list(_LANGUAGE_NAMES)
    ordered = sorted(scope.items(), key=lambda item: (known.index(item[0]) if item[0] in known else len(known), item[0]))
    return '; '.join(f"{_LANGUAGE_NAMES.get(lang, lang)}: {text}" for lang, text in ordered)


def _scope_change(prev: Dict[str, Any], scope: Optional[Dict[str, str]]) -> Optional[Dict[str, Any]]:
    """Compare the recorded scope of the previous run with this run's; None when this run's scope is unknown."""
    now = scope_text(scope)
    if now is None:
        return None
    prev_scope = prev.get('source_scope')
    was = scope_text(prev_scope if isinstance(prev_scope, dict) else None) or LEGACY_SCOPE
    if was == LEGACY_SCOPE:
        # Before scopes were recorded the default was the whole project.
        changed = not all(str(text).startswith(_WHOLE_PROJECT) for text in scope.values())
    else:
        changed = was != now
    return {
        'was': was,
        'now': now,
        'changed': changed,
        'message': f"source scope changed (was {was}, now {now})" if changed else None,
    }


def _lang_snapshot(kpis: Dict[str, Any]) -> Dict[str, Any]:
    flagged = int(kpis.get('flagged_total', kpis.get('flagged_count', 0)))
    return {
        'total_tests': kpis['total_tests'],
        'total_dur': kpis['total_dur'],
        'slow_dur': kpis['slow_dur'],
        'flagged_count': flagged,
    }


def _prev_by_lang(prev: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """A snapshot without `by_lang` predates JavaScript: its totals are Python's."""
    by_lang = prev.get('by_lang')
    if isinstance(by_lang, dict) and by_lang:
        return by_lang
    return {'python': {
        'total_tests': prev.get('total_tests'),
        'total_dur': prev.get('total_dur'),
        'slow_dur': prev.get('slow_dur'),
        'flagged_count': prev.get('flagged_count'),
    }}


def _delta(before: Any, after: Any, digits: int = 1) -> Dict[str, Any]:
    if before is None:
        return {'before': None, 'after': after, 'delta': None}
    return {'before': before, 'after': after, 'delta': round(after - before, digits)}


def _by_lang_comparison(prev: Dict[str, Any], by_lang: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    before_all = _prev_by_lang(prev)
    out: Dict[str, Any] = {}
    for lang, after in by_lang.items():
        before = before_all.get(lang) or {}
        out[lang] = {
            'total_tests': _delta(before.get('total_tests'), after['total_tests'], 0),
            'total_dur': _delta(before.get('total_dur'), after['total_dur']),
            'slow_dur': _delta(before.get('slow_dur'), after['slow_dur']),
            'flagged_count': _delta(before.get('flagged_count'), after['flagged_count'], 0),
        }
    return out


def build_comparison(
    prev: Dict[str, Any],
    cov_pct: float,
    kpis: Dict[str, Any],
    flagged_count: int,
    file_durs: Dict[str, float],
    all_keys: Set[str],
    covered_keys: Set[str],
    by_lang: Optional[Dict[str, Dict[str, Any]]] = None,
    source_scope: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Compute before/after deltas and symbol coverage regressions against `prev`."""
    prev_cov_set = set(prev.get('covered_keys', ()))
    # Only flag symbols that still exist in the codebase (avoid false alarms on deleted code)
    newly_uncovered = sorted((prev_cov_set & all_keys) - covered_keys)
    prev_files = prev.get('file_durations') or {}
    file_deltas = []
    for fname in set(prev_files) | set(file_durs):
        before = float(prev_files.get(fname, 0.0))
        after = float(file_durs.get(fname, 0.0))
        delta = round(after - before, 2)
        if abs(delta) >= 0.5:
            file_deltas.append({
                'file': fname,
                'before': round(before, 2),
                'after': round(after, 2),
                'delta': delta,
            })
    file_deltas.sort(key=lambda x: -abs(x['delta']))

    prev_dur = float(prev.get('total_dur', kpis['total_dur']))
    prev_cov = float(prev.get('cov_pct', cov_pct))
    prev_slow_dur = float(prev.get('slow_dur', kpis['slow_dur']))
    prev_flagged = int(prev.get('flagged_count', flagged_count))
    prev_covered = int(prev.get('covered_symbols', len(prev_cov_set)))
    comparison = {
        'total_dur': {'before': prev_dur, 'after': kpis['total_dur'], 'delta': round(kpis['total_dur'] - prev_dur, 1)},
        'slow_dur': {'before': prev_slow_dur, 'after': kpis['slow_dur'], 'delta': round(kpis['slow_dur'] - prev_slow_dur, 1)},
        'flagged_count': {'before': prev_flagged, 'after': flagged_count, 'delta': flagged_count - prev_flagged},
        'cov_pct': {'before': prev_cov, 'after': cov_pct, 'delta': round(cov_pct - prev_cov, 1)},
        'covered_symbols': {'before': prev_covered, 'after': len(covered_keys), 'delta': len(covered_keys) - prev_covered},
        'file_deltas': file_deltas[:8],
        'prev_scatter': [] if prev.get('scatter_complete') is False else prev.get('scatter_points') or [],
        'prev_breadth_by_lang': clean_breadth_by_lang(prev.get('breadth_by_lang')),
        'by_lang': _by_lang_comparison(prev, by_lang) if by_lang else {},
        'source_scope': _scope_change(prev, source_scope),
    }
    return {
        'has_previous': True,
        'cov_delta_pct': round(cov_pct - prev_cov, 1),
        'dur_delta_s': round(kpis['total_dur'] - prev_dur, 1),
        'newly_uncovered': newly_uncovered,
        'newly_covered_count': len(covered_keys - prev_cov_set),
        'comparison': comparison,
    }


def _no_previous() -> Dict[str, Any]:
    return {
        'has_previous': False,
        'cov_delta_pct': None,
        'dur_delta_s': None,
        'newly_uncovered': [],
        'newly_covered_count': 0,
        'comparison': None,
    }


def no_history() -> Dict[str, Any]:
    """The comparison block of a run that does not read or write history."""
    return _no_previous()


def update_history(
    root: Path,
    fingerprint_value: str,
    cov_pct: float,
    kpis: Dict[str, Any],
    tests: List[Dict[str, Any]],
    files: List[Dict[str, Any]],
    all_keys: Set[str],
    covered_keys: Set[str],
    kpis_by_lang: Optional[Dict[str, Dict[str, Any]]] = None,
    source_scope: Optional[Dict[str, str]] = None,
    coverage_by_lang: Optional[Dict[str, Dict[str, Any]]] = None,
    breadth_by_lang: Optional[Dict[str, List[List[Any]]]] = None,
    runner_results: Optional[Dict[str, Any]] = None,
    projection: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compare against the prior run idempotently (rotates the snapshot only when the fingerprint changes)."""
    state = read_state(root)

    legacy_total = (
        kpis['slow_zero_count'] + kpis['slow_low_count'] + kpis['slow_overlap_count']
        + kpis['slow_0uniq_count'] + kpis['mocks_only_count'] + kpis.get('smelly_flag_count', 0)
    )
    flagged_count = int(kpis.get('flagged_total', kpis.get('flagged_count', legacy_total)))
    file_durs = {f['file']: round(float(f['dur']), 2) for f in files}
    scatter_pts = [[t['test_id'], t['dur'], t['cov'], t['flag']] for t in tests]
    by_lang = {lang: _lang_snapshot(k) for lang, k in (kpis_by_lang or {}).items()}
    snapshot = {
        'cov_pct': cov_pct,
        'total_dur': kpis['total_dur'],
        'slow_dur': kpis['slow_dur'],
        'slow_count': kpis['slow_count'],
        'flagged_count': flagged_count,
        'total_tests': kpis['total_tests'],
        'covered_symbols': len(covered_keys),
        'covered_keys': sorted(covered_keys),
        'file_durations': file_durs,
        'scatter_points': scatter_pts,
        'by_lang': by_lang,
        'source_scope': dict(source_scope) if source_scope else None,
        'coverage_by_lang': coverage_by_lang or {},
    }
    if breadth_by_lang is not None:
        snapshot['breadth_by_lang'] = clean_breadth_by_lang(breadth_by_lang)
    if runner_results is not None:
        snapshot['runner_results'] = runner_results
    if common := _clean_projection(projection):
        snapshot['projection'] = common
    prev = state.get('previous')
    cur = state.get('current')
    runs = _retained_runs(state)
    if state.get('current_hash') == fingerprint_value and cur and cur.get('projection'):
        snapshot['projection'] = cur['projection']
    if state.get('current_hash') != fingerprint_value:
        if cur:
            prev = cur
        runs.append(_summary(snapshot, datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')))
        runs = _bound_scatter_history(runs)
        state = {
            'current_hash': fingerprint_value,
            'current': snapshot,
            'previous': prev,
            'runs': runs,
        }
        _write_state(root, state)
    elif not (cur and cur.get('scatter_points') and cur.get('file_durations')):
        state['current'] = snapshot
        _write_state(root, state)
    elif ((breadth_by_lang is not None and cur.get('breadth_by_lang') != snapshot['breadth_by_lang'])
          or (projection is not None and cur.get('projection') != snapshot.get('projection'))):
        # Add derived bands to the same capture without rotating it or inventing a timestamp.
        state['current'] = {**cur, **{key: snapshot[key] for key in ('breadth_by_lang', 'projection') if key in snapshot}}
        state['runs'] = _seed_pair_points(runs, state['current'], prev)
        _write_state(root, state)

    if runs:
        # Rendering the same capture can refresh aggregate metrics without inventing another dated run.
        runs = _bound_scatter_history([*runs[:-1], _summary(snapshot, runs[-1].get('recorded_at'))])
    if not isinstance(prev, dict) or not prev:
        result = _no_previous()
    else:
        result = build_comparison(
            prev, cov_pct, kpis, flagged_count, file_durs, all_keys, covered_keys, by_lang, source_scope,
        )
        runner_comparison = compare_runner_results(prev.get('runner_results'), runner_results)
        if runner_comparison is not None:
            result['runner_comparison'] = runner_comparison
    if len(runs) > 1:
        result['history'] = {
            'runs': runs[-MAX_RETAINED_RUNS:],
            'previous_retained': isinstance(prev, dict) and _summary_matches(prev, runs[-2]),
        }
    current = _summary(snapshot, runs[-1].get('recorded_at') if runs else None)
    current = _bound_scatter_history([current])[0]
    result['_baseline_candidate'] = current
    baseline, notice = read_baseline(root)
    if baseline is not None:
        result['baseline'] = {
            'snapshot': baseline,
            'current': {key: value for key, value in current.items() if key != 'scatter_points'},
        }
    if notice:
        result['baseline_notice'] = notice
    return result
