import os
from pathlib import Path

from via.api.query_builder import ViaRunner
from via.core.types import MatchOp, SymbolType
from via.db.store import DatabaseStore
from via.parsers.html_parser import HTMLParser, QUERY_DOCUMENT, parse_owned_template
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry
from via.services.indexing import IndexingService


def test_index_elements_with_typed_tokens_and_physical_spans(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    content = 'é<!-- <button id="fake"> --><main><button\n id="run" class="shared shared">Run</button><span class="shared"></span></main>'
    Path('index.htm').write_text(content)
    template = Path('via/web/template.py')
    template.parent.mkdir(parents=True)
    template.write_text('raise RuntimeError("must stay passive")\né = 1\nHTML_TEMPLATE = """<input id="run">"""\n')
    registry = ParserRegistry()
    registry.register(PythonParser())
    registry.register(HTMLParser())
    with DatabaseStore(str(tmp_path / 'index.db'), str(tmp_path)) as store:
        store.initialize_schema()
        IndexingService(store, registry).index(str(tmp_path))
        shared = list(store.match(SymbolType.ELEMENT, MatchOp.GLOB, '.shared', language='html'))
        assert len(shared) == 2
        assert len(list(store.match(SymbolType.ELEMENT, MatchOp.REGEXP, r'^\.shared$'))) == 2
        assert len(list(ViaRunner(store).run_cli_args([
            '-mg', '.shared', '--type-element', '--lang', 'html',
        ]))) == 2
        matches = list(store.match(SymbolType.ELEMENT, MatchOp.GLOB, '#run', language='html'))
        assert [Path(m.file_path).relative_to(tmp_path).as_posix() for m in matches] == [
            'index.htm', 'via/web/template.py',
        ]
        first = matches[0]
        assert content.encode()[first.byte_offset:first.byte_offset + first.byte_length] == (
            b'<button\n id="run" class="shared shared">'
        )
        assert first.line_number == 1
        assert not list(store.match(SymbolType.ELEMENT, MatchOp.GLOB, '#fake'))
        assert not list(store.match(SymbolType.ELEMENT, MatchOp.GLOB, '#run', language='python'))
        assert store.get_dom_inventory(QUERY_DOCUMENT)['elements'][0]['control']
        assert store.get_dom_inventory('index.htm')['elements'][0]['tag'] == 'main'


def test_ambiguous_ids_are_distinct_occurrences_and_have_no_unique_binding():
    parser = HTMLParser()
    result = parser.parse('page.html', b'<button id="same"></button><div id="same" class="x"></div>')
    assert len(result.elements) == 2
    assert len({element.target_key for element in result.elements}) == 2
    assert all(not element.target_key.endswith('#same') for element in result.elements)


def test_new_parser_revisits_known_unchanged_owned_sources_and_keeps_python_symbols(tmp_path):
    page = tmp_path / 'page.html'
    page.write_text('<div class="{{ computed }}"></div><button></button>')
    template = tmp_path / 'via/web/template.py'
    template.parent.mkdir(parents=True)
    template.write_text('def example(): pass\nHTML_TEMPLATE = """<input id="run">"""\n')
    registry = ParserRegistry()
    registry.register(PythonParser())
    database = tmp_path / '.via' / 'index.db'
    database.parent.mkdir()
    with DatabaseStore(str(database), str(tmp_path)) as store:
        store.initialize_schema()
        service = IndexingService(store, registry)
        service.index(str(tmp_path))
        assert not store.get_dom_inventory(QUERY_DOCUMENT)
        registry.register(HTMLParser())
        service.index(str(tmp_path))
        page_elements = store.get_dom_inventory('page.html')['elements']
        assert len(page_elements) == 2
        assert page_elements[0]['tag'] == 'div'
        assert not list(store.match(SymbolType.ELEMENT, MatchOp.GLOB, '.computed'))
        assert len(store.get_dom_inventory(QUERY_DOCUMENT)['elements']) == 1
        assert len(list(store.match(SymbolType.FUNCTION, MatchOp.GLOB, 'example'))) == 1
        assert service.index(str(tmp_path)).indexed_files == 0


def test_escaped_lone_surrogate_keeps_owned_template_unavailable():
    result = parse_owned_template(b'HTML_TEMPLATE = """<button>\\ud800</button>"""\n')
    assert not result.html_document
    assert not result.elements


def test_html_index_skips_linked_and_nonregular_sources(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    outside = tmp_path / 'outside.html'
    outside.write_text('<button id="outside"></button>')
    (root / 'linked.html').symlink_to(outside)
    os.mkfifo(root / 'fifo.htm')
    registry = ParserRegistry()
    registry.register(HTMLParser())
    database = root / '.via' / 'index.db'
    database.parent.mkdir()
    with DatabaseStore(str(database), str(root)) as store:
        store.initialize_schema()
        stats = IndexingService(store, registry).index(str(root))
        assert not store.get_dom_inventory('linked.html')
        assert not store.get_dom_inventory('fifo.htm')
        assert {Path(path).name for path, _ in stats.parse_warnings} == {'linked.html', 'fifo.htm'}
