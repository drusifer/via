"""Runner-independent projection of scoped targets, observations and metrics."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .coverage_inputs import SHARED_RUN
from .coverage_metrics import classify_test

VERSION = 1
DEFAULT_SELECTION = 'symbols|all|all|captured'
HISTORY_DETAIL_FIELDS = (('scatter',), ('files',), ('targets', 'covered_targets'))
_MAX_SNAPSHOT_DETAIL_BYTES = 600_000


@dataclass(frozen=True)
class Capture:
    """A collector's admitted state and eligible source inventory in this snapshot."""

    status: str
    languages: frozenset[str]
    scope: tuple[str, ...]
    targets: frozenset[int]
    threshold: float
    observed: frozenset[int] | None = None

    @property
    def measured_targets(self) -> frozenset[int]:
        if self.observed is not None:
            return self.targets & self.observed
        return self.targets if self.status == 'measured' else frozenset()


def _passing(case: dict) -> bool:
    return case.get('status') == 'pass' and not case.get('failed') and not case.get('skipped')


def _comparison_key(kind: str, selection: tuple[str, ...], policies: list) -> str:
    record = [VERSION, kind, selection, policies]
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _measurement(eligible: set[int], measured: set[int], covered: set[int], status: str) -> dict:
    if status in ('measured', 'partial'):
        availability = 'empty' if not eligible else status if measured else 'unavailable'
    else:
        availability = status
    return {
        'targets': sorted(eligible), 'measured_targets': sorted(measured), 'covered_targets': sorted(covered),
        'eligible': len(eligible), 'measured': len(measured), 'covered': len(covered),
        'percentage': round(100 * len(covered) / len(measured), 1) if measured else None,
        'availability': availability,
    }


def _duration(case: dict) -> float | None:
    value = case.get('dur')
    return value if type(value) in (float, int) and math.isfinite(value) and value >= 0 else None


def _peer(candidate: int, peers: list[int], sets: dict[int, set[int]], durations: dict[int, float]) -> tuple:
    targets = sets[candidate]
    duration = durations[candidate]
    closest = None
    score = (0, 0.0)
    for index in peers:
        if durations[index] >= duration:
            break
        same = len(targets & sets[index])
        if not same:
            continue
        rank = (same, same / (len(targets) + len(sets[index]) - same))
        if rank > score:
            closest, score = index, rank
    return closest, round(100.0 * score[0] / len(targets), 1), score[0] == len(targets)


