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
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from via.core.safe_write import UnsafePathError, write_via_file
from via.core.untrusted_json import UntrustedJsonError, is_clean_string, load_untrusted_json

HISTORY_FILE = 'coverage_history.json'
LEGACY_SCOPE = 'not recorded'
_WORKER_FILE = re.compile(r'[0-9]+-[0-9a-f]+\.json')
_LANGUAGE_NAMES = {'python': 'Python', 'javascript': 'JavaScript'}
_WHOLE_PROJECT = 'whole project'
_MAX_FINGERPRINT_FILE = 16 * 1024 * 1024
MAX_HISTORY_BYTES = 16 * 1024 * 1024
MAX_HISTORY_ITEMS = 200_000
_FLAGS = frozenset({
    'failed', 'slow-zero', 'slow-low', 'slow-overlap', 'slow-0uniq', 'mocks-only', 'smelly-assert', 'ok', 'skipped',
})
_NUMBER_FIELDS = ('cov_pct', 'total_dur', 'slow_dur')
_COUNT_FIELDS = ('slow_count', 'flagged_count', 'total_tests', 'covered_symbols')


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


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
    by_lang = _clean_by_lang(raw.get('by_lang'))
    if by_lang:
        snap['by_lang'] = by_lang
    scope = raw.get('source_scope')
    if isinstance(scope, dict):
        clean = {k: v for k, v in scope.items() if k in _LANGUAGE_NAMES and is_clean_string(v, 2048)}
        if clean:
            snap['source_scope'] = clean
    return snap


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
    return {
        'current_hash': digest if is_clean_string(digest, 64) else None,
        'current': _clean_snapshot(raw.get('current')),
        'previous': _clean_snapshot(raw.get('previous')),
    }


def _write_state(root: Path, state: Dict[str, Any]) -> None:
    """Write the history without following links; a refusal only means no history is kept this run."""
    try:
        write_via_file(root, (HISTORY_FILE,), json.dumps(state))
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


def fingerprint(data_file: Optional[str], js_cov_dir: Optional[Path] = None) -> str:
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
        'prev_scatter': prev.get('scatter_points') or [],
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
    }
    prev = state.get('previous')
    cur = state.get('current')
    if state.get('current_hash') != fingerprint_value:
        if cur:
            prev = cur
        state = {
            'current_hash': fingerprint_value,
            'current': snapshot,
            'previous': prev,
        }
        _write_state(root, state)
    elif not (cur and cur.get('scatter_points') and cur.get('file_durations')):
        state['current'] = snapshot
        _write_state(root, state)

    if not isinstance(prev, dict) or not prev:
        return _no_previous()
    return build_comparison(
        prev, cov_pct, kpis, flagged_count, file_durs, all_keys, covered_keys, by_lang, source_scope,
    )
