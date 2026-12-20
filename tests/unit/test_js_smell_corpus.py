"""Sprint 29 Task 5.1: integrity of the JS assertion-smell fixture corpus (no analyzer code).

Fixtures-first (TDD): these tests prove the corpus itself is well formed and parses with the
real tree-sitter grammars, so Task 5.2's analyzer is judged against a trustworthy oracle.
"""

import re
from pathlib import Path

import pytest

from tests.js_smell_corpus import (
    CORPUS_DIR,
    DEEP_KINDS,
    build_deep,
    expected_deep,
    iter_cases,
    load_manifest,
    sweep_copy,
    variant_path,
)
from via.parsers.javascript_parser import JavaScriptParser

MANIFEST = load_manifest()
CODES = set(MANIFEST['smell_codes']['python_parity']) | set(MANIFEST['smell_codes']['js_only_new'])
CASES = list(iter_cases())
CASE_IDS = [f'{b}-{v}' for b, v, _, _ in CASES]


def _has_error(path: Path, source: str = None) -> bool:
    data = source.encode('utf-8') if source is not None else path.read_bytes()
    parser = JavaScriptParser().get_tree_sitter_parser(str(path))
    return parser.parse(data).root_node.has_error


def _title(row_id: str) -> str:
    return re.sub(r'#\d+$', '', row_id.split(' > ')[-1])


def test_every_fixture_file_is_in_the_manifest_and_vice_versa():
    on_disk = {
        (p.parent.name, p.name)
        for variant in ('js', 'ts', 'tsx')
        for p in (CORPUS_DIR / variant).glob('*.test.*')
    }
    listed = {(v, variant_path(b, v).name) for b, v, _, _ in CASES}
    assert on_disk == listed
    extras = {p.name for p in (CORPUS_DIR / 'extras').glob('*')}
    assert extras == set(MANIFEST['extras'])


@pytest.mark.parametrize('base,variant,path,rows', CASES, ids=CASE_IDS)
def test_variant_parses_clean_with_its_own_grammar(base, variant, path, rows):
    assert path.is_file()
    assert not _has_error(path), f'{path} has a syntax error under the {variant} grammar'


@pytest.mark.parametrize('base,variant,path,rows', CASES, ids=CASE_IDS)
def test_every_manifest_title_appears_in_every_variant(base, variant, path, rows):
    assert rows, f'{base}/{variant} must define at least one oracle row'
    text = path.read_text(encoding='utf-8')
    for row in rows:
        assert _title(row[0]) in text, f'{row[0]!r} missing from {path.name}'


@pytest.mark.parametrize('base', list(MANIFEST['files']))
@pytest.mark.parametrize('ext', ['ts', 'tsx'])
def test_plain_js_fixture_is_valid_under_the_other_grammars(base, ext, tmp_path):
    copied = sweep_copy(base, tmp_path, ext)
    assert not _has_error(copied), f'js/{base} does not parse as .{ext}'


@pytest.mark.parametrize('base,variant,path,rows', CASES, ids=CASE_IDS)
def test_manifest_rows_are_well_formed(base, variant, path, rows):
    assert rows, f'{base}/{variant} must define at least one oracle row'
    ids = [r[0] for r in rows]
    assert len(ids) == len(set(ids))
    for row_id, asserts, smells, shared in rows:
        assert isinstance(asserts, int) and asserts >= 0
        assert set(smells) <= CODES
        assert len(smells) == len(set(smells))
        if asserts == 0:
            assert smells in (['no-asserts'], ['no-matcher']), row_id
        assert 'no-asserts' not in smells or asserts == 0
        for name in shared:
            assert name.startswith(('beforeAll@', 'afterAll@'))
    if MANIFEST['files'][base]['kind'] == 'good':
        assert all(not r[2] for r in rows)


def test_every_smell_code_has_at_least_one_flagged_row_and_one_control():
    flagged = {code for spec in MANIFEST['files'].values() for r in spec['rows'] for code in r[2]}
    assert flagged == CODES
    controls = [r for spec in MANIFEST['files'].values() for r in spec['rows'] if '(control)' in r[0]]
    assert len(controls) >= 10


def test_typed_variants_really_use_ts_and_tsx_only_syntax():
    ts = variant_path('good_assertions', 'ts').read_text(encoding='utf-8')
    tsx = variant_path('good_assertions', 'tsx').read_text(encoding='utf-8')
    for text in (ts, tsx):
        assert 'expect<number>(' in text and ' satisfies ' in text and ': number' in text
    assert '<T,>' in tsx and '<Box n=' in tsx and '<>' in tsx
    assert 'it.each<[number, number, number]>' in variant_path('good_titles', 'ts').read_text(encoding='utf-8')
    # Documents why routing by extension matters (ADR-29-9): the TSX content is not valid TS.
    assert _has_error(variant_path('good_assertions', 'tsx'), source=tsx) is False
    assert JavaScriptParser().get_tree_sitter_parser('x.ts').parse(tsx.encode()).root_node.has_error


def test_extras_shapes():
    assert not _has_error(CORPUS_DIR / 'extras' / 'empty.test.js')
    assert _has_error(CORPUS_DIR / 'extras' / 'broken_syntax.test.ts')
    hostile = (CORPUS_DIR / 'extras' / 'hostile_detail.test.js').read_text(encoding='utf-8')
    assert not _has_error(CORPUS_DIR / 'extras' / 'hostile_detail.test.js')
    assert '‮' in hostile and ' ' in hostile and '</script>' in hostile


def test_lookup_oracle_targets_exist():
    spec = MANIFEST['lookups']
    row_ids = {r[0] for r in MANIFEST['files'][spec['file']]['rows']}
    assert set(MANIFEST['files'][spec['file']]['absent']).isdisjoint(row_ids)
    for runtime_id, target in spec['resolve'].items():
        assert target in (None, 'ambiguous') or target in row_ids, runtime_id


@pytest.mark.parametrize('kind', DEEP_KINDS)
def test_deep_fixture_builds_and_parses_without_recursion_errors(kind, tmp_path):
    depth = MANIFEST['deep']['depth']
    assert depth == 10_000
    source = build_deep(kind, depth)
    assert source.count('\n') == 1 and len(source) < 400_000
    path = tmp_path / f'{kind}.test.ts'
    assert not _has_error(path, source=source), f'tree-sitter reports an error for {kind} at depth {depth}'
    assert kind in expected_deep()


def test_deep_kinds_match_the_manifest_and_unknown_kind_is_rejected():
    assert set(DEEP_KINDS) == set(expected_deep())
    with pytest.raises(ValueError):
        build_deep('nope')
