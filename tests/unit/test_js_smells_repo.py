"""Sprint 29 Task 5.3: zero false positives on this repo's own JS tests (STORY-VIA-290 AC5).

The analyzer is run over every `tests/js/*.test.js`; each hit it reports must be listed in
`tests/fixtures/js_smells/TRIAGE.md` (and each listed row must still be a real hit, so the
list cannot go stale). A hit that is a true weak assertion is fixed or accepted with a reason;
a false positive is an analyzer defect and belongs in the 5.1 corpus, not in TRIAGE.md.
"""

from pathlib import Path

from via.parsers.js_test_analyzer import analyze_test_file

ROOT = Path(__file__).resolve().parents[2]
JS_DIR = ROOT / 'tests' / 'js'
TRIAGE = ROOT / 'tests' / 'fixtures' / 'js_smells' / 'TRIAGE.md'
DISPOSITIONS = {'accepted', 'fixed'}


def _test_files():
    return sorted(JS_DIR.glob('*.test.js'))


def _hits():
    """{(file name, 'suite > ... > title', smell)} for every smell on every analyzed test."""
    hits = set()
    for path in _test_files():
        for (suite_path, title, occurrence), info in analyze_test_file(str(path)).items():
            test_id = ' > '.join((*suite_path, title)) + ('' if occurrence == 1 else f'#{occurrence}')
            hits.update((path.name, test_id, smell) for smell in info.smells)
    return hits


def _triage_rows():
    rows = {}
    for line in TRIAGE.read_text(encoding='utf-8').splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if line.startswith('|') and len(cells) == 5 and cells[0].endswith('.js'):
            rows[(cells[0], cells[1], cells[2])] = (cells[3], cells[4])
    return rows


def test_analyzer_reaches_every_js_test_file():
    files = _test_files()
    assert files, 'no tests/js/*.test.js found'
    for path in files:
        assert analyze_test_file(str(path)), f'{path.name}: analyzer returned no tests (parse failure?)'


def test_every_analyzer_hit_on_this_repo_is_triaged():
    untriaged = sorted(_hits() - set(_triage_rows()))
    assert not untriaged, (
        'analyzer hits not listed in tests/fixtures/js_smells/TRIAGE.md '
        '(true positive: fix the test or list it; false positive: file an analyzer defect with a corpus fixture):\n'
        + '\n'.join(f'  {f} | {t} | {s}' for f, t, s in untriaged)
    )


def test_triage_has_no_stale_or_unexplained_rows():
    rows = _triage_rows()
    stale = sorted(set(rows) - _hits())
    assert not stale, f'TRIAGE.md rows that are no longer analyzer hits (remove them): {stale}'
    for key, (disposition, rationale) in rows.items():
        assert disposition in DISPOSITIONS, f'{key}: disposition must be one of {sorted(DISPOSITIONS)}'
        assert len(rationale) >= 20, f'{key}: give a real rationale'
