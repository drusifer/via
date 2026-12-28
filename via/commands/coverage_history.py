"""Run history for the test-quality report.

TLDR:
    Keeps `coverage-history.json` at the project root, checked in so every clone compares the same runs: the
    fingerprint of the latest capture and up to `MAX_RETAINED_RUNS` runs, each a recorded date plus the report's
    projection snapshot. A new capture appends a run; rendering the same capture again leaves history as it is.
    The checked-in `coverage-baseline.json` is read, never written, and a refresh candidate is published under
    `.via/` after a report succeeds.
    The fingerprint covers `.coverage`, the JavaScript capture files and the Playwright result digest.
    Everything read from the history or the baseline is untrusted, so each field is validated before it is embedded.
"""

import hashlib
import json
import math
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from via.commands.coverage_breadth import clean_breadth_bands
from via.core.safe_write import UnsafePathError, write_root_file, write_via_file
from via.core.untrusted_json import UntrustedJsonError, is_clean_string, load_untrusted_json

HISTORY_FILE = 'coverage-history.json'  # checked in next to coverage-baseline.json, so every clone compares the same runs
BASELINE_FILE = 'coverage-baseline.json'
BASELINE_CANDIDATE_FILE = 'coverage_baseline_candidate.json'
MAX_HISTORY_BYTES = 16 * 1024 * 1024
MAX_BASELINE_BYTES = 2 * 1024 * 1024 + 128 * 1024
MAX_HISTORY_ITEMS = 200_000
MAX_RETAINED_RUNS = 20
MAX_SCATTER_POINTS_PER_RUN = 10_000
_MAX_FINGERPRINT_FILE = 16 * 1024 * 1024
_WORKER_FILE = re.compile(r'[0-9]+-[0-9a-f]+\.json')
_RECORDED_DATE = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z')
_FLAGS = frozenset({
    'failed', 'slow-zero', 'slow-low', 'slow-overlap', 'slow-0uniq', 'mocks-only', 'smelly-assert', 'ok', 'skipped',
})


def _is_number(value: Any) -> bool:
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def _valid_metric(value: Any, rate: bool = False) -> bool:
    return _is_number(value) and value >= 0 and (not rate or value <= 100)


def _clean_scatter(value: Any) -> Optional[List[List[Any]]]:
    """Every point of a small set, each a well-formed `[test_id, dur, cov, flag]`; otherwise none of them."""
    if not isinstance(value, list) or len(value) > MAX_SCATTER_POINTS_PER_RUN:
        return None
    points = [
        item for item in value[:MAX_HISTORY_ITEMS]
        if isinstance(item, list) and len(item) == 4 and is_clean_string(item[0], 1024)
        and _valid_metric(item[1]) and _valid_metric(item[2]) and isinstance(item[3], str) and item[3] in _FLAGS
    ]
    return points if len(points) == len(value) else None


