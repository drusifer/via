"""
Indexing service orchestrating file discovery, parsing, and database storage.

TLDR:
    IndexingService drives the full pipeline: FileDiscovery → ParserRegistry
    → Parser → DatabaseStore, wrapped in a single transaction per run. It
    stores classes, methods, functions, imports, globals, filenames, filepaths,
    Markdown headers, call relationships, and inheritance relationships. Supports
    incremental re-indexing via mtime comparison, a force flag to re-index all
    files, progress callbacks, and per-file error resilience. Returns an
    IndexingStats dataclass with counts and timing.

Author: Drew Gutstein
------------------------------------------------------------------------------
$Id$

License: GPL-3.0
"""

import json
import logging
import os
import time
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Callable, Optional

from via.core.constants import DEFAULT_MAX_FILE_SIZE, PROGRESS_UPDATE_INTERVAL
from via.core.discovery import DiscoveredFile, FileDiscovery
from via.core.parse_warnings import parse_warning_message
from via.core.safe_display import safe_display
from via.core.untrusted_json import UntrustedJsonError, read_file_under
from via.db.store import DatabaseStore
from via.parsers.html_parser import MAX_SOURCE_BYTES
from via.parsers.registry import ParserRegistry

logger = logging.getLogger(__name__)


def _calculate_qualified_name(file_path: str, entity_name: str, parent_class: Optional[str] = None) -> str:
    """Calculate fully qualified name for an entity.

    Args:
        file_path: Relative path to file (e.g., 'src/models/user.py')
        entity_name: Simple entity name (e.g., 'save', 'User')
        parent_class: Parent class name for methods (None for non-methods)

    Returns:
        Fully qualified name (e.g., 'models.user.User.save')
    """
    # Convert file path to module: src/models/user.py -> models.user
    module = file_path.replace('.py', '').replace('/', '.')

    # Remove common prefixes
    if module.startswith('src.'):
        module = module[4:]

    # Build qualified name
    if parent_class:
        return f"{module}.{parent_class}.{entity_name}"
    else:
        return f"{module}.{entity_name}"
def _has_entities(parse_result) -> bool:
    """True when a (possibly partial) parse recovered any symbols worth storing."""
    return bool(
        parse_result.functions or parse_result.classes or parse_result.imports or parse_result.globals
    )


PARSE_WARNINGS_KEY = 'parse_warnings'
PARSER_VERSIONS_KEY = 'parser_versions'
LAST_INDEX_FINISHED_KEY = 'last_index_finished'  # time.time() when the latest run committed
INDEX_FRESH_SECONDS = 30.0  # a run inside this window of the last one is skipped; delete .via/index.db to force a rebuild
ALREADY_FRESH_MESSAGE = "Index is already fresh: another `via index` run is in progress or just finished."
BASELINE_SYMBOL_VERSION = 1  # what an index with no stamp (built before versions were recorded) was made with


@dataclass
class IndexingStats:
    """Statistics from an indexing operation."""

    total_files: int = 0
    indexed_files: int = 0
    skipped_files: int = 0
    removed_files: int = 0  # indexed files that no longer exist (or are no longer discovered)
    already_fresh: bool = False  # another run is in progress or just finished, so this one did nothing
    oversized_files: int = 0
    failed_files: int = 0
    parse_warnings: list = field(default_factory=list)  # (path, message) pairs
    duration_seconds: float = 0.0

    # Entity counts
    functions: int = 0
    classes: int = 0
    imports: int = 0
    globals: int = 0
