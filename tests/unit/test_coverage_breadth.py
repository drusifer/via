"""Compact bands preserve the report's breadth formula and bounded history contract."""

import base64
import copy
import hashlib
import json
import re

import pytest

from tests.unit.test_coverage_history_mixed import _legacy_snapshot, _run, _seed
from via.commands import coverage_history as history
from via.commands.coverage_breadth import MAX_SAFE_COUNT, build_breadth_by_lang, clean_breadth_by_lang
from via.commands.coverage_report import render_test_quality_html


def _bands(count=1, duration=2, missing=0):
    bins = [[0, 0, 0] for _ in range(20)]
    bins[2] = [count, duration, missing]
    return bins


def _scenario():
    tests, symbols = [], []
    for lang in ('python', 'javascript'):
        offset = len(tests)
        tests.extend({
            'test_id': name, 'lang': lang, 'status': 'pass', 'flag': 'ok', 'dur': duration,
        } for name, duration in [('z narrow', 4), ('a narrow', 8), ('middle', 0.5), ('broad', 0.1)])
        rows = [[f'src/{i // 10}.py:f{i}', 'function', [], lang] for i in range(30)]
        for index, covered in enumerate(([0], [0], [0, 1, 10, 11], [0, 1, 2, 3, 10, 11, 12, 13, 20, 21, 22, 23])):
            for symbol in covered:
                rows[symbol][2].append(offset + index)
        rows[0][2].extend([offset, offset, -1, 0.5, '0', 999, offset + 4])
        symbols.extend(rows + [copy.deepcopy(rows[0])])
    return tests, symbols, [{'id': lang, 'ran': True, 'status': 'ran'} for lang in ('python', 'javascript')]


def test_aggregates_match_the_javascript_fixture_formula_and_language_isolation():
    tests, symbols, languages = _scenario()
    # A failed observation of an already covered symbol is not another ranked test.
    tests.append({'test_id': 'failed', 'lang': 'python', 'status': 'fail', 'failed': True, 'dur': 100})
    symbols[0][2].append(len(tests) - 1)
    original = copy.deepcopy((tests, symbols, languages))
    result = build_breadth_by_lang(tests, symbols, languages)
    expected = [[0, 0, 0] for _ in range(20)]
    expected[2], expected[5], expected[12] = [2, 12, 0], [1, 0.5, 0], [1, 0.1, 0]
    assert result == {'python': expected, 'javascript': expected}
    assert (tests, symbols, languages) == original


def test_full_inventory_and_exact_normalized_bookkeeping_path_determine_the_band():
    tests = [{'test_id': 'test', 'status': 'pass', 'dur': 2}]
    symbols = [
        ['./via\\pytest_plugin.py:hook', 'function', [0]],
        ['vendor/via/pytest_plugin.py:real', 'function', [0]],
        ['src/other.py:uncovered', 'class', []],
        ['src/ignored.py:value', 'global', [0]],
    ]
    result = build_breadth_by_lang(tests, symbols, [{'id': 'python', 'ran': True}])
    expected = [[0, 0, 0] for _ in range(20)]
    expected[10] = [1, 2, 0]  # 100 * sqrt((1/2 symbols) * (1/2 files)) == 50.
    assert result == {'python': expected}


def test_stale_language_is_unavailable_and_measured_no_links_is_twenty_zero_bands():
    tests, symbols, languages = _scenario()
    languages[1].update(ran=False, status='stale')
    assert set(build_breadth_by_lang(tests, symbols, languages)) == {'python'}
    assert build_breadth_by_lang(tests, [], languages) == {'python': [[0, 0, 0] for _ in range(20)]}
    assert build_breadth_by_lang(tests, symbols, []) == {}


def test_missing_zero_and_overflow_durations_preserve_all_ranked_members():
    durations = [0, None, -1, True, float('nan'), float('inf'), 1, 1e308, 1e308]
    tests = [{'test_id': f't{i}', 'status': 'pass', 'dur': value} for i, value in enumerate(durations)]
    result = build_breadth_by_lang(tests, [['src/app.py:f', 'function', list(range(len(tests)))]], [{'id': 'python', 'ran': True}])
    assert result['python'][19] == [9, None, 5]
    assert sum(row[0] for row in result['python']) == 9
    assert json.loads(json.dumps(result, allow_nan=False)) == result