def symbol_selection(
    cases: list[dict], targets: list[dict], capabilities: dict[str, Capture],
    *, runner: str = 'all', language: str = 'all', source: str = 'captured',
    source_targets: frozenset[int] | None = None,
) -> dict:
    """Derive every symbol metric from one selected inventory and admitted test sets."""
    captures = {key: value for key, value in capabilities.items()
                if runner in ('all', key) and (language == 'all' or language in value.languages)}
    allowed = {i for i, target in enumerate(targets) if language in ('all', target['language'])}
    if source_targets is not None:
        allowed.intersection_update(source_targets)
        captures = {key: cap for key, cap in captures.items() if cap.targets & allowed}
    cohort = [i for i, test in enumerate(cases) if test['runner'] in captures]
    declared = set().union(*(cap.targets for cap in captures.values())) & allowed
    eligible = declared if source == 'captured' else allowed
    # A language-filtered outcome cohort may have a declared-but-unavailable capture.
    measured = set().union(*(cap.measured_targets for cap in captures.values())) & eligible
    current = bool(measured) or any(cap.status == 'measured' for cap in captures.values())
    status = ('partial' if measured != eligible else 'measured') if current else next(
        (state for state in ('partial', 'stale', 'unavailable') if any(cap.status == state for cap in captures.values())),
        'unavailable',
    )
    scopes = {key: frozenset(cap.measured_targets & eligible) for key, cap in captures.items()
              if cap.status == 'measured' or cap.measured_targets}
    allowed_cases = {i for i in cohort if cases[i]['runner'] in scopes
                     and cases[i].get('coverage_status') == 'measured' and not cases[i].get('skipped')}
    sets = {i: set() for i in allowed_cases}
    for target in measured:
        for i in targets[target]['tests']:
            if i in sets and target in scopes[cases[i]['runner']]:
                sets[i].add(target)
    owners = Counter(target for covered in sets.values() for target in covered)
    group_owners = defaultdict(Counter)
    for i, covered in sets.items():
        group_owners[scopes[cases[i]['runner']]].update(covered)
    comparable = defaultdict(list)
    durations = {i: value for i in cohort if (value := _duration(cases[i])) is not None}
    for i in sorted(sets.keys() & durations.keys(), key=lambda index: (durations[index], cases[index]['test_id'])):
        if sets[i] and _passing(cases[i]):
            comparable[scopes[cases[i]['runner']]].append(i)
    file_count = len({targets[i]['path'] for i in measured})
    bands = [[0, 0.0, 0] for _ in range(20)]
    files = defaultdict(lambda: {'tests': 0, 'measured': 0, 'dur': 0.0, 'cover_sum': 0,
                                 'unique_sum': 0, 'zero': 0, 'flagged': 0, 'languages': set()})
    test_metrics, scatter = [], []
    totals, grouped = Counter(), 0
    for i in cohort:
        case = cases[i]
        capture = captures[case['runner']]
        duration = durations.get(i)
        has_duration = i in durations
        metrics = {'index': i, 'covered': None, 'unique': None, 'efficiency': None, 'overlap': None,
                   'peer': None, 'contained': False, 'breadth': None, 'flag': 'failed' if case.get('failed') else 'ok',
                   'coverage_status': capture.status if capture.status != 'measured' else case.get('coverage_status'),
                   'slow': has_duration and duration >= capture.threshold}
        if i in sets:
            hits = sets[i]
            count = len(hits)
            group = scopes[case['runner']]
            unique = sum(group_owners[group][target] == 1 for target in hits)
            efficiency = count / duration if has_duration and duration > 0 else None
            peer, overlap, contained = (None, 0.0, False)
            if hits and metrics['slow'] and _passing(case):
                peer, overlap, contained = _peer(i, comparable[group], sets, durations)
            flag = metrics['flag'] if case.get('failed') else classify_test(
                duration or 0, count, efficiency, unique, contained, overlap, bool(case.get('mocks_only')),
                capture.threshold, bool(case.get('smells')), bool(case.get('shared_fixture')),
            )
            metrics.update(covered=count, unique=unique,
                           efficiency=round(efficiency, 1) if efficiency is not None else None, overlap=overlap,
                           contained=contained, peer=peer, flag=flag, coverage_status='measured')
            if has_duration:
                scatter.append({'index': i, 'duration': duration, 'covered': count, 'flag': flag})
            if hits and _passing(case):
                breadth = 100 * math.sqrt(len(hits) / len(measured)
                                          * len({targets[target]['path'] for target in hits}) / file_count)
                metrics['breadth'] = round(breadth, 4)
                band = bands[min(19, math.floor(breadth / 5))]
                band[0] += 1
                band[1] += duration if has_duration else 0
                band[2] += not has_duration
        elif case.get('skipped'):
            metrics.update(flag='skipped', coverage_status='not-collected')
        test_metrics.append(metrics)
        if case['test_id'].endswith(f'::{SHARED_RUN}'):
            grouped += 1
            continue  # a shared-run row is not a test: it joins no file row or total
        file = files[case['file']]
        if case.get('lang'):
            file['languages'].add(case['lang'])
        file['tests'] += 1
        file['dur'] += duration if has_duration else 0
        file['flagged'] += metrics['flag'] not in ('ok', 'skipped')
        if metrics['covered'] is not None:
            file['measured'] += 1
            file['cover_sum'] += metrics['covered']
            file['unique_sum'] += metrics['unique']
            file['zero'] += metrics['covered'] == 0
        totals['duration'] += duration if has_duration else 0
        totals['flagged'] += metrics['flag'] not in ('ok', 'skipped')
        totals['slow'] += metrics['slow']
    policy = [(key, value.status, value.scope, value.threshold) for key, value in sorted(captures.items())]
    return {
        **_measurement(eligible, measured, set(owners), status),
        'key': _comparison_key('symbols', (runner, language, source), policy),
        'scopes': [{'runner': key, 'status': cap.status, 'roots': list(cap.scope), 'threshold': cap.threshold}
                   for key, cap in captures.items()],
        'tests': test_metrics, 'scatter': scatter, 'breadth': bands,
        'files': sorted(({'path': path, **row, 'dur': round(row['dur'], 4), 'languages': sorted(row['languages'])}
                         for path, row in files.items()),
                        key=lambda row: (-row['dur'], row['path'])),
        'totals': {'tests': len(cohort) - grouped, 'duration': round(totals['duration'], 4), 'measured_tests': len(sets),
                   'flagged': totals['flagged'], 'slow': totals['slow']},
    }


def build_projection(cases: list[dict], targets: list[dict], captures: dict[str, Capture],
                     sources: dict[str, tuple[str, frozenset[int] | None]]) -> dict:
    languages = sorted({target['language'] for target in targets}.union(*(cap.languages for cap in captures.values())))
    scope = {runner: cap.measured_targets for runner, cap in captures.items()}
    targets = [{**target, 'tests': [i for i in target['tests'] if cases[i]['coverage_status'] == 'measured'
                                   and index in scope.get(cases[i]['runner'], ())]}
               for index, target in enumerate(targets)]
    choices = {}
    for runner in ('all', *captures):
        for language in ('all', *languages):
            for source, (_, source_targets) in sources.items():
                choices[f'symbols|{runner}|{language}|{source}'] = symbol_selection(
                    cases, targets, captures, runner=runner, language=language, source=source,
                    source_targets=source_targets,
                )
    return {'version': VERSION, 'targets': {'symbols': targets}, 'selections': choices,
            'runners': list(captures), 'languages': languages,
            'sources': [{'id': key, 'label': label} for key, (label, _) in sources.items()]}


