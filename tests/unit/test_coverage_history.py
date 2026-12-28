"""Run history and the checked-in baseline: what is retained, how it is validated, and what is never overwritten."""

import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from tests.unit.test_coverage_report_unified import _write_python
from tests.unit.test_coverage_report_unified import root  # noqa: F401  (fixture)
from via.commands import coverage_history as hist
from via.commands.coverage_projection import projection_snapshot
from via.commands.coverage_report import generate_coverage_report

NAME = 'symbols|all|all|captured'


def _projection(key='a' * 64, covered=1, **over):
    selection = {
        'comparison': key, 'availability': 'measured', 'covered': covered, 'measured': 2, 'eligible': 2, 'percentage': 50,
        'totals': {'tests': 2, 'duration': 1.5, 'flagged': 0},
        'scopes': [{'runner': 'pytest', 'status': 'measured', 'roots': ['app']}],
        'scatter': [['["pytest","t.py::a"]', 1.0, 1, 'ok']], **over,
    }
    return {'version': 1, 'selections': {NAME: selection}}


def _history_file(root):
    return root / hist.HISTORY_FILE


def _pin(path, run=None, version=1):
    run = {'recorded_at': None, 'projection': _projection(covered=2)} if run is None else run
    content = json.dumps({'version': version, 'snapshot': run})
    (path / hist.BASELINE_FILE).write_text(content)
    return content.encode()


# --- retained runs -------------------------------------------------------------------------------------

def test_a_new_capture_appends_a_dated_run_and_the_same_capture_changes_nothing(tmp_path):
    first = hist.update_history(tmp_path, 'one', _projection(covered=1))['history']['runs']
    again = hist.update_history(tmp_path, 'one', _projection(covered=2))['history']['runs']
    second = hist.update_history(tmp_path, 'two', _projection(covered=2))['history']['runs']

    assert len(first) == len(again) == 1 and len(second) == 2
    assert first[0]['recorded_at']
    assert again == first  # the run recorded for a capture is never rewritten or re-dated
    assert second[0] == first[0]
    assert hist.read_state(tmp_path)['current_hash'] == 'two'


def test_history_keeps_only_the_latest_twenty_runs(tmp_path):
    for i in range(hist.MAX_RETAINED_RUNS + 5):
        runs = hist.update_history(tmp_path, f'capture-{i}', _projection(key=f'{i:064x}'))['history']['runs']

    assert len(runs) == hist.MAX_RETAINED_RUNS
    assert runs[-1]['projection']['selections'][NAME]['comparison'] == f'{hist.MAX_RETAINED_RUNS + 4:064x}'


def test_a_run_without_a_valid_projection_is_dropped_not_converted(tmp_path):
    _history_file(tmp_path).write_text(json.dumps({'current_hash': 'x', 'runs': [
        {'recorded_at': '2026-01-01T00:00:00Z', 'total_dur': 4.0},
        {'recorded_at': '2026-01-02T00:00:00Z', 'projection': _projection()},
        'not a run', None,
    ]}))

    runs = hist.read_state(tmp_path)['runs']

    assert [run['recorded_at'] for run in runs] == ['2026-01-02T00:00:00Z']


@pytest.mark.parametrize('text', ['{not json', '[1,2]', 'NaN', '{"runs": "x"}', '{"runs": [{"projection": NaN}]}', '[' * 5000, ''])
def test_unparseable_history_is_no_history_and_a_fresh_one_is_written(tmp_path, text):
    _history_file(tmp_path).write_text(text)

    runs = hist.update_history(tmp_path, 'new', _projection())['history']['runs']

    assert len(runs) == 1
    assert len(json.loads(_history_file(tmp_path).read_text())['runs']) == 1