@pytest.mark.parametrize('row', [
    [True, 0, 0], [1.0, 0, 0], [-1, 0, 0], [MAX_SAFE_COUNT + 1, 0, 0],
    [1, -1, 0], [1, True, 0], [1, float('inf'), 0], [1, float('nan'), 0], [1, 10 ** 400, 0],
    [1, '</script>', 0], [1, 0, True], [1, 0, 2], [0, 1, 0], [1, 1, 1], [0, None, 0], [1, None, 1],
    [1, 0], [1, 0, 0, 0], {'count': 1},
])
def test_a_bad_bin_drops_its_whole_language_in_snapshots_summaries_and_candidates(tmp_path, row):
    good, bad = _bands(), _bands()
    bad[10] = row
    value = {'python': good, 'javascript': bad, 'constructor': good}
    expected = {'python': good}
    assert clean_breadth_by_lang(value) == expected
    raw = {**_legacy_snapshot(), 'breadth_by_lang': value}
    assert history._clean_snapshot(raw)['breadth_by_lang'] == expected
    assert history._clean_summary(raw)['breadth_by_lang'] == expected
    assert history.write_baseline_candidate(tmp_path, raw)
    candidate = json.loads((tmp_path / '.via' / history.BASELINE_CANDIDATE_FILE).read_text())
    assert candidate['snapshot']['breadth_by_lang'] == expected


@pytest.mark.parametrize('value', [None, [], 'bad', {'python': []}, {'python': _bands()[:-1]}, {'python': _bands() + [[0, 0, 0]]}])
def test_missing_or_partial_bands_are_unavailable_not_zero(value):
    assert clean_breadth_by_lang(value) == {}


def test_same_capture_enrichment_does_not_rotate_or_redate_and_survives_next_run(tmp_path):
    first = _run(tmp_path, 'same')
    assert 'breadth_by_lang' not in first['_baseline_candidate']
    original = history.read_state(tmp_path)
    breadth = {'python': _bands()}
    refreshed = _run(tmp_path, 'same', breadth=breadth)
    state = history.read_state(tmp_path)
    assert state['current_hash'] == original['current_hash'] == 'same'
    assert state['previous'] is None
    assert len(state['runs']) == 1
    assert state['runs'][0]['recorded_at'] == original['runs'][0]['recorded_at']
    assert state['current']['breadth_by_lang'] == state['runs'][0]['breadth_by_lang'] == breadth
    assert refreshed['_baseline_candidate']['breadth_by_lang'] == breadth
    _run(tmp_path, 'same', breadth=breadth)
    assert history.read_state(tmp_path) == state
    next_run = _run(tmp_path, 'next', breadth={'python': _bands(2, 4)})
    assert next_run['comparison']['prev_breadth_by_lang'] == breadth
    assert next_run['history']['runs'][0]['breadth_by_lang'] == breadth


def test_old_runs_remain_unavailable_and_reference_is_read_only_through_csp(tmp_path):
    _seed(tmp_path, _legacy_snapshot())
    breadth = {'python': _bands(2, 3, 1)}
    reference = tmp_path / history.BASELINE_FILE
    original = json.dumps({'version': 1, 'snapshot': {**_legacy_snapshot(), 'breadth_by_lang': breadth}}).encode()
    reference.write_bytes(original)
    result = _run(tmp_path, breadth=breadth)
    assert result['comparison']['prev_breadth_by_lang'] == {}
    assert 'breadth_by_lang' not in result['history']['runs'][0]
    assert result['baseline']['snapshot']['breadth_by_lang'] == breadth
    assert result['baseline']['current']['breadth_by_lang'] == breadth
    assert history.write_baseline_candidate(tmp_path, result['_baseline_candidate'])
    assert reference.read_bytes() == original
    page = render_test_quality_html({'breadth_by_lang': breadth, 'coverage': result})
    script = re.search(r'<script>(.*?)</script>', page, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert "'sha256-" + digest + "'" in page
    embedded = json.JSONDecoder().raw_decode(script.split('const DATA = ', 1)[1])[0]
    assert embedded['breadth_by_lang'] == embedded['coverage']['baseline']['snapshot']['breadth_by_lang'] == breadth
from via.commands.coverage_projection import Capture, symbol_selection


def test_source_projection_dispatched_by_capabilities_for_arbitrary_multilingual_runner():
    targets = [{'path': 'source/a', 'language': 'alpha', 'tests': [0, 1, 2]},
               {'path': 'source/b', 'language': 'beta', 'tests': [0, 1]}]
    cases = [
        {'runner': runner, 'file': f'tests/{index}', 'test_id': str(index), 'dur': duration,
         'status': 'pass', 'coverage_status': 'measured'}
        for index, (runner, duration) in enumerate((('one', 2.0), ('two', 1.0), ('two', None)))
    ]
    capture = Capture('measured', frozenset({'alpha', 'beta'}), ('source',), frozenset({0, 1}), 0.5)
    full = symbol_selection(cases, targets, {'one': capture, 'two': capture})
    alpha = symbol_selection(cases, targets, {'one': capture, 'two': capture}, language='alpha')
    assert (full['covered'], full['eligible'], full['tests'][0]['peer']) == (2, 2, 1)
    assert full['tests'][0]['contained'] and full['tests'][0]['overlap'] == 100
    assert full['tests'][0]['efficiency'] == 1
    assert len(full['scatter']) == 2
    assert (alpha['covered'], alpha['eligible'], alpha['tests'][0]['efficiency']) == (1, 1, 0.5)
    assert alpha['tests'][0]['peer'] == 1 and sum(row[0] for row in alpha['breadth']) == 3
