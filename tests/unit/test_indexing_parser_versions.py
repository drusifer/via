"""Sprint 30 fix 2 (UAT D1): a parser upgrade re-parses unchanged files of that language on the next index.

The index only re-parses files whose mtime changed, so before this stamp a via upgrade that extracts more
symbols (Sprint 30 module patterns) changed nothing on an existing `.via/index.db`. The indexer now records
`{language: symbol_version}` in the index metadata and treats every file of a language whose version differs
from the stored one as changed. An index with no stamp counts as version 1, so only bumped parsers (JavaScript)
cost a one-time re-parse.
"""

import json
from pathlib import Path
from typing import Set

import pytest

from via.db.store import DatabaseStore
from via.parsers.base import FunctionEntity, ParseResult, ParserABC
from via.parsers.javascript_parser import JavaScriptParser
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry
from via.services.indexing import BASELINE_SYMBOL_VERSION, PARSER_VERSIONS_KEY, IndexingService

IIFE = "(function () {\n  function inner() {\n    return 1;\n  }\n})();\n"


class FakeParser(ParserABC):
    """A `.fk` parser whose output and version the test controls."""

    version = 1
    names = ("old",)

    @property
    def language_name(self) -> str:
        return "fake"

    @property
    def symbol_version(self) -> int:  # type: ignore[override]
        return type(self).version

    def can_parse(self, file_path: str) -> bool:
        return file_path.endswith(".fk")

    def get_supported_extensions(self) -> Set[str]:
        return {".fk"}

    def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file_path=file_path, language="fake")
        for n, name in enumerate(type(self).names):
            result.functions.append(FunctionEntity(name=name, line_start=n + 1, line_end=n + 1, byte_offset=0, byte_length=1))
        return result


@pytest.fixture(autouse=True)
def _reset_fake():
    FakeParser.version, FakeParser.names = 1, ("old",)
    yield
    FakeParser.version, FakeParser.names = 1, ("old",)


def _service(root: Path, *parsers) -> IndexingService:
    (root / ".via").mkdir(exist_ok=True)
    store = DatabaseStore(str(root / ".via" / "index.db"), str(root))
    store.connect()
    store.initialize_schema()
    registry = ParserRegistry()
    for parser in parsers:
        registry.register(parser)
    return IndexingService(store, registry)


def _function_names(service: IndexingService) -> set:
    return {row[0] for row in service.db_store.conn.execute("SELECT symbol_name FROM symbols WHERE symbol_type = 'function'")}


def _stamp(service: IndexingService) -> dict:
    return json.loads(service.db_store.get_metadata(PARSER_VERSIONS_KEY))


@pytest.fixture
def root(tmp_path):
    return tmp_path.resolve()


def test_the_versions_are_stamped_into_the_index_metadata(root):
    (root / "m.js").write_text(IIFE)
    service = _service(root, JavaScriptParser(), PythonParser())

    service.index(str(root))

    assert _stamp(service) == {"javascript": JavaScriptParser.symbol_version, "python": PythonParser.symbol_version}


def test_the_javascript_parser_is_past_the_baseline_and_python_is_not():
    assert JavaScriptParser.symbol_version > BASELINE_SYMBOL_VERSION
    assert PythonParser.symbol_version == BASELINE_SYMBOL_VERSION


def test_an_unchanged_version_skips_unchanged_files(root):
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))

    stats = service.index(str(root))

    assert stats.indexed_files == 0


def test_a_bumped_parser_reparses_unchanged_files_and_the_new_symbols_appear(root):
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))
    assert _function_names(service) == {"old"}

    FakeParser.version, FakeParser.names = 2, ("old", "new")  # the parser upgrade; the file itself is untouched
    stats = service.index(str(root))

    assert stats.indexed_files == 1
    assert _function_names(service) == {"old", "new"}
    assert _stamp(service) == {"fake": 2}


def test_after_the_one_time_reparse_the_next_run_skips_again(root):
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))
    FakeParser.version = 2
    service.index(str(root))

    assert service.index(str(root)).indexed_files == 0


def test_only_files_of_the_bumped_language_are_reparsed(root):
    (root / "a.fk").write_text("x")
    (root / "p.py").write_text("def p():\n    pass\n")
    service = _service(root, FakeParser(), PythonParser())
    service.index(str(root))

    FakeParser.version = 2
    stats = service.index(str(root))

    assert stats.indexed_files == 1
    assert stats.skipped_files >= 1


def test_a_downgrade_also_reparses(root):
    FakeParser.version = 3
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))

    FakeParser.version = 2

    assert service.index(str(root)).indexed_files == 1


def test_an_index_with_no_stamp_reparses_javascript_once_and_leaves_python_alone(root):
    (root / "m.js").write_text(IIFE)
    (root / "p.py").write_text("def p():\n    pass\n")
    service = _service(root, JavaScriptParser(), PythonParser())
    service.index(str(root))
    service.db_store.conn.execute("DELETE FROM metadata WHERE key = ?", (PARSER_VERSIONS_KEY,))  # an index from before this stamp
    service.db_store.conn.commit()

    stats = service.index(str(root))

    assert stats.indexed_files == 1  # m.js only
    assert service.index(str(root)).indexed_files == 0


def test_an_old_javascript_index_gains_the_module_pattern_symbols(root):
    """The UAT scenario: unchanged JS file, index built by the previous parser version, then an upgrade."""
    (root / "m.js").write_text(IIFE)
    service = _service(root, JavaScriptParser())
    service.index(str(root))
    service.db_store.conn.execute("DELETE FROM symbols WHERE symbol_name = 'inner'")  # what the old parser never extracted
    service.db_store.conn.execute("UPDATE metadata SET value = ? WHERE key = ?", (json.dumps({"javascript": 1}), PARSER_VERSIONS_KEY))
    service.db_store.conn.commit()
    assert "inner" not in _function_names(service)

    service.index(str(root))

    assert "inner" in _function_names(service)
    assert _stamp(service) == {"javascript": JavaScriptParser.symbol_version}


@pytest.mark.parametrize("stored", ["not json", "[1, 2]", '"x"', "null", '{"fake": "two"}', '{"fake": null}'])
def test_an_unreadable_stamp_is_treated_as_the_baseline_and_never_raises(root, stored):
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))
    service.db_store.set_metadata(PARSER_VERSIONS_KEY, stored)

    stats = service.index(str(root))

    assert stats.failed_files == 0
    assert _stamp(service) == {"fake": 1}


def test_force_still_reparses_everything_and_stamps(root):
    (root / "a.fk").write_text("x")
    service = _service(root, FakeParser())
    service.index(str(root))

    assert service.index(str(root), force=True).indexed_files == 1