def test_a_symlinked_history_file_is_neither_read_nor_overwritten(tmp_path):
    victim = tmp_path / 'victim.json'
    victim.write_text(json.dumps({'current_hash': 'x', 'runs': [{'recorded_at': None, 'projection': _projection()}]}))
    _history_file(tmp_path).symlink_to(victim)
    before = victim.read_text()

    runs = hist.update_history(tmp_path, 'new', _projection())['history']['runs']

    assert len(runs) == 1  # not followed on read
    assert victim.read_text() == before  # not followed on write
    assert _history_file(tmp_path).is_symlink()


def test_an_oversized_history_file_is_not_read(tmp_path):
    with open(_history_file(tmp_path), 'wb') as handle:
        handle.write(b'{"current_hash": "x", "pad": "' + b'a' * (hist.MAX_HISTORY_BYTES + 10) + b'"}')

    assert hist.read_state(tmp_path) == {'current_hash': None, 'runs': []}


def test_the_history_is_a_checked_in_file_at_the_project_root_and_never_touches_dot_via(tmp_path):
    hist.update_history(tmp_path, 'h1', _projection())

    assert _history_file(tmp_path) == tmp_path / 'coverage-history.json'
    assert oct(_history_file(tmp_path).stat().st_mode & 0o777) == '0o644'  # an ordinary tracked file, not 0600
    assert len(hist.read_state(tmp_path)['runs']) == 1
    assert not (tmp_path / '.via').exists()  # nothing was written under .via/


def test_reading_never_looks_in_dot_via(tmp_path):
    (tmp_path / '.via').mkdir()
    (tmp_path / '.via' / 'coverage_history.json').write_text(json.dumps(
        {'current_hash': 'old', 'runs': [{'recorded_at': None, 'projection': _projection()}]}))

    assert hist.read_state(tmp_path) == {'current_hash': None, 'runs': []}


def test_the_history_file_is_reserved_so_a_report_cannot_overwrite_it(tmp_path, capsys):
    hist.update_history(tmp_path, 'h1', _projection())
    before = _history_file(tmp_path).read_bytes()

    assert hist.is_reserved_output(tmp_path, tmp_path / 'coverage-history.json')
    assert generate_coverage_report(str(tmp_path), str(tmp_path / 'coverage-history.json')) != 0
    assert 'reserved' in capsys.readouterr().err
    assert _history_file(tmp_path).read_bytes() == before


def test_a_write_never_replaces_readable_history_with_an_oversized_file(tmp_path, monkeypatch):
    hist.update_history(tmp_path, 'small', _projection())
    before = _history_file(tmp_path).read_text()
    monkeypatch.setattr(hist, 'MAX_HISTORY_BYTES', len(before) + 10)

    hist.update_history(tmp_path, 'bigger', _projection(key='b' * 64))

    assert _history_file(tmp_path).read_text() == before


# --- validation of what is embedded ---------------------------------------------------------------------

@pytest.mark.parametrize('flag', ['constructor', '__proto__', 'toString', '', None, 5])
def test_a_scatter_with_an_unknown_flag_is_dropped_whole_never_partly_plotted(flag):
    scatter = [['["pytest","t.py::a"]', 1.0, 1, flag], ['["pytest","t.py::b"]', 1.0, 1, 'slow-low']]

    kept = hist._clean_projection(_projection(scatter=scatter))['selections'][NAME]

    assert 'scatter' not in kept
    assert kept['covered'] == 1


def test_projection_history_rejects_inconsistent_target_graph_but_keeps_counts():
    row = {'comparison': 'a' * 64, 'availability': 'measured', 'covered': 1, 'measured': 2, 'eligible': 2,
           'percentage': 50, 'targets': ['a', 'b'], 'covered_targets': ['a']}
    cases = [row, {**row, 'targets': ['a', 'a']}, {**row, 'covered_targets': ['elsewhere']},
             {**row, 'covered_targets': []}, {**row, 'targets': None}]
    validated = [hist._clean_projection({'version': 1, 'selections': {NAME: candidate}})['selections'][NAME]
                 for candidate in cases]

    assert [(v['covered'], v['measured'], v['percentage']) for v in validated] == [(1, 2, 50)] * len(cases)
    assert [('targets' in v, 'covered_targets' in v) for v in validated] == [(True, True)] + [(False, False)] * (len(cases) - 1)


