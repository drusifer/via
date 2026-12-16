"""Task 3.2 carry-forwards: efficiency/safety-net queries are language-aware (ADR-29-7); the shared C8 helpers."""

import json
import os

import pytest

from via.commands.coverage_report import _compute_symbol_safety_net
from via.core.untrusted_json import (
    UntrustedJsonError,
    is_clean_string,
    is_finite_nonnegative,
    is_int_in,
    load_untrusted_json,
    max_depth_of,
    parse_untrusted_json,
)
from via.db.store import DatabaseStore


@pytest.fixture
def store(tmp_path):
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
        yield s


def _function(store, name, path, language):
    return store.insert_symbol(
        symbol_name=name, symbol_type='function', file_path=str(store.index_root) + '/' + path,
        line_number=1, qualified_name=name, language=language, line_end=3,
    )


def _test(store, test_id, language, covers):
    store.upsert_test_run(test_id, 'pass', 0.5, 't', language=language)
    test_symbol = store.insert_symbol(
        symbol_name=test_id, symbol_type='test', file_path='<test>', line_number=0,
        qualified_name=test_id, language=language,
    )
    for symbol_id in covers:
        store.insert_relationship(symbol_id, test_symbol, 'covered-by')


@pytest.fixture
def mixed(store):
    py_fn = _function(store, 'py_fn', 'app/mod.py', 'python')
    py_unc = _function(store, 'py_uncovered', 'app/mod.py', 'python')
    js_fn = _function(store, 'jsFn', 'web/mod.js', 'javascript')
    ts_fn = _function(store, 'tsFn', 'web/mod.ts', 'typescript')
    _test(store, 'tests/test_a.py::test_one', 'python', [py_fn])
    _test(store, 'web/a.test.js::one', 'javascript', [js_fn, ts_fn])
    return store, {'py_fn': py_fn, 'py_unc': py_unc, 'js_fn': js_fn, 'ts_fn': ts_fn}


def test_efficiency_rows_are_per_language(mixed):
    store, _ = mixed
    assert [r['test_id'] for r in store.get_test_efficiency_data()] == ['tests/test_a.py::test_one']
    py = store.get_test_efficiency_data('python')
    js = store.get_test_efficiency_data('javascript')
    assert [(r['test_id'], r['covered_symbol_count']) for r in py] == [('tests/test_a.py::test_one', 1)]
    assert [(r['test_id'], r['covered_symbol_count']) for r in js] == [('web/a.test.js::one', 2)]


def test_covered_symbol_ids_and_file_counts_are_per_language(mixed):
    store, ids = mixed
    assert store.get_test_covered_symbol_ids() == {'tests/test_a.py::test_one': {ids['py_fn']}}
    assert store.get_test_covered_symbol_ids('javascript') == {'web/a.test.js::one': {ids['js_fn'], ids['ts_fn']}}
    assert set(store.get_test_covered_file_counts()) == {'tests/test_a.py::test_one'}
    assert store.get_test_covered_file_counts('javascript') == {'web/a.test.js::one': {'web/mod.js': 1, 'web/mod.ts': 1}}


def test_symbol_coverage_counts_filter_by_language(mixed):
    store, _ = mixed
    names = lambda rows: sorted(r['symbol_name'] for r in rows)  # noqa: E731
    assert names(store.get_symbol_coverage_counts()) == ['jsFn', 'py_fn', 'py_uncovered', 'tsFn']
    assert names(store.get_symbol_coverage_counts_for('python')) == ['py_fn', 'py_uncovered']
    assert names(store.get_symbol_coverage_counts_for('javascript')) == ['jsFn', 'tsFn']


def test_the_python_safety_net_ignores_javascript_symbols(mixed):
    store, _ = mixed
    net = _compute_symbol_safety_net(store)
    assert net['total_symbols'] == 2
    assert net['covered_symbols'] == 1
    assert [u['symbol'] for u in net['uncovered_top']] == ['app/mod.py:py_uncovered']


# --- untrusted_json ------------------------------------------------------------------------------

def test_parse_rejects_non_finite_deep_and_invalid_input():
    assert parse_untrusted_json('{"a": [1, 2.5, "x"]}') == {"a": [1, 2.5, "x"]}
    for text in ('NaN', '[Infinity]', '{"a": -Infinity}', '1e999', '[' * 5000, '{"a":', '', '\x00', "{'a': 1}"):
        with pytest.raises(UntrustedJsonError):
            parse_untrusted_json(text)
    with pytest.raises(UntrustedJsonError):
        parse_untrusted_json(b'\xff\xfe{}')
    with pytest.raises(UntrustedJsonError, match='deeper than 3'):
        parse_untrusted_json('[[[[1]]]]', max_depth=3)
    assert parse_untrusted_json('[[[1]]]', max_depth=3) == [[[1]]]


def test_max_depth_of_is_iterative():
    deep = current = []
    for _ in range(50_000):
        nested = []
        current.append(nested)
        current = nested
    assert max_depth_of(deep, 10) == 11  # stops early, no recursion error


def test_loader_refuses_links_specials_directories_and_oversize(tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"a": 1}')
    assert load_untrusted_json(good, 100) == {"a": 1}
    (tmp_path / "link.json").symlink_to(good)
    os.mkfifo(tmp_path / "fifo.json")
    (tmp_path / "dir.json").mkdir()
    for name, reason in (("link.json", "symlinks"), ("fifo.json", "not a regular"), ("dir.json", "not a regular"),
                         ("missing.json", "not found")):
        with pytest.raises(UntrustedJsonError, match=reason):
            load_untrusted_json(tmp_path / name, 100)
    with pytest.raises(UntrustedJsonError, match="larger than 3"):
        load_untrusted_json(good, 3)
    grown = tmp_path / "grown.json"
    grown.write_text(json.dumps({"k": "v" * 50}))
    with pytest.raises(UntrustedJsonError, match="larger"):
        load_untrusted_json(grown, 20)


def test_field_validators():
    assert is_clean_string("abc", 3)
    assert not is_clean_string("abcd", 3)
    assert not is_clean_string("", 3)
    assert not any(is_clean_string(v, 10) for v in ("a\x00", "a\n", "a\x1b", "a\x7f", 5, None, b"a"))
    assert is_int_in(5, 1, 5)
    assert not is_int_in(True, 0, 5)
    assert not is_int_in(6, 1, 5)
    assert not is_int_in(2.0, 1, 5)
    assert is_finite_nonnegative(0)
    assert is_finite_nonnegative(1.5)
    assert not any(is_finite_nonnegative(v) for v in (-1, float('nan'), float('inf'), True, "1", None))