class IndexingService:
    """
    High-level service for indexing code repositories.

    Orchestrates:
    1. File discovery (with .gitignore support)
    2. Parser selection and invocation
    3. Database storage
    4. Progress reporting
    5. Incremental updates
    """

    def __init__(
        self,
        db_store: DatabaseStore,
        parser_registry: ParserRegistry,
        size_limit: int = DEFAULT_MAX_FILE_SIZE,
    ):
        """
        Initialize indexing service.

        Args:
            db_store: Database store for persisting index
            parser_registry: Registry of language parsers
            size_limit: Maximum file size to parse (bytes)
        """
        self.db_store = db_store
        self.parser_registry = parser_registry
        self.size_limit = size_limit
        self._parse_warnings: list = []
        self._stale_languages: set = set()

    def index(
        self,
        root_dir: str,
        force: bool = False,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
    ) -> IndexingStats:
        """
        Index a directory tree so the index mirrors the file system.

        The index is already fresh, and nothing is done, when another run holds the write lock or the
        last run finished less than `INDEX_FRESH_SECONDS` ago. Runs never queue and never fail for it.

        Args:
            root_dir: Root directory to index
            force: If True, re-index all files (ignore mtime) regardless of freshness
            progress_callback: Optional callback(message, current, total)

        Returns:
            IndexingStats with results (`already_fresh` when nothing was run)
        """
        if not self.db_store.try_begin_exclusive():
            return IndexingStats(already_fresh=True)
        try:
            if not force and time.time() - float(self.db_store.get_metadata(LAST_INDEX_FINISHED_KEY) or 0) < INDEX_FRESH_SECONDS:
                self.db_store.rollback_transaction()
                return IndexingStats(already_fresh=True)
            return self._index_tree(root_dir, force, progress_callback)
        except Exception:
            self.db_store.rollback_transaction()
            raise

    def _index_tree(
        self,
        root_dir: str,
        force: bool,
        progress_callback: Optional[Callable[[str, int, int], None]],
    ) -> IndexingStats:
        """Index inside the write transaction `index` holds, then commit it."""
        start_time = time.time()
        stats = IndexingStats()
        self._parse_warnings = stats.parse_warnings

        logger.info("Starting index of %s", safe_display(root_dir))

        # Get parseable extensions from registry
        parseable_exts = self.parser_registry.get_supported_extensions()

        # Discover files
        discovery = FileDiscovery(
            root_dir=root_dir,
            parseable_extensions=parseable_exts,
            size_limit=self.size_limit,
        )

        discovered = discovery.discover()
        stats.total_files = len(discovered)
        current_versions = self._parser_versions()
        self._stale_languages = self._languages_to_reparse(current_versions)
        if self._stale_languages:
            logger.info("Parser version changed; re-parsing: %s", ", ".join(sorted(self._stale_languages)))

        logger.info("Discovered %d files", stats.total_files)

        if progress_callback:
            progress_callback("Discovering files", 0, stats.total_files)

        reindexed: set = set()

        try:
            # Index each file
            for idx, file_info in enumerate(discovered):
                try:
                    # Check if file needs indexing
                    if not force and not self._should_index_file(file_info):
                        stats.skipped_files += 1
                        logger.debug("Skipping unchanged file: %s", safe_display(file_info.path))
                        continue

                    # Check if oversized
                    if file_info.is_oversized:
                        self._upsert_raw_file(file_info, oversized=True)
                        stats.oversized_files += 1
                        logger.debug("Oversized file: %s", safe_display(file_info.path))
                        continue

                    # Check if parseable
                    if not file_info.is_parseable:
                        # Store as unparsed file
                        self._upsert_raw_file(file_info)
                        stats.skipped_files += 1
                        continue

                    # Index the file
                    reindexed.add(file_info.path)
                    file_stats = self._index_file(file_info)
                    stats.indexed_files += 1
                    stats.functions += file_stats['functions']
                    stats.classes += file_stats['classes']
                    stats.imports += file_stats['imports']
                    stats.globals += file_stats['globals']

                    logger.debug("Indexed: %s", safe_display(file_info.path))

                except Exception as e:
                    logger.error("Failed to index %s: %s", safe_display(file_info.path), safe_display(e))
                    stats.failed_files += 1

                # Progress callback
                if progress_callback and (idx + 1) % PROGRESS_UPDATE_INTERVAL == 0:
                    progress_callback(
                        f"Indexing files", idx + 1, stats.total_files
                    )

            # The index mirrors the file system: drop files that were deleted, moved or newly excluded
            stats.removed_files = self.db_store.delete_files_not_in(f.path for f in discovered)

            stats.parse_warnings = self._merge_persisted_parse_warnings(
                {f.path for f in discovered}, reindexed, stats.parse_warnings
            )

            self.db_store.set_metadata(PARSER_VERSIONS_KEY, json.dumps(current_versions))
            self.db_store.set_metadata(LAST_INDEX_FINISHED_KEY, repr(time.time()))

            # Resolve pending relationships before committing
            resolved = self.db_store.resolve_pending_relationships()
            logger.debug("Resolved %d pending relationships", resolved)

            # Commit transaction
            self.db_store.commit_transaction()
            logger.info("Index committed successfully")

        except Exception as e:
            # Rollback on error
            self.db_store.rollback_transaction()
            logger.error("Index failed, rolling back: %s", safe_display(e))
            raise

        stats.duration_seconds = time.time() - start_time

        logger.info(
            "Indexing complete: %d files indexed, %d skipped, %d failed in %.2fs",
            stats.indexed_files,
            stats.skipped_files,
            stats.failed_files,
            stats.duration_seconds
        )

        return stats

    def _parser_versions(self) -> dict:
        """`{language: symbol_version}` of the registered parsers."""
        versions: dict = {}
        for parser in self.parser_registry.get_all_parsers():
            versions[parser.language_name] = max(versions.get(parser.language_name, 0), parser.symbol_version)
        return versions

    def _languages_to_reparse(self, current: dict) -> set:
        """Languages whose parser version differs from the one the index was last built with.

        An index with no (or an unreadable) stamp was built at BASELINE_SYMBOL_VERSION, so only parsers
        that have been bumped past it cause a one-time re-parse of their files.
        """
        try:
            stored = json.loads(self.db_store.get_metadata(PARSER_VERSIONS_KEY) or '{}')
        except (ValueError, TypeError):
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        return {
            language for language, version in current.items()
            if stored.get(language, BASELINE_SYMBOL_VERSION) != version
        }

    def _merge_persisted_parse_warnings(self, discovered: set, reindexed: set, fresh: list) -> list:
        """Return the current parse warnings, keeping those of unchanged (skipped) files.

        Unchanged files are not re-parsed on an incremental run, so their warnings
        are persisted in the index metadata; otherwise a second `via index` (or
        the re-index `via coverage report` does first) would silently stop reporting a broken file.
        """
        try:
            previous = json.loads(self.db_store.get_metadata(PARSE_WARNINGS_KEY) or '{}')
        except (ValueError, TypeError):
            previous = {}
        if not isinstance(previous, dict):
            previous = {}
        current = {
            path: msg for path, msg in previous.items()
            if isinstance(path, str) and isinstance(msg, str)
            and path in discovered and path not in reindexed
        }
        current.update(dict(fresh))
        self.db_store.set_metadata(PARSE_WARNINGS_KEY, json.dumps(current))
        return sorted(current.items())

    def _should_index_file(self, file_info: DiscoveredFile) -> bool:
        """
        Check if file needs indexing: new, or its mtime or size differs from the indexed copy.

        Args:
            file_info: Discovered file information

        Returns:
            True if file should be indexed
        """
        # Check if file exists in database
        existing = self.db_store.get_file_by_path(file_info.path)

        if not existing:
            # New file, needs indexing
            return True

        # A parser upgrade changes what the same bytes yield: re-parse those files even though they are unchanged
        if self._stale_languages:
            parser = self.parser_registry.get_parser(file_info.path)
            if parser is not None and parser.language_name in self._stale_languages:
                return True

        # Changed means different, not newer: git checkout, restores and copies can roll an mtime back
        return file_info.mtime != existing.get('mtime') or file_info.size_bytes != existing.get('size_bytes')

    def reindex_file(self, file_info: DiscoveredFile) -> dict:
        """Re-index a single file — deletes existing data then indexes fresh.

        Public method used by WatchService. Wraps delete_file_completely() +
        _index_file() in a single call so callers don't need to orchestrate.

        Args:
            file_info: File to re-index

        Returns:
            Dict with entity counts from _index_file
        """
        self.db_store.delete_file_completely(file_info.path)
        result = self._index_file(file_info)
        self.db_store.resolve_pending_relationships()
        return result

    def _relative_path(self, file_info: DiscoveredFile) -> str:
        return os.path.relpath(file_info.path, self.db_store.index_root).replace(os.sep, '/')

    def _index_file(self, file_info: DiscoveredFile) -> dict:
        """
        Index a single file.

        Args:
            file_info: File to index

        Returns:
            Dict with entity counts
        """
        # Get appropriate parser
        parser = self.parser_registry.get_parser(file_info.path)

        if not parser:
            logger.warning("No parser found for %s", safe_display(file_info.path))
            self._upsert_raw_file(file_info)
            return {'functions': 0, 'classes': 0, 'imports': 0, 'globals': 0}

        relative = self._relative_path(file_info)
        html_file = parser.language_name == 'html'
        if html_file:
            limit = min(self.size_limit, MAX_SOURCE_BYTES)
            try:
                content = read_file_under(self.db_store.index_root, relative, limit)
            except UntrustedJsonError as exc:
                self._parse_warnings.append((file_info.path, f'Source unavailable ({exc})'))
                self._upsert_raw_file(file_info)
                return {'functions': 0, 'classes': 0, 'imports': 0, 'globals': 0}
        else:
            with open(file_info.path, 'rb') as f:
                content = f.read()

        # Parse file
        parse_result = parser.parse(relative if html_file else file_info.path, content)

        # Parse errors are non-fatal (STORY-VIA-293 AC6): record a visible warning, and keep
        # whatever symbols the partial parse recovered.
        if parse_result.parse_error:
            logger.warning(
                "Parse error in %s: %s",
                safe_display(file_info.path),
                safe_display(parse_warning_message(parse_result.parse_error, parse_result.parse_error_line)),
            )
            self._parse_warnings.append((
                file_info.path,
                parse_warning_message(parse_result.parse_error, parse_result.parse_error_line),
            ))
            if not _has_entities(parse_result):
                self._upsert_raw_file(file_info)
                return {'functions': 0, 'classes': 0, 'imports': 0, 'globals': 0}

        # Store in database (pass content for line offset indexing)
        return self._store_parsed_file(file_info, parse_result, content)

    def _store_parsed_file(self, file_info: DiscoveredFile, parse_result, content: bytes = b'') -> dict:
        """
        Store parsed file and entities in database.

        Args:
            file_info: File information
            parse_result: Parse result with entities
            content: Raw file bytes (used to build line offset index)

        Returns:
            Dict with entity counts
        """
        document = self.db_store.index_document() if parse_result.elements else nullcontext()
        with document:
            file_id = self._upsert_file(file_info, parse_result)
            self._store_symbols(file_info, parse_result)
            self._store_element_symbols(file_info, parse_result)
            if content:
                self._index_line_offsets(file_id, content)

        return {
            'functions': len(parse_result.functions) + sum(len(c.methods) for c in parse_result.classes),
            'classes': len(parse_result.classes),
            'imports': len(parse_result.imports),
            'globals': len(parse_result.globals),
            'string_constants': len(getattr(parse_result, 'string_constants', [])),
            'links': len(getattr(parse_result, 'links', [])),
            'headers': len(parse_result.markdown_headings),
        }

    def _upsert_file(self, file_info: DiscoveredFile, parse_result) -> int:
        """Insert or update file record, clearing old entities if updating.

        Args:
            file_info: File information
            parse_result: Parse result with language info

        Returns:
            file_id for the inserted/updated file
        """
        existing = self.db_store.get_file_by_path(file_info.path)

        if existing:
            file_id = existing['id']
            # Delete old symbols (will be replaced)
            self.db_store.delete_symbols_by_file(file_info.path)
            # Update file record
            self.db_store.update_file(
                file_id=file_id,
                language=parse_result.language,
                size_bytes=file_info.size_bytes,
                mtime=file_info.mtime,
                parsed=True,
            )
        else:
            file_id = self.db_store.insert_file(
                path=file_info.path,
                language=parse_result.language,
                size_bytes=file_info.size_bytes,
                mtime=file_info.mtime,
                parsed=True,
            )
        return file_id


    def _store_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Populate symbols table (denormalized for fast matching)."""
        self._store_class_symbols(file_info, parse_result)
        self._store_function_symbols(file_info, parse_result)
        self._store_import_symbols(file_info, parse_result)
        self._store_global_symbols(file_info, parse_result)
        self._store_string_constant_symbols(file_info, parse_result)
        self._store_link_symbols(file_info, parse_result)
        self._store_file_path_symbols(file_info, parse_result.language)
        self._store_relationships(
            file_info, parse_result.calls, 'calls',
            lambda c: (c.caller_type, c.caller_parent, c.caller_name, c.callee_name),
        )
        self._store_relationships(
            file_info, getattr(parse_result, 'http_calls', []), 'http-calls',
            lambda c: (c.caller_type, c.caller_parent, c.caller_name, c.callee_name),
        )
        self._store_relationships(
            file_info, parse_result.references, 'references',
            lambda r: (r.referencer_type, r.referencer_parent, r.referencer_name, r.referenced_name),
        )
        self._store_markdown_headers(file_info, parse_result)
        self._store_declares_relationships(file_info, parse_result)

    def _store_element_symbols(self, file_info: DiscoveredFile, result) -> None:
        for element in result.elements:
            name = element.tag
            if element.tokens:
                kind, token = element.tokens[0]
                name = ('#' if kind == 'id' else '.') + token
            symbol_id = self.db_store.insert_symbol(
                symbol_name=name, symbol_type='element', file_path=file_info.path,
                line_number=element.line_start, line_end=element.line_end,
                qualified_name=element.target_key, byte_offset=element.byte_offset,
                byte_length=element.byte_length, mtime=file_info.mtime,
                language='html', symbol_subtype=element.tag,
            )
            self.db_store.insert_element_tokens(symbol_id, element.tokens)

    def _store_class_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert class and method symbols."""
        for cls in parse_result.classes:
            qualified_name = _calculate_qualified_name(file_info.path, cls.name)
            class_id = self.db_store.insert_symbol(
                symbol_name=cls.name,
                symbol_type='class',
                file_path=file_info.path,
                line_number=cls.line_start,
                line_end=cls.line_end,
                qualified_name=qualified_name,
                byte_offset=cls.byte_offset,
                byte_length=cls.byte_length,
                parent_name=None,
                mtime=file_info.mtime,
                language=parse_result.language,
                symbol_subtype=getattr(cls, 'symbol_subtype', None),
            )

            # Create pending relationships for inheritance
            if cls.bases:
                base_names = [b.strip() for b in cls.bases.split(',')]
                for base_name in base_names:
                    if base_name:
                        self.db_store.insert_pending_relationship(
                            source_id=class_id,
                            target_name=base_name,
                            rel_type='inherits-from'
                        )

            for method in cls.methods:
                qualified_name = _calculate_qualified_name(file_info.path, method.name, parent_class=cls.name)
                self.db_store.insert_symbol(
                    symbol_name=method.name,
                    symbol_type='method',
                    file_path=file_info.path,
                    line_number=method.line_start,
                    line_end=method.line_end,
                    qualified_name=qualified_name,
                    byte_offset=method.byte_offset,
                    byte_length=method.byte_length,
                    parent_name=cls.name,
                    mtime=file_info.mtime,
                    language=parse_result.language,
                    symbol_subtype=getattr(method, 'symbol_subtype', None),
                )

    def _store_function_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert function symbols."""
        for func in parse_result.functions:
            parent_name = getattr(func, 'parent_name', None)  # nested JS module-pattern functions
            qualified_name = _calculate_qualified_name(file_info.path, func.name, parent_class=parent_name)
            self.db_store.insert_symbol(
                symbol_name=func.name,
                symbol_type='function',
                file_path=file_info.path,
                line_number=func.line_start,
                line_end=func.line_end,
                qualified_name=qualified_name,
                byte_offset=func.byte_offset,
                byte_length=func.byte_length,
                parent_name=parent_name,
                mtime=file_info.mtime,
                language=parse_result.language,
                symbol_subtype=getattr(func, 'symbol_subtype', None),
            )

    def _store_import_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert import symbols and create import relationships."""
        for imp in parse_result.imports:
            symbol_name = imp.name if imp.name else imp.module
            qualified_name = imp.module if not imp.name else f"{imp.module}.{imp.name}"
            import_id = self.db_store.insert_symbol(
                symbol_name=symbol_name,
                symbol_type='import',
                file_path=file_info.path,
                line_number=imp.line_number,
                qualified_name=qualified_name,
                byte_offset=imp.byte_offset,
                byte_length=imp.byte_length,
                parent_name=None,
                mtime=file_info.mtime,
                language=parse_result.language,
            )

            module_name = imp.module if imp.module else symbol_name
            self.db_store.insert_pending_relationship(
                source_id=import_id,
                target_name=module_name,
                rel_type='imports'
            )

    def _store_global_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert global symbols."""
        for glob in parse_result.globals:
            qualified_name = _calculate_qualified_name(file_info.path, glob.name)
            self.db_store.insert_symbol(
                symbol_name=glob.name,
                symbol_type='global',
                file_path=file_info.path,
                line_number=glob.line_number,
                qualified_name=qualified_name,
                byte_offset=glob.byte_offset,
                byte_length=glob.byte_length,
                parent_name=None,
                mtime=file_info.mtime,
                language=parse_result.language,
            )

    def _store_string_constant_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert structured string constant symbols and back-link them to owners."""
        for idx, string_const in enumerate(getattr(parse_result, 'string_constants', []), start=1):
            owner_name = string_const.owner_name or 'file'
            qualified_name = _calculate_qualified_name(
                file_info.path, f"string.{idx}.{owner_name}"
            )
            symbol_id = self.db_store.insert_symbol(
                symbol_name=string_const.value,
                symbol_type='string_constant',
                file_path=file_info.path,
                line_number=string_const.line_number,
                qualified_name=qualified_name,
                byte_offset=string_const.byte_offset,
                byte_length=string_const.byte_length,
                parent_name=string_const.owner_name,
                mtime=file_info.mtime,
                language=parse_result.language,
            )

            target_id = None
            if string_const.owner_type and string_const.owner_name:
                target_id = self.db_store.get_symbol_id(
                    string_const.owner_name,
                    string_const.owner_type,
                    file_info.path,
                    string_const.owner_parent,
                )
            if target_id:
                self.db_store.insert_relationship(symbol_id, target_id, 'references')

    def _store_link_symbols(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert structured link symbols extracted from markdown or other sources."""
        for idx, link in enumerate(getattr(parse_result, 'links', []), start=1):
            qualified_name = _calculate_qualified_name(file_info.path, f"link.{idx}")
            self.db_store.insert_symbol(
                symbol_name=link.target,
                symbol_type='link',
                file_path=file_info.path,
                line_number=link.line_number,
                qualified_name=qualified_name,
                byte_offset=link.byte_offset,
                byte_length=link.byte_length,
                parent_name=link.owner_name,
                mtime=file_info.mtime,
                language=parse_result.language,
                symbol_subtype=link.label,
            )

    def _store_file_path_symbols(self, file_info: DiscoveredFile, language: str = None) -> None:
        """Insert file path symbols (for filename and filepath matching)."""
        filename = file_info.path.split('/')[-1]
        rel_path = os.path.relpath(file_info.path, self.db_store.index_root)
        self.db_store.insert_symbol(
            symbol_name=filename,
            symbol_type='filename',
            file_path=file_info.path,
            line_number=0,
            qualified_name=filename,
            byte_offset=None,
            byte_length=None,
            parent_name=None,
            mtime=file_info.mtime,
            language=language,
        )
        self.db_store.insert_symbol(
            symbol_name=filename,
            symbol_type='filepath',
            file_path=file_info.path,
            line_number=0,
            qualified_name=rel_path,
            byte_offset=None,
            byte_length=None,
            parent_name=None,
            mtime=file_info.mtime,
            language=language,
        )

    def _link_class_declares(self, classes, file_path: str, filepath_id: int, filename_id: int) -> None:
        """Link class and method symbols to their file containers."""
        for cls in classes:
            class_id = self.db_store.get_symbol_id(cls.name, 'class', file_path, None)
            if not class_id:
                continue
            self.db_store.insert_relationship(class_id, filepath_id, 'declares')
            self.db_store.insert_relationship(class_id, filename_id, 'declares')
            for method in cls.methods:
                method_id = self.db_store.get_symbol_id(method.name, 'method', file_path, cls.name)
                if method_id:
                    self.db_store.insert_relationship(method_id, filepath_id, 'declares')
                    self.db_store.insert_relationship(method_id, filename_id, 'declares')
                    self.db_store.insert_relationship(method_id, class_id, 'declares')

    def _link_heading_declares(self, headings, file_path: str, filepath_id: int, filename_id: int) -> None:
        """Link heading symbols to their file containers, respecting hierarchy."""
        header_stack: list = []
        for heading in headings:
            while header_stack and header_stack[-1][0] >= heading.level:
                header_stack.pop()
            parent_name = header_stack[-1][1] if header_stack else None
            header_stack.append((heading.level, heading.text))
            header_id = self.db_store.get_symbol_id(heading.text, 'header', file_path, parent_name)
            if header_id:
                self.db_store.insert_relationship(header_id, filepath_id, 'declares')
                self.db_store.insert_relationship(header_id, filename_id, 'declares')

    def _store_declares_relationships(self, file_info: DiscoveredFile, parse_result) -> None:
        """Store DECLARES relationships: each symbol is declared in its container.

        Relationships stored (from_symbol_id → to_symbol_id, 'declares'):
          - symbol → filepath_symbol  (symbol is declared in this file, by full path)
          - symbol → filename_symbol  (symbol is declared in this file, by basename)
          - method → class_symbol     (method is declared in this class)

        This enables --via declares queries like:
          via -mg 'store.py' -tN --via declares -tc    # all classes in store.py
          via -mg 'MyClass' -tc --via declares -tm     # all methods of MyClass
        """
        filename = os.path.basename(file_info.path)
        filepath_id = self.db_store.get_symbol_id(filename, 'filepath', file_info.path, None)
        filename_id = self.db_store.get_symbol_id(filename, 'filename', file_info.path, None)
        if not filepath_id or not filename_id:
            return

        self._link_class_declares(parse_result.classes, file_info.path, filepath_id, filename_id)

        for func in parse_result.functions:
            func_id = self.db_store.get_symbol_id(
                func.name, 'function', file_info.path, getattr(func, 'parent_name', None)
            )
            if func_id:
                self.db_store.insert_relationship(func_id, filepath_id, 'declares')
                self.db_store.insert_relationship(func_id, filename_id, 'declares')

        for imp in parse_result.imports:
            symbol_name = imp.name if imp.name else imp.module
            imp_id = self.db_store.get_symbol_id(symbol_name, 'import', file_info.path, None)
            if imp_id:
                self.db_store.insert_relationship(imp_id, filepath_id, 'declares')
                self.db_store.insert_relationship(imp_id, filename_id, 'declares')

        for glob in parse_result.globals:
            glob_id = self.db_store.get_symbol_id(glob.name, 'global', file_info.path, None)
            if glob_id:
                self.db_store.insert_relationship(glob_id, filepath_id, 'declares')
                self.db_store.insert_relationship(glob_id, filename_id, 'declares')

        self._link_heading_declares(
            getattr(parse_result, 'markdown_headings', []),
            file_info.path, filepath_id, filename_id,
        )

    def _store_relationships(self, file_info: DiscoveredFile, items, rel_type: str, get_parts) -> None:
        """Create pending relationships for a list of call or reference items.

        Args:
            file_info: File being indexed
            items: Iterable of call/reference data objects
            rel_type: Relationship type string ('calls' or 'references')
            get_parts: Callable returning (actor_type_raw, actor_parent, actor_name, target_name)
        """
        for item in items:
            actor_type_raw, actor_parent, actor_name, target_name = get_parts(item)
            if actor_type_raw in ('method', 'class'):
                actor_type = actor_type_raw
            else:
                actor_type = 'function'
            parent_name = actor_parent if actor_type_raw == 'method' else None

            symbol_id = self.db_store.get_symbol_id(actor_name, actor_type, file_info.path, parent_name)
            if symbol_id:
                self.db_store.insert_pending_relationship(
                    source_id=symbol_id,
                    target_name=target_name,
                    rel_type=rel_type,
                )

    def _store_markdown_headers(self, file_info: DiscoveredFile, parse_result) -> None:
        """Insert header symbols with hierarchical qualified names."""
        header_stack = []
        for heading in parse_result.markdown_headings:
            while header_stack and header_stack[-1][0] >= heading.level:
                header_stack.pop()

            ancestors = [text for _, text in header_stack]
            ancestors.append(heading.text)
            qualified_name = ' > '.join(ancestors)

            parent_name = header_stack[-1][1] if header_stack else None
            header_stack.append((heading.level, heading.text))

            self.db_store.insert_symbol(
                symbol_name=heading.text,
                symbol_type='header',
                file_path=file_info.path,
                line_number=heading.line_number,
                qualified_name=qualified_name,
                byte_offset=heading.byte_offset,
                byte_length=heading.byte_length,
                parent_name=parent_name,
                mtime=file_info.mtime,
                language=parse_result.language,
            )

    def _index_line_offsets(self, file_id: int, content: bytes) -> None:
        """Record byte offset of each line start for the given file.

        Called after symbol indexing for parsed files. O(file_size) — same
        content bytes already in memory from _index_file().

        Args:
            file_id: File ID (FK to files.id)
            content: Raw file bytes
        """
        offsets = []
        pos = 0
        for line_num, line in enumerate(content.splitlines(keepends=True), start=1):
            offsets.append((file_id, line_num, pos, len(line)))
            pos += len(line)
        self.db_store.upsert_line_offsets(file_id, offsets)

    def _upsert_raw_file(self, file_info: DiscoveredFile, *, oversized: bool = False) -> None:
        """Upsert a file record without symbol data (unparsed, oversized, or error).

        Args:
            file_info: File metadata
            oversized: If True, marks the file as oversized on insert; on update, the
                       existing oversized flag is preserved and parsed is not changed.
        """
        existing = self.db_store.get_file_by_path(file_info.path)
        if existing:
            if existing.get('language') == 'html':
                self.db_store.delete_symbols_by_file(file_info.path)
            self.db_store.update_file(
                file_id=existing['id'],
                size_bytes=file_info.size_bytes,
                mtime=file_info.mtime,
                parsed=None if oversized else False,
            )
        else:
            self.db_store.insert_file(
                path=file_info.path,
                size_bytes=file_info.size_bytes,
                mtime=file_info.mtime,
                parsed=False,
                oversized=oversized,
            )