def test_projection_retains_native_size_default_comparison():
    cases = [{'runner': 'pytest', 'test_id': f'tests/unit/test_quality.py::test_capture[{i:04d}-{"parameter-" * 5}]'}
             for i in range(3369)]
    targets = [{'key': f'src/report.py:method_{i}_{"parameter_" * 10}'} for i in range(1357)]
    selection = {
        'comparison': 'a' * 64, 'availability': 'measured', 'eligible': len(targets), 'measured': len(targets),
        'covered': 1260, 'percentage': 92.9, 'totals': {}, 'scopes': [], 'breadth': [],
        'targets': list(range(len(targets))), 'measured_targets': list(range(len(targets))),
        'covered_targets': list(range(1260)),
        'scatter': [{'index': i, 'duration': 0.012345, 'covered': 12, 'flag': 'ok'} for i in range(len(cases))],
        'files': [{'path': f'tests/unit/test_quality_{i}.py', 'dur': 1.25} for i in range(245)],
    }

    snapshot = projection_snapshot({'selections': {NAME: selection}, 'targets': {'symbols': targets}}, cases)
    kept = hist._clean_projection(snapshot)['selections'][NAME]

    assert len(kept['scatter']) == 3369
    assert len(kept['files']) == 245
    assert ('targets' in kept) == ('covered_targets' in kept)


# --- fingerprint -----------------------------------------------------------------------------------------

def test_without_javascript_files_the_fingerprint_hashes_the_coverage_data(tmp_path):
    data = tmp_path / '.coverage'
    data.write_bytes(b'coverage-bytes')

    assert hist.fingerprint(str(data), tmp_path / 'missing') == hashlib.sha256(b'coverage-bytes').hexdigest()[:16]
    assert hist.fingerprint(str(data)) == hist.fingerprint(str(data), tmp_path)


def test_a_javascript_only_change_rotates_the_fingerprint(tmp_path):
    data = tmp_path / '.coverage'
    data.write_bytes(b'c')
    cov = tmp_path / 'cov'
    cov.mkdir()
    base = hist.fingerprint(str(data), cov)
    (cov / '100-aa.json').write_text('{}')
    with_js = hist.fingerprint(str(data), cov)
    (cov / '100-aa.json').write_text('{"x": 1}')
    changed = hist.fingerprint(str(data), cov)

    assert len({base, with_js, changed}) == 3
    assert hist.fingerprint(None, cov) not in {base, with_js, changed}  # a javascript-only run still fingerprints


def test_only_regular_worker_files_count_toward_the_fingerprint(tmp_path):
    cov = tmp_path / 'cov'
    cov.mkdir()
    (cov / '100-aa.json').write_text('{}')
    base = hist.fingerprint(None, cov)
    (cov / 'notes.json').write_text('zzz')
    (cov / '101-bb.json.tmp').write_text('zzz')
    (cov / 'elsewhere').write_text('zzz')
    (cov / '102-cc.json').symlink_to(cov / 'elsewhere')

    assert hist.fingerprint(None, cov) == base


# --- checked-in baseline ---------------------------------------------------------------------------------

def test_the_reference_is_embedded_separately_from_rolling_runs_and_never_advanced(tmp_path):
    original = _pin(tmp_path)
    first = hist.update_history(tmp_path, 'first', _projection(covered=1))
    second = hist.update_history(tmp_path, 'second', _projection(covered=1))

    assert first['baseline']['snapshot']['projection']['selections'][NAME]['covered'] == 2
    assert len(first['history']['runs']) == 1 and len(second['history']['runs']) == 2
    assert (tmp_path / hist.BASELINE_FILE).read_bytes() == original