@dataclass(frozen=True)
class AssertionPolicy:
    credited: str
    blocked: frozenset[str] = frozenset()

    def qualifies(self, observed: list[dict]) -> bool:
        statuses = {item['status'] for item in observed}
        return self.credited in statuses and not self.blocked.intersection(statuses)


def add_assertion_facets(projection: dict, cases: list[dict], kind: str, sources: list[dict],
                         policy: AssertionPolicy) -> None:
    """Project an authored inventory through its assertion policy using shared identities."""
    if not sources:
        return
    case_index = {(test['runner'], test['test_id']): i for i, test in enumerate(cases)}
    options = projection.setdefault('facets', {})
    options[kind] = [{'id': source['id'], 'label': source['label']} for source in sources]
    targets = projection['targets'].setdefault(kind, [])
    for source in sources:
        by_key = {}
        for item in source['targets']:
            by_key[item['key']] = len(targets)
            targets.append({**item, 'kind': kind, 'tests': []})
        selected = set(by_key.values())
        evidence = [{**entry, 'index': case_index.get((entry['runner'], entry.get('test_id'))),
                     'target': by_key.get(entry['target'])} for entry in source['evidence']]
        for runner in ('all', *projection['runners']):
            chosen = [entry for entry in evidence if runner in ('all', entry['runner'])]
            grouped = defaultdict(list)
            for entry in chosen:
                grouped[entry['target']].append(entry)
            covered = {index for index in selected if policy.qualifies(grouped[index])}
            applicable = source['all_runners_available'] if runner == 'all' else runner in source['available_runners']
            applicable = applicable or source.get('available') and not selected
            status = 'measured' if source['available'] and applicable else 'unavailable'
            measured = selected if status == 'measured' else set()
            indices = [i for i, case in enumerate(cases) if runner in ('all', case['runner'])]
            selection = (runner, 'all', source['id'])
            projection['selections']['|'.join((kind, *selection))] = {
                **_measurement(selected, measured, covered if measured else set(), status),
                'key': _comparison_key(kind, selection, [source['id'], policy.credited, sorted(policy.blocked)]),
                'scopes': [{'runner': runner, 'roots': [source['label']], 'status': status}],
                'tests': [{'index': i, 'flag': 'failed' if cases[i]['status'] in ('fail', 'error') else 'ok'}
                          for i in indices],
                'totals': {'tests': len(indices), 'duration': round(sum(_duration(cases[i]) or 0 for i in indices), 4)},
                'evidence': chosen,
            }


def projection_snapshot(projection: dict, cases: list[dict]) -> dict:
    """Retain scoped summary values and complete graph details within the history budget."""
    measured = {}
    remaining = _MAX_SNAPSHOT_DETAIL_BYTES
    ordered = sorted(projection['selections'].items(), key=lambda row: (
        row[0] != DEFAULT_SELECTION, not row[0].endswith('|captured'), row[0],
    ))
    for name, selection in ordered:
        kind = name.split('|', 1)[0]
        snapshot = {key: selection[key] for key in ('key', 'availability', 'eligible', 'measured',
                                                  'covered', 'percentage', 'totals', 'scopes')}
        if kind == 'symbols':
            snapshot['breadth'] = selection['breadth']
            detail = {
                'scatter': [[json.dumps([cases[r['index']]['runner'], cases[r['index']]['test_id']],
                                         ensure_ascii=False, separators=(',', ':')),
                             r['duration'], r['covered'], r['flag']] for r in selection['scatter']],
                'files': {row['path']: row['dur'] for row in selection['files']},
            }
            if len(selection['targets']) <= 10_000:
                targets = projection['targets'][kind]
                detail['targets'] = [targets[i]['key'] for i in selection['measured_targets']]
                detail['covered_targets'] = [targets[i]['key'] for i in selection['covered_targets']]
            for fields in HISTORY_DETAIL_FIELDS:
                group = {field: detail[field] for field in fields if field in detail}
                if len(group) != len(fields):
                    continue
                size = len(json.dumps(group, separators=(',', ':')).encode('utf-8'))
                if size <= remaining:
                    snapshot.update(group)
                    remaining -= size
        measured[name] = snapshot
    return {'version': VERSION, 'selections': measured}


def compact_projection(projection: dict) -> None:
    """Write repeated metric rows as positional columns without repeating case data."""
    columns = ['index', 'covered', 'unique', 'efficiency', 'overlap', 'peer', 'contained', 'breadth',
               'flag', 'coverage_status', 'slow']
    projection['test_columns'] = columns
    pool = []
    cohort_keys = {}
    for view in projection['selections'].values():
        rows = [[row.get(key) for key in columns] for row in view.pop('tests')]
        key = json.dumps(rows, separators=(',', ':'))
        if key not in cohort_keys:
            cohort_keys[key] = len(pool)
            pool.append(rows)
        view['test_metrics'] = cohort_keys[key]
        view.pop('scatter', None)
    projection['test_metrics'] = pool
