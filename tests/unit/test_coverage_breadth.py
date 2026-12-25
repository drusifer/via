"""Retained breadth bands are kept whole and exact, or not at all; the projection computes them per selection."""

import pytest

from via.commands import coverage_history as history
from via.commands.coverage_breadth import MAX_SAFE_COUNT, clean_breadth_bands
from via.commands.coverage_projection import Capture, symbol_selection


def _bands(count=1, duration=2, missing=0):
    bins = [[0, 0, 0] for _ in range(20)]
    bins[2] = [count, duration, missing]
    return bins


@pytest.mark.parametrize('row', [
    [True, 0, 0], [1.0, 0, 0], [-1, 0, 0], [MAX_SAFE_COUNT + 1, 0, 0],
    [1, -1, 0], [1, True, 0], [1, float('inf'), 0], [1, float('nan'), 0], [1, 10 ** 400, 0],
    [1, '</script>', 0], [1, 0, True], [1, 0, 2], [0, 1, 0], [1, 1, 1], [0, None, 0], [1, None, 1],
    [1, 0], [1, 0, 0, 0], {'count': 1},
])
def test_a_bad_bin_makes_the_whole_band_set_unavailable(row):
    bad = _bands()
    bad[10] = row

    assert clean_breadth_bands(bad) is None
    assert clean_breadth_bands(_bands()) == _bands()


@pytest.mark.parametrize('value', [None, [], 'bad', {'python': []}, _bands()[:-1], _bands() + [[0, 0, 0]]])
def test_missing_or_partial_bands_are_unavailable_not_zero(value):
    assert clean_breadth_bands(value) is None


def test_a_retained_selection_keeps_its_figures_but_drops_invalid_bands():
    bad = _bands()
    bad[3] = [1, -1, 0]
    selection = {'comparison': 'a' * 64, 'covered': 1, 'measured': 2, 'eligible': 2, 'availability': 'measured',
                 'percentage': 50, 'breadth': bad}
    cleaned = history._clean_projection({'version': 1, 'selections': {'symbols|all|all|captured': selection}})
    kept = cleaned['selections']['symbols|all|all|captured']

    assert 'breadth' not in kept
    assert (kept['covered'], kept['measured']) == (1, 2)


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