@pytest.mark.parametrize('content', [
    'not json', '{"version":2,"snapshot":{}}', '{"version":true,"snapshot":{}}', '{"version":1,"snapshot":{}}',
])
def test_an_invalid_reference_is_untouched_and_reports_a_clear_rolling_fallback(tmp_path, content):
    reference = tmp_path / hist.BASELINE_FILE
    reference.write_text(content)

    result = hist.update_history(tmp_path, 'x', _projection())

    assert 'baseline' not in result
    assert 'Checked-in baseline unavailable' in result['baseline_notice']
    assert reference.read_text() == content


def test_an_absent_reference_is_no_baseline_and_no_notice(tmp_path):
    result = hist.update_history(tmp_path, 'x', _projection())

    assert 'baseline' not in result and 'baseline_notice' not in result


@pytest.mark.parametrize('pinned', [True, False])
def test_a_successful_report_writes_the_latest_run_as_the_candidate_without_touching_the_reference(root, pinned):  # noqa: F811
    data = _write_python(root)
    original = _pin(root) if pinned else None
    output = root / 'report.html'

    assert generate_coverage_report(str(root), str(output), coverage_file=str(data)) == 0

    payload = json.loads(re.search(r'const DATA = (.*?);\n', output.read_text(), re.S).group(1))
    candidate = root / '.via' / hist.BASELINE_CANDIDATE_FILE
    written = json.loads(candidate.read_text())
    assert written['version'] == 1
    assert written['snapshot'] == payload['coverage']['history']['runs'][-1]
    assert oct(candidate.stat().st_mode & 0o777) == '0o600'
    if pinned:
        assert (root / hist.BASELINE_FILE).read_bytes() == original
    else:
        assert not (root / hist.BASELINE_FILE).exists()


@pytest.mark.parametrize('alias', ['direct', 'symlink', 'hardlink', 'reference-symlink', 'candidate'])
def test_report_output_cannot_overwrite_the_reference_or_an_alias(tmp_path, alias, capsys):
    original = _pin(tmp_path)
    reference = tmp_path / hist.BASELINE_FILE
    output = reference
    if alias in ('symlink', 'hardlink'):
        output = tmp_path / 'report.html'
        if alias == 'symlink':
            output.symlink_to(reference)
        else:
            os.link(reference, output)
    if alias == 'reference-symlink':
        output = tmp_path / 'original.json'
        reference.rename(output)
        reference.symlink_to(output)
    if alias == 'candidate':
        output = tmp_path / '.via' / hist.BASELINE_CANDIDATE_FILE

    assert generate_coverage_report(str(tmp_path), str(output)) != 0
    assert 'baseline' in capsys.readouterr().err.lower()
    assert reference.read_bytes() == original
    assert not (tmp_path / '.via' / hist.BASELINE_CANDIDATE_FILE).exists()


def test_failed_html_does_not_advance_the_candidate_or_the_reference(root, monkeypatch):  # noqa: F811
    data = _write_python(root)
    original = _pin(root)
    candidate = root / '.via' / hist.BASELINE_CANDIDATE_FILE
    candidate.write_text('old candidate')
    output = root / 'report.html'
    write = Path.write_text

    def fail_output(path, *args, **kwargs):
        if path == output:
            raise OSError('output refused')
        return write(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'write_text', fail_output)
    with pytest.raises(OSError, match='output refused'):
        generate_coverage_report(str(root), str(output), coverage_file=str(data))

    assert candidate.read_text() == 'old candidate'
    assert (root / hist.BASELINE_FILE).read_bytes() == original


def test_the_candidate_cannot_follow_an_alias_to_the_reference(tmp_path):
    original = _pin(tmp_path)
    candidate = tmp_path / '.via' / hist.BASELINE_CANDIDATE_FILE
    candidate.parent.mkdir()
    candidate.symlink_to(tmp_path / hist.BASELINE_FILE)

    assert hist.write_baseline_candidate(tmp_path, {'recorded_at': None, 'projection': _projection()}) is False
    assert (tmp_path / hist.BASELINE_FILE).read_bytes() == original