def _clean_projection(raw: Any) -> dict:
    """Validate a projection snapshot field by field; an invalid selection is dropped, never converted."""
    if not isinstance(raw, dict) or raw.get('version') != 1 or not isinstance(raw.get('selections'), dict):
        return {}
    selections = {}
    for name, row in list(raw['selections'].items())[:128]:
        if not is_clean_string(name, 1024) or not isinstance(row, dict):
            continue
        comparison = row.get('comparison')
        counts = [row.get(k) for k in ('covered', 'measured', 'eligible')]
        if (not isinstance(comparison, str) or len(comparison) != 64 or any(c not in '0123456789abcdef' for c in comparison)
                or any(type(v) is not int for v in counts) or not 0 <= counts[0] <= counts[1] <= counts[2]):
            continue
        state = row.get('availability')
        if state not in ('measured', 'unavailable', 'partial', 'stale', 'empty'):
            continue
        percentage = row.get('percentage')
        item = {'comparison': comparison, 'covered': counts[0], 'measured': counts[1], 'eligible': counts[2],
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
        if (points := _clean_scatter(row.get('scatter'))) is not None:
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


def _recorded_date(recorded: Any) -> Optional[str]:
    try:
        if not isinstance(recorded, str) or not _RECORDED_DATE.fullmatch(recorded):
            raise ValueError
        datetime.fromisoformat(recorded[:-1] + '+00:00')
    except ValueError:
        return None
    return recorded


def _clean_run(raw: Any) -> Optional[Dict[str, Any]]:
    """A retained run: its recorded date and projection. A run without a valid projection carries nothing to compare."""
    if not isinstance(raw, dict) or not (projection := _clean_projection(raw.get('projection'))):
        return None
    return {'recorded_at': _recorded_date(raw.get('recorded_at')), 'projection': projection}


def read_state(root: Path) -> Dict[str, Any]:
    """The history file as `{current_hash, runs}`; anything unreadable or malformed is "no history".

    The file is untrusted (a repository ships it): no symlink is followed, the size is capped and every
    field is validated.
    """
    try:
        raw = load_untrusted_json(root / HISTORY_FILE, MAX_HISTORY_BYTES)
    except (UntrustedJsonError, OSError, ValueError, RecursionError):
        return {'current_hash': None, 'runs': []}
    if not isinstance(raw, dict) or not isinstance(raw.get('runs'), list):
        return {'current_hash': None, 'runs': []}
    digest = raw.get('current_hash')
    return {
        'current_hash': digest if is_clean_string(digest, 64) else None,
        'runs': [run for item in raw['runs'][-MAX_RETAINED_RUNS:] if (run := _clean_run(item)) is not None],
    }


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
    """True for the files the report keeps for itself: the baseline, the history and the refresh candidate."""
    return (is_baseline_output(root, output) or _paths_alias(output, root / HISTORY_FILE)
            or _paths_alias(output, root / '.via' / BASELINE_CANDIDATE_FILE))


def read_baseline(root: Path) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """The optional checked-in reference run and a notice when the file exists but cannot be used.

    Never written or repaired. A missing file is no baseline and no notice.
    """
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
        run = _clean_run(raw.get('snapshot'))
        if run is None:
            raise ValueError('invalid run')
        return run, None
    except (UntrustedJsonError, OSError, ValueError, RecursionError):
        return None, 'Checked-in baseline unavailable: invalid, unsafe or unsupported version; using rolling history.'


def write_baseline_candidate(root: Path, run: Dict[str, Any]) -> bool:
    """Publish a runtime refresh candidate after successful HTML generation; never advance the reference."""
    clean = _clean_run(run)
    if clean is None or is_baseline_output(root, root / '.via' / BASELINE_CANDIDATE_FILE):
        return False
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
        encoded = json.dumps(state, separators=(',', ':'))
        if len(encoded.encode('utf-8')) > MAX_HISTORY_BYTES:
            return  # Keep any existing readable history rather than writing a file the next run refuses.
        write_root_file(root, HISTORY_FILE, encoded)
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
    """16 hex characters over `.coverage` bytes, the JavaScript capture bytes and the Playwright digest."""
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


def update_history(root: Path, fingerprint_value: str, projection: Dict[str, Any]) -> Dict[str, Any]:
    """Record this capture and return what the report embeds: the retained `runs` (latest last) and the baseline.

    A new fingerprint appends a dated run. Rendering the same capture again changes nothing, so history never gains
    a second run for one capture and a later partial view cannot degrade the run recorded for it.
    """
    state = read_state(root)
    runs = state['runs']
    latest = _clean_run({'recorded_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                         'projection': projection})
    if latest is not None and not (state['current_hash'] == fingerprint_value and runs):
        runs = [*runs, latest][-MAX_RETAINED_RUNS:]
        _write_state(root, {'current_hash': fingerprint_value, 'runs': runs})
    result: Dict[str, Any] = {'history': {'runs': runs}}
    baseline, notice = read_baseline(root)
    if baseline is not None:
        result['baseline'] = {'snapshot': baseline}
    if notice:
        result['baseline_notice'] = notice
    return result
