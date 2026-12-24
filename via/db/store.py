"""
SQLite-backed data access layer for the VIA index.

TLDR:
    Provides the DatabaseStore class, which wraps a SQLite connection and
    exposes CRUD operations for files, symbols, and relationships. Symbols are
    stored in a denormalized table (file_path inline) to allow zero-JOIN
    lookups via match(). Relationship resolution uses a two-pass strategy:
    insert_pending_relationship() during indexing, then
    resolve_pending_relationships() after all symbols exist. The @require_connection
    decorator enforces connection state; explicit begin/commit/rollback methods
    allow batching writes for performance.

Author: Drew Gutstein
------------------------------------------------------------------------------
$Id$

License: GPL-3.0
"""

import json
import os
import sqlite3
import time
import contextlib
import weakref
from dataclasses import asdict
from functools import wraps
from typing import Any, Callable, Dict, Iterator, List, Optional, TypeVar, Tuple

from ..core.match_record import MatchRecord, MatchRecordFactory
from ..core.playwright_source import APP_PATH, PILOT_CASES, PILOT_SPEC, read_app_source, source_digest
from ..core.types import MatchOp, SymbolType
from .evidence import TestEvidence
from .schema import (
    ALL_TABLES,
    CREATE_INDEXES,
    CREATE_LINE_OFFSETS_TABLE,
    CREATE_METADATA_TABLE,
    CREATE_SCHEMA_MIGRATIONS_TABLE,
    SCHEMA_VERSION,
)

F = TypeVar('F', bound=Callable[..., Any])


def test_runner_for_language(language: Optional[str]) -> str:
    """Return the legacy collector for an existing language-based test caller."""
    return 'vitest' if language in ('javascript', 'typescript') else 'pytest'


def require_connection(func: F) -> F:
    """Decorator that ensures database connection exists.

    Raises:
        RuntimeError: If database is not connected
    """
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        if not self.conn:
            raise RuntimeError("Database not connected")
        return func(self, *args, **kwargs)
    return wrapper  # type: ignore


class DatabaseStore:
    """Manages SQLite database for code index."""

    def __init__(self, db_path: str, index_root: str):
        """
        Initialize database store.

        Args:
            db_path: Path to SQLite database file
            index_root: Absolute path to the root directory being indexed
        """
        self.db_path = db_path
        self.index_root = os.path.abspath(index_root)
        self.conn: Optional[sqlite3.Connection] = None
        self._conn_finalizer: Optional[weakref.finalize] = None
        self._in_transaction = False
        self._record_factory = MatchRecordFactory()

    def connect(self) -> None:
        """Connect to database and enable foreign keys and WAL mode."""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._clear_conn_finalizer()
        self._conn_finalizer = weakref.finalize(
            self,
            self._close_connection_safely,
            self.conn,
        )
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys = ON;")
        # SQLite has autocommit off by default when using execute()
        self.conn.isolation_level = None  # Enable autocommit mode

    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
        self._clear_conn_finalizer()

    def __del__(self):
        """Best-effort cleanup for stores not explicitly closed by callers."""
        with contextlib.suppress(Exception):
            self.close()

    @staticmethod
    def _close_connection_safely(conn: sqlite3.Connection) -> None:
        """Best-effort close for leaked connections during object finalization."""
        with contextlib.suppress(Exception):
            conn.close()

    def _clear_conn_finalizer(self) -> None:
        """Detach any existing connection finalizer after explicit cleanup."""
        if self._conn_finalizer is not None and self._conn_finalizer.alive:
            self._conn_finalizer.detach()
        self._conn_finalizer = None

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, _exc_type, _exc_val, _exc_tb):
        """Context manager exit."""
        self.close()

    @staticmethod
    def _ensure_symbol_column(
        cursor: sqlite3.Cursor,
        column_name: str,
        column_type: str,
    ) -> bool:
        """Add a column to symbols if missing; return True when ALTER ran."""
        existing_cols = {
            row[1] for row in cursor.execute("PRAGMA table_info(symbols)")
        }
        if column_name not in existing_cols:
            cursor.execute(f"ALTER TABLE symbols ADD COLUMN {column_name} {column_type}")
            return True
        return False

    @staticmethod
    def _record_migration(cursor: sqlite3.Cursor, version: int, description: str) -> None:
        """Record an applied schema migration idempotently."""
        cursor.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at, description)"
            " VALUES (?, ?, ?)",
            (version, time.time(), description),
        )

    def _migrate_v4(self, cursor: sqlite3.Cursor) -> None:
        cursor.execute(CREATE_LINE_OFFSETS_TABLE)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_line_offsets_file ON line_offsets(file_id)"
        )
        self._record_migration(
            cursor, 4, "Add line_offsets table for -mL line slice queries"
        )

    def _migrate_v5(self, cursor: sqlite3.Cursor) -> None:
        # Only ALTER if symbols.mtime column doesn't already exist.
        # Fresh DBs have it from CREATE_SYMBOLS_TABLE; old DBs need ALTER.
        self._ensure_symbol_column(cursor, 'mtime', 'REAL')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_symbols_mtime ON symbols(mtime)"
        )
        self._record_migration(
            cursor, 5, "Add symbols.mtime for temporal query operators"
        )

    def _migrate_v6(self, cursor: sqlite3.Cursor) -> None:
        if self._ensure_symbol_column(cursor, 'language', 'TEXT'):
            # Backfill language from files table for existing rows
            cursor.execute(
                "UPDATE symbols SET language = ("
                "  SELECT f.language FROM files f WHERE f.path = symbols.file_path"
                ") WHERE language IS NULL"
            )
        self._ensure_symbol_column(cursor, 'symbol_subtype', 'TEXT')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_symbols_language ON symbols(language)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_symbols_subtype ON symbols(symbol_subtype)"
        )
        self._record_migration(
            cursor, 6, "Add symbols.language and symbols.symbol_subtype columns"
        )

    def _migrate_v7(self, cursor: sqlite3.Cursor) -> None:
        # test_runs itself is already created unconditionally via ALL_TABLES
        # (CREATE TABLE IF NOT EXISTS) — this just records the migration.
        self._record_migration(
            cursor, 7, "Add test_runs table for per-test coverage run metadata"
        )

    def _migrate_v8(self, cursor: sqlite3.Cursor) -> None:
        self._ensure_symbol_column(cursor, 'line_end', 'INTEGER')
        self._record_migration(
            cursor, 8, "Add symbols.line_end for lines-of-code sizing (coverage heatmap)"
        )

    def _migrate_v9(self, cursor: sqlite3.Cursor) -> None:
        # Per-language test data (ADR-29-5). Existing rows are Python by construction.
        cols = {row[1] for row in cursor.execute("PRAGMA table_info(test_runs)")}
        if 'language' not in cols:
            cursor.execute(
                "ALTER TABLE test_runs ADD COLUMN language TEXT NOT NULL DEFAULT 'python'"
            )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_test_runs_language ON test_runs(language)"
        )
        # Test symbols imported before v9 carry no language; they are all Python.
        cursor.execute(
            "UPDATE symbols SET language = 'python'"
            " WHERE symbol_type = 'test' AND language IS NULL"
        )
        self._record_migration(
            cursor, 9, "Add test_runs.language and per-language test symbol ownership"
        )

    def _migrate_v10(self, cursor: sqlite3.Cursor) -> None:
        cursor.execute("SAVEPOINT test_runner_ownership")
        try:
            # Take the write lock before inspecting columns so two upgraders serialize.
            self._record_migration(cursor, 10, "Add runner ownership to test runs and symbols")
            columns = {row[1] for row in cursor.execute("PRAGMA table_info(test_runs)")}
            if 'runner' not in columns:
                cursor.execute(
                    "ALTER TABLE test_runs ADD COLUMN runner TEXT NOT NULL DEFAULT 'pytest'"
                )
                cursor.execute(
                    "UPDATE test_runs SET runner = 'vitest'"
                    " WHERE language IN ('javascript', 'typescript')"
                )
            self._ensure_symbol_column(cursor, 'runner', 'TEXT')
            cursor.execute(
                "UPDATE symbols SET runner = CASE WHEN language IN ('javascript', 'typescript')"
                " THEN 'vitest' ELSE 'pytest' END WHERE symbol_type = 'test' AND runner IS NULL"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_test_runs_runner ON test_runs(runner)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_symbols_test_runner ON symbols(runner)"
                " WHERE symbol_type = 'test'"
            )
        except BaseException:
            cursor.execute("ROLLBACK TO test_runner_ownership")
            raise
        finally:
            cursor.execute("RELEASE test_runner_ownership")

    def _migrate_v11(self, cursor: sqlite3.Cursor) -> None:
        cursor.execute("SAVEPOINT test_run_details")
        try:
            self._record_migration(cursor, 11, "Add published result details and partial observations")
            columns = {row[1] for row in cursor.execute("PRAGMA table_info(test_runs)")}
            if 'details_json' not in columns:
                cursor.execute("ALTER TABLE test_runs ADD COLUMN details_json TEXT")
        except BaseException:
            cursor.execute("ROLLBACK TO test_run_details")
            raise
        finally:
            cursor.execute("RELEASE test_run_details")

    def _migrate_v12(self, cursor: sqlite3.Cursor) -> None:
        self._record_migration(cursor, 12, "Add durable typed test evidence")

    def _migrate_v13(self, cursor: sqlite3.Cursor) -> None:
        self._record_migration(cursor, 13, "Add document metadata and lookup tokens for element symbols")

    def _migrate_v14(self, cursor: sqlite3.Cursor) -> None:
        cursor.execute("SAVEPOINT indexed_file_revision")
        try:
            self._record_migration(cursor, 14, "Record the verified indexed revision of covered source files")
            if 'indexed_sha256' not in {row[1] for row in cursor.execute("PRAGMA table_info(files)")}:
                cursor.execute("ALTER TABLE files ADD COLUMN indexed_sha256 TEXT")
        except BaseException:
            cursor.execute("ROLLBACK TO indexed_file_revision")
            raise
        finally:
            cursor.execute("RELEASE indexed_file_revision")

    def _apply_schema_migrations(
        self,
        cursor: sqlite3.Cursor,
        current_version: int,
    ) -> None:
        """Apply incremental schema migrations newer than current_version."""
        migrations = (
            (4, self._migrate_v4),
            (5, self._migrate_v5),
            (6, self._migrate_v6),
            (7, self._migrate_v7),
            (8, self._migrate_v8),
            (9, self._migrate_v9),
            (10, self._migrate_v10),
            (11, self._migrate_v11),
            (12, self._migrate_v12),
            (13, self._migrate_v13),
            (14, self._migrate_v14),
        )
        for target_version, migrate_fn in migrations:
            if current_version < target_version:
                migrate_fn(cursor)

    @require_connection
    def initialize_schema(self) -> None:
        """Create all tables and indexes if they don't exist, applying migrations as needed."""
        cursor = self.conn.cursor()

        # Create core tables (metadata must exist first to read current version)
        cursor.execute(CREATE_METADATA_TABLE)
        cursor.execute(CREATE_SCHEMA_MIGRATIONS_TABLE)
        self._commit_if_needed()

        # Read current schema version (0 if fresh database)
        cursor.execute("SELECT value FROM metadata WHERE key = 'schema_version'")
        row = cursor.fetchone()
        current_version = int(row[0]) if row else 0

        # Create all tables (IF NOT EXISTS — safe for existing DBs)
        for table_sql in ALL_TABLES:
            cursor.execute(table_sql)

        # Create all indexes
        for index_sql in CREATE_INDEXES:
            cursor.execute(index_sql)

        # Apply incremental migrations for existing databases
        self._apply_schema_migrations(cursor, current_version)

        # Store metadata
        cursor.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
            ("index_root", self.index_root)
        )
        cursor.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
            ("schema_version", str(SCHEMA_VERSION))
        )

        # Record initial schema migration
        self._record_migration(cursor, SCHEMA_VERSION, "Initial schema")

        self._commit_if_needed()

    @require_connection
    def set_metadata(self, key: str, value: str) -> None:
        """Store a metadata key/value pair (replacing any existing value)."""
        self.conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)", (key, value)
        )
        self._commit_if_needed()

    def get_metadata(self, key: str) -> Optional[str]:
        """
        Get metadata value by key.

        Args:
            key: Metadata key

        Returns:
            Metadata value or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM metadata WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row[0] if row else None

    def _to_relative_path(self, abs_path: str) -> str:
        """
        Convert absolute path to relative path from index root.

        Args:
            abs_path: Absolute file path

        Returns:
            Relative path from index root
        """
        return os.path.relpath(abs_path, self.index_root)

    def _to_absolute_path(self, rel_path: str) -> str:
        """
        Convert relative path to absolute path.

        Args:
            rel_path: Relative path from index root

        Returns:
            Absolute file path
        """
        return os.path.join(self.index_root, rel_path)

    # File CRUD operations

    def insert_file(
        self,
        path: str,
        language: Optional[str] = None,
        size_bytes: Optional[int] = None,
        mtime: Optional[float] = None,
        parsed: bool = False,
        oversized: bool = False,
    ) -> int:
        """
        Insert a file record.

        Args:
            path: Absolute file path
            language: Programming language ('python', 'markdown', etc.)
            size_bytes: File size in bytes
            mtime: File modification time (timestamp)
            parsed: Whether file has been parsed
            oversized: Whether file exceeded size limit

        Returns:
            File ID
        """
        rel_path = self._to_relative_path(path)
        cursor = self.conn.cursor()

        cursor.execute(
            """
            INSERT INTO files (path, language, size_bytes, mtime, indexed_at, parsed, oversized)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (rel_path, language, size_bytes, mtime, time.time(), parsed, oversized)
        )
        self._commit_if_needed()
        return cursor.lastrowid

    def update_file(
        self,
        file_id: int,
        language: Optional[str] = None,
        size_bytes: Optional[int] = None,
        mtime: Optional[float] = None,
        parsed: Optional[bool] = None,
    ) -> None:
        """
        Update file record.

        Args:
            file_id: File ID
            language: Programming language
            size_bytes: File size in bytes
            mtime: File modification time
            parsed: Whether file has been parsed
        """
        updates = []
        params = []

        if language is not None:
            updates.append("language = ?")
            params.append(language)
        if size_bytes is not None:
            updates.append("size_bytes = ?")
            params.append(size_bytes)
        if mtime is not None:
            updates.append("mtime = ?")
            params.append(mtime)
        if parsed is not None:
            updates.append("parsed = ?")
            params.append(parsed)

        if not updates:
            return

        updates.append("indexed_at = ?")
        params.append(time.time())
        params.append(file_id)

        cursor = self.conn.cursor()
        cursor.execute(
            f"UPDATE files SET {', '.join(updates)} WHERE id = ?",
            params
        )
        self._commit_if_needed()

    def get_file_by_path(self, path: str) -> Optional[Dict[str, Any]]:
        """
        Get file record by path.

        Args:
            path: Absolute file path

        Returns:
            File record as dict or None if not found
        """
        rel_path = self._to_relative_path(path)
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM files WHERE path = ?", (rel_path,))
        row = cursor.fetchone()
        return dict(row) if row else None

    @require_connection
    def set_indexed_source_digest(self, file_id: int, digest: str | None) -> None:
        self.conn.execute("UPDATE files SET indexed_sha256 = ? WHERE id = ?", (digest, file_id))
        self._commit_if_needed()

    def get_current_playwright_source_digest(self) -> str | None:
        """Return proof only when the current app bytes match the indexed source revision."""
        indexed = self.get_file_by_path(os.path.join(self.index_root, APP_PATH)) or {}
        if not indexed.get('parsed') or not indexed.get('indexed_sha256'):
            return None
        digest = source_digest(read_app_source(self.index_root))
        return digest if digest == indexed['indexed_sha256'] else None

    def get_file_by_id(self, file_id: int) -> Optional[Dict[str, Any]]:
        """
        Get file record by ID.

        Args:
            file_id: File ID

        Returns:
            File record as dict or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM files WHERE id = ?", (file_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_all_files(self, parsed_only: bool = False) -> List[Dict[str, Any]]:
        """
        Get all file records.

        Args:
            parsed_only: If True, only return parsed files

        Returns:
            List of file records as dicts
        """
        cursor = self.conn.cursor()
        if parsed_only:
            cursor.execute("SELECT * FROM files WHERE parsed = 1")
        else:
            cursor.execute("SELECT * FROM files")
        return [dict(row) for row in cursor.fetchall()]

    def delete_file(self, file_id: int) -> None:
        """
        Delete file record (cascades to all entities).

        Args:
            file_id: File ID
        """
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM files WHERE id = ?", (file_id,))
        self._commit_if_needed()

    def delete_file_by_path(self, path: str) -> None:
        """
        Delete file record by path.

        Args:
            path: Absolute file path
        """
        rel_path = self._to_relative_path(path)
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM files WHERE path = ?", (rel_path,))
        self._commit_if_needed()

    def delete_file_completely(self, path: str) -> None:
        """Delete a file and all its symbols and relationships atomically.

        FK CASCADE on symbol_references handles relationship cleanup when symbols
        are deleted. Replaces the three-step delete pattern in WatchService._remove_file().

        Args:
            path: Absolute file path
        """
        rel_path = self._to_relative_path(path)
        # Symbols table stores absolute paths; files table stores relative paths.
        cursor = self.conn.cursor()
        cursor.execute("BEGIN")
        try:
            # Delete symbols — FK CASCADE removes dependent symbol_references rows
            cursor.execute("DELETE FROM symbols WHERE file_path = ?", (path,))
            if rel_path.replace(os.sep, '/') == APP_PATH:
                self._invalidate_playwright_app_measurements(cursor)
            # Delete file record (stored with relative path)
            cursor.execute("DELETE FROM files WHERE path = ?", (rel_path,))
            cursor.execute("COMMIT")
        except Exception:
            cursor.execute("ROLLBACK")
            raise

    # Line offset methods (Sprint 8)

    def upsert_line_offsets(
        self,
        file_id: int,
        offsets: List[tuple],
    ) -> None:
        """Insert or replace line byte offsets for a file (atomic).

        Deletes existing rows for file_id then bulk-inserts new ones.
        Safe to call within an outer transaction.

        Args:
            file_id: File ID (FK to files.id)
            offsets: List of (file_id, line_number, byte_offset, byte_length) tuples
        """
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM line_offsets WHERE file_id = ?", (file_id,))
        cursor.executemany(
            "INSERT INTO line_offsets (file_id, line_number, byte_offset, byte_length)"
            " VALUES (?, ?, ?, ?)",
            offsets,
        )
        self._commit_if_needed()

    def get_line_byte_range(
        self,
        file_path: str,
        abs_start: int,
        abs_end: int,
    ) -> tuple:
        """Return (byte_offset, byte_length) covering lines abs_start..abs_end inclusive.

        Line numbers are 1-based absolute file line numbers.
        Returns (0, 0) if the file or lines are not found in the index.

        Args:
            file_path: Absolute file path
            abs_start: First line number (1-based, inclusive)
            abs_end: Last line number (1-based, inclusive)

        Returns:
            (byte_offset, byte_length) tuple
        """
        rel_path = self._to_relative_path(file_path)
        row = self.conn.execute(
            """
            SELECT
                MIN(lo.byte_offset)                                         AS start_off,
                MAX(lo.byte_offset) + MAX(lo.byte_length) - MIN(lo.byte_offset) AS length
            FROM line_offsets lo
            JOIN files f ON lo.file_id = f.id
            WHERE f.path = ?
              AND lo.line_number BETWEEN ? AND ?
            """,
            (rel_path, abs_start, abs_end),
        ).fetchone()
        if not row or row[0] is None:
            return (0, 0)
        return (row[0], row[1])

    def get_line_count(self, file_path: str) -> int:
        """Return total indexed line count for a file.

        Used for resolving negative slice indices (last N lines).

        Args:
            file_path: Absolute file path

        Returns:
            Total line count, or 0 if file not indexed
        """
        rel_path = self._to_relative_path(file_path)
        row = self.conn.execute(
            """
            SELECT MAX(lo.line_number)
            FROM line_offsets lo
            JOIN files f ON lo.file_id = f.id
            WHERE f.path = ?
            """,
            (rel_path,),
        ).fetchone()
        return row[0] if row and row[0] else 0

    # Symbol CRUD operations

    def insert_symbol(
        self,
        symbol_name: str,
        symbol_type: str,
        file_path: str,
        line_number: int,
        qualified_name: str,
        byte_offset: Optional[int] = None,
        byte_length: Optional[int] = None,
        parent_name: Optional[str] = None,
        mtime: Optional[float] = None,
        language: Optional[str] = None,
        symbol_subtype: Optional[str] = None,
        line_end: Optional[int] = None,
        *,
        runner: Optional[str] = None,
    ) -> int:
        """
        Insert a symbol record into the denormalized symbols table.

        Args:
            symbol_name: Simple symbol name (e.g., 'save', 'User')
            symbol_type: Symbol type (method, class, function, filepath, filename, import, global)
            file_path: Relative file path
            line_number: Starting line number
            qualified_name: Fully qualified name (e.g., 'models.user.User.save')
            byte_offset: Byte offset in file (None for files)
            byte_length: Symbol byte length (None for files)
            parent_name: Parent class name for methods (None otherwise)
            mtime: File modification time (Unix timestamp) when symbol was indexed
            language: Source language ('python', 'javascript', 'typescript', 'markdown')
            symbol_subtype: Optional subtype ('interface', 'enum', 'arrow_function', etc.)
            line_end: Last line of the symbol's span (None if unknown) — used to
                derive lines-of-code for the coverage heatmap's leaf sizing
            runner: Owner of a synthetic test symbol, inferred for legacy callers

        Returns:
            Symbol ID
        """
        values = (symbol_name, symbol_type, file_path, line_number, line_end,
                  byte_offset, byte_length, qualified_name, parent_name, mtime,
                  language, symbol_subtype)
        insert = """
            INSERT INTO symbols (
                symbol_name, symbol_type, file_path, line_number, line_end,
                byte_offset, byte_length, qualified_name, parent_name, mtime,
                language, symbol_subtype, runner
            )
            """
        if symbol_type == 'test':
            runner = runner if runner is not None else test_runner_for_language(language)
            cursor = self.conn.execute(
                insert + """
                SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                WHERE NOT EXISTS (
                    SELECT 1 FROM test_runs WHERE test_id = ? AND runner <> ?
                ) AND NOT EXISTS (
                    SELECT 1 FROM symbols
                    WHERE symbol_type = 'test' AND symbol_name = ? AND runner <> ?
                )
                """,
                (*values, runner, symbol_name, runner, symbol_name, runner),
            )
            if not cursor.rowcount:
                raise sqlite3.IntegrityError("test symbol ID is already owned by another runner")
        else:
            cursor = self.conn.execute(
                insert + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)", values
            )
        self._commit_if_needed()
        return cursor.lastrowid

    def delete_symbols_by_file(self, file_path: str) -> None:
        """
        Delete all symbol records for a file.

        Args:
            file_path: Relative file path
        """
        rel_path = self._to_relative_path(file_path)
        browser_app = rel_path.replace(os.sep, '/') == APP_PATH
        transaction = self.index_document() if browser_app else contextlib.nullcontext()
        with transaction:
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM symbols WHERE file_path = ?", (file_path,))
            if browser_app:
                self._invalidate_playwright_app_measurements(cursor)
            cursor.execute(
                "DELETE FROM dom_documents WHERE file_id = (SELECT id FROM files WHERE path = ?)", (rel_path,),
            )
            self._commit_if_needed()

    @staticmethod
    def _invalidate_playwright_app_measurements(cursor: sqlite3.Cursor) -> None:
        """Keep the outcomes after replacing the symbol IDs that a pilot run measured."""
        cursor.execute(
            """UPDATE test_runs SET details_json = json_remove(
                   json_set(details_json, '$.browser_js', 'unavailable'), '$.browser_js_sha256'
               )
               WHERE runner = 'playwright' AND language = 'javascript'
                   AND CASE WHEN json_valid(details_json) THEN
                       json_extract(details_json, '$.browser_js') = 'measured'
                       AND json_extract(details_json, '$.spec_path') = ?
                       AND json_extract(details_json, '$.project') = 'chromium'
                       AND json_extract(details_json, '$.repeat_index') = 0
                       AND json_array_length(details_json, '$.title_path') = 2
                       AND EXISTS (
                           SELECT 1 FROM json_each(?) pilot WHERE
                               json_extract(pilot.value, '$[0]') = json_extract(details_json, '$.title_path[0]')
                               AND json_extract(pilot.value, '$[1]') = json_extract(details_json, '$.title_path[1]')
                       )
                   ELSE 0 END""",
            (PILOT_SPEC, json.dumps(list(PILOT_CASES))),
        )

    @require_connection
    def delete_dom_document(self, file_path: str) -> None:
        self.conn.execute("DELETE FROM symbols WHERE file_path = ? AND symbol_type = 'element'", (file_path,))
        self.conn.execute(
            "DELETE FROM dom_documents WHERE file_id = (SELECT id FROM files WHERE path = ?)",
            (self._to_relative_path(file_path),),
        )
        self._commit_if_needed()

    @require_connection
    def insert_dom_document(self, document: str, file_id: int, revision: str) -> None:
        self.conn.execute("INSERT INTO dom_documents VALUES (?, ?, ?)", (document, file_id, revision))
        self._commit_if_needed()

    @require_connection
    def insert_element_metadata(self, symbol_id: int, document: str, control: bool, tokens: tuple) -> None:
        self.conn.execute("INSERT INTO dom_elements VALUES (?, ?, ?)", (symbol_id, document, control))
        self.conn.executemany(
            "INSERT INTO element_tokens VALUES (?, ?, ?)", ((symbol_id, kind, value) for kind, value in tokens),
        )
        self._commit_if_needed()

    @require_connection
    def get_dom_inventory(self, document: str) -> dict | None:
        """Read the revision and its eligible occurrences from one SQLite snapshot."""
        rows = self.conn.execute(
            """SELECT d.revision, s.qualified_name AS target_key, s.symbol_name AS name, s.symbol_subtype AS tag,
                      s.line_number AS line, e.control
               FROM dom_documents d LEFT JOIN dom_elements e ON e.document = d.document
               LEFT JOIN symbols s ON s.id = e.symbol_id WHERE d.document = ? ORDER BY s.byte_offset""",
            (document,),
        ).fetchall()
        if not rows:
            return None
        return {'revision': rows[0]['revision'], 'elements': [
            {key: row[key] for key in ('target_key', 'name', 'tag', 'line', 'control')}
            for row in rows if row['target_key'] is not None
        ]}

    @require_connection
    def get_dom_id_target(self, document: str, revision: str, ident: str) -> str | None:
        key = f'{document}#{ident}'
        row = self.conn.execute(
            """SELECT s.qualified_name FROM dom_documents d
               JOIN dom_elements e ON e.document = d.document JOIN symbols s ON s.id = e.symbol_id
               WHERE d.document = ? AND d.revision = ? AND s.qualified_name = ?""",
            (document, revision, key),
        ).fetchone()
        return row[0] if row else None

    def count_symbols_by_file(self, file_path: str) -> int:
        """Count symbol records for a file (e.g. synthetic '<test>' entries)."""
        return self.conn.execute(
            "SELECT COUNT(*) FROM symbols WHERE file_path = ?",
            (file_path,)
        ).fetchone()[0]

    # Batch operations for performance

    @require_connection
    def begin_transaction(self, *, immediate: bool = False) -> None:
        """Begin a transaction."""
        self.conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN TRANSACTION")
        self._in_transaction = True

    @require_connection
    def commit_transaction(self) -> None:
        """Commit current transaction."""
        self.conn.commit()
        self._in_transaction = False

    @require_connection
    def rollback_transaction(self) -> None:
        """Rollback current transaction."""
        self.conn.rollback()
        self._in_transaction = False

    @contextlib.contextmanager
    @require_connection
    def index_document(self) -> Iterator[None]:
        """Keep the source symbols and HTML inventory together if a file fails to index."""
        self.conn.execute("SAVEPOINT index_document")
        outer_transaction = self._in_transaction
        self._in_transaction = True
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK TO index_document")
            raise
        finally:
            self.conn.execute("RELEASE index_document")
            self._in_transaction = outer_transaction

    def _commit_if_needed(self) -> None:
        """Commit if not in a transaction."""
        if not self._in_transaction and self.conn:
            self.conn.commit()

    @staticmethod
    def _build_match_where(
        symbol_type: Optional[SymbolType],
        match_op: MatchOp,
        pattern: str,
        case_sensitive: bool,
        negated: bool,
        match_qualified: bool,
        newerthan_seconds: Optional[float],
        olderthan_seconds: Optional[float],
        language: Optional[str],
        subtype: Optional[str],
    ) -> tuple:
        """Build WHERE clause and params for SQL-based match query."""
        where_parts: List[str] = []
        params: List[Any] = []

        if symbol_type is not None:
            where_parts.append("symbol_type = ?")
            params.append(symbol_type.value)

        base_column = "qualified_name" if match_qualified else "symbol_name"
        column = base_column
        if not case_sensitive:
            column = f"LOWER({base_column})"
            pattern = pattern.lower()
        if match_op.needs_escaping:
            pattern = pattern.replace("'", "''")
        comparison = f"{column} {match_op.sql_op} ?"
        params.append(pattern)
        if not match_qualified and symbol_type == SymbolType.ELEMENT:
            typed = "(CASE t.kind WHEN 'id' THEN '#' ELSE '.' END || t.value)"
            value_expr = "t.value"
            if not case_sensitive:
                typed, value_expr = f"LOWER({typed})", f"LOWER({value_expr})"
            comparison += (
                " OR (s.symbol_type = 'element' AND EXISTS (SELECT 1 FROM element_tokens t"
                f" WHERE t.symbol_id = s.id AND ({typed} {match_op.sql_op} ?"
                f" OR {value_expr} {match_op.sql_op} ?)))"
            )
            params.extend((pattern, pattern))
        not_prefix = "NOT " if negated else ""
        where_parts.append(f"{not_prefix}({comparison})")

        now = time.time()
        if newerthan_seconds is not None:
            where_parts.append("mtime > ?")
            params.append(now - newerthan_seconds)
        if olderthan_seconds is not None:
            where_parts.append("mtime < ?")
            params.append(now - olderthan_seconds)

        if language is not None:
            where_parts.append("s.language = ?")
            params.append(language)
        if subtype is not None:
            where_parts.append("s.symbol_subtype = ?")
            params.append(subtype)

        return ' AND '.join(where_parts), params

    @require_connection
    def match(
        self,
        symbol_type: Optional[SymbolType],
        match_op: MatchOp,
        pattern: str,
        case_sensitive: bool = True,
        limit: Optional[int] = None,
        match_qualified: bool = False,
        newerthan_seconds: Optional[float] = None,
        olderthan_seconds: Optional[float] = None,
        negated: bool = False,
        language: Optional[str] = None,
        subtype: Optional[str] = None,
        offset: Optional[int] = None,
    ) -> Iterator[MatchRecord]:
        """
        Match symbols using denormalized symbols table.

        Args:
            symbol_type: SymbolType enum value, or None to match all types
            match_op: MatchOp enum value
            pattern: Pattern to match (user provides wildcards/regex)
            case_sensitive: Whether matching is case-sensitive
            limit: Optional result limit (0 = unlimited, None = default 10)
            match_qualified: If True, match against qualified_name instead of symbol_name

        Yields:
            MatchRecord objects with complete position data and metadata

        Example:
            for result in db.match(SymbolType.METHOD, MatchOp.GLOB, '*save()'):
                print(f"{result.qualified_name} at byte {result.byte_offset}")
        """
        if symbol_type == SymbolType.ELEMENT and self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'element_tokens'"
        ).fetchone() is None:
            return  # Querying an older index remains supported before the next index refresh.

        # Handle REGEXP specially - use Python-side filtering
        # SQLite doesn't have native REGEXP support
        if match_op == MatchOp.REGEXP:
            yield from self._match_with_regex(
                symbol_type, pattern, case_sensitive, limit, match_qualified,
                newerthan_seconds=newerthan_seconds,
                olderthan_seconds=olderthan_seconds,
                negated=negated,
                language=language,
                subtype=subtype,
                offset=offset,
            )
            return

        where_clause, params = self._build_match_where(
            symbol_type, match_op, pattern, case_sensitive, negated,
            match_qualified, newerthan_seconds, olderthan_seconds, language, subtype,
        )

        # COUNT(*) OVER () is a window function: gives total matching rows before LIMIT.
        # This replaces the old pre-query aggregation in _get_match_metadata().
        # LEFT JOIN with aggregated inherits-from relationships populates base_classes
        # for ClassMatchRecord diagram rendering.
        query = f"""
            SELECT
                s.symbol_name,
                s.symbol_type,
                s.file_path,
                s.line_number,
                s.byte_offset,
                s.byte_length,
                s.qualified_name,
                s.parent_name,
                COUNT(*) OVER () as total_count,
                b.base_names,
                s.symbol_subtype
            FROM symbols s
            LEFT JOIN (
                SELECT sr.from_symbol_id,
                       GROUP_CONCAT(s2.symbol_name, ',') as base_names
                FROM symbol_references sr
                JOIN symbols s2 ON sr.to_symbol_id = s2.id
                WHERE sr.reference_type = 'inherits-from'
                GROUP BY sr.from_symbol_id
            ) b ON b.from_symbol_id = s.id
            WHERE {where_clause}
            ORDER BY s.file_path, s.line_number
        """

        # Apply OFFSET + LIMIT for --slice, or just LIMIT for -n
        if offset is not None:
            # --slice mode: OFFSET is the start index; limit 0 = unlimited (-1 in SQLite)
            sql_limit = limit if limit and limit > 0 else -1
            query += f"\nLIMIT {sql_limit} OFFSET {offset}"
        elif limit is not None and limit > 0:
            query += f"\nLIMIT {limit}"

        # Execute and yield results; total_count from window function drives limit warning
        cursor = self.conn.execute(query, params)
        for row in cursor:
            row_dict = {
                'symbol_name': row[0],
                'symbol_type': row[1],
                'file_path': row[2],
                'line_number': row[3],
                'byte_offset': row[4],
                'byte_length': row[5],
                'qualified_name': row[6],
                'parent_name': row[7],
                'base_names': row[9],
                'symbol_subtype': row[10],
            }
            yield self._record_factory.create_from_row(row_dict, {'total_matches': row[8]})

    def _match_with_regex(
        self,
        symbol_type: Optional[SymbolType],
        pattern: str,
        case_sensitive: bool,
        limit: Optional[int],
        match_qualified: bool,
        newerthan_seconds: Optional[float] = None,
        olderthan_seconds: Optional[float] = None,
        negated: bool = False,
        language: Optional[str] = None,
        subtype: Optional[str] = None,
        offset: Optional[int] = None,
    ) -> Iterator[MatchRecord]:
        """Match using Python regex instead of SQL REGEXP.

        SQLite doesn't have native REGEXP support, so we:
        1. Query all symbols of the type (fast, uses index)
        2. Apply regex filtering in Python during iteration
        3. Stream results for O(1) memory

        Args:
            symbol_type: SymbolType to filter by, or None for all
            pattern: Regex pattern to match
            case_sensitive: Whether matching is case-sensitive
            limit: Optional result limit
            match_qualified: If True, match against qualified_name

        Yields:
            MatchRecord objects matching the regex
        """
        import re

        # Compile regex pattern (will raise re.error if invalid)
        flags = 0 if case_sensitive else re.IGNORECASE
        regex = re.compile(pattern, flags)

        # Build query for type filter only (no pattern in SQL)
        where_parts: List[str] = []
        params: List[Any] = []

        if symbol_type is not None:
            where_parts.append("symbol_type = ?")
            params.append(symbol_type.value)

        # Temporal filters
        now = time.time()
        if newerthan_seconds is not None:
            where_parts.append("mtime > ?")
            params.append(now - newerthan_seconds)
        if olderthan_seconds is not None:
            where_parts.append("mtime < ?")
            params.append(now - olderthan_seconds)

        # Language and subtype filters
        if language is not None:
            where_parts.append("s.language = ?")
            params.append(language)
        if subtype is not None:
            where_parts.append("s.symbol_subtype = ?")
            params.append(subtype)

        where_clause = ' AND '.join(where_parts) if where_parts else "1=1"

        # Query all symbols of type, with base class names for diagram support
        query = f"""
            SELECT
                s.symbol_name,
                s.symbol_type,
                s.file_path,
                s.line_number,
                s.byte_offset,
                s.byte_length,
                s.qualified_name,
                s.parent_name,
                b.base_names,
                s.symbol_subtype, s.id
            FROM symbols s
            LEFT JOIN (
                SELECT sr.from_symbol_id,
                       GROUP_CONCAT(s2.symbol_name, ',') as base_names
                FROM symbol_references sr
                JOIN symbols s2 ON sr.to_symbol_id = s2.id
                WHERE sr.reference_type = 'inherits-from'
                GROUP BY sr.from_symbol_id
            ) b ON b.from_symbol_id = s.id
            WHERE {where_clause}
            ORDER BY s.file_path, s.line_number
        """

        cursor = self.conn.execute(query, params)
        count = 0
        skipped = 0
        skip_count = offset or 0

        for row in cursor:
            # Get the value to match against
            match_value = row[6] if match_qualified else row[0]  # qualified_name or symbol_name

            # Apply regex filter (negated=True inverts the match)
            matched = regex.search(match_value) is not None
            if not matched and not match_qualified and symbol_type == SymbolType.ELEMENT:
                tokens = self.conn.execute(
                    "SELECT kind, value FROM element_tokens WHERE symbol_id = ?", (row[10],),
                )
                matched = any(regex.search(value) or regex.search(('#' if kind == 'id' else '.') + value)
                              for kind, value in tokens)
            if matched != negated:
                # Apply offset (skip first N matching results)
                if skipped < skip_count:
                    skipped += 1
                    continue
                row_dict = {
                    'symbol_name': row[0],
                    'symbol_type': row[1],
                    'file_path': row[2],
                    'line_number': row[3],
                    'byte_offset': row[4],
                    'byte_length': row[5],
                    'qualified_name': row[6],
                    'parent_name': row[7],
                    'base_names': row[8],
                    'symbol_subtype': row[9],
                }
                yield self._record_factory.create_from_row(row_dict)
                count += 1

                # Check limit
                if limit is not None and 0 < limit <= count:
                    break

    @require_connection
    def get_symbol_id(
        self,
        name: str,
        symbol_type: str,
        file_path: str,
        parent_name: Optional[str] = None,
    ) -> Optional[int]:
        """Return the id of a symbol by its identity fields, or None if not found.

        Args:
            name: Symbol name
            symbol_type: Symbol type string (e.g. 'function', 'method')
            file_path: Absolute file path
            parent_name: Parent class/function name for methods and nested symbols

        Returns:
            Symbol id, or None if not found
        """
        cursor = self.conn.execute(
            """SELECT id FROM symbols
               WHERE symbol_name = ? AND symbol_type = ? AND file_path = ?
               AND (parent_name = ? OR (parent_name IS NULL AND ? IS NULL))
               LIMIT 1""",
            (name, symbol_type, file_path, parent_name, parent_name),
        )
        row = cursor.fetchone()
        return row[0] if row else None

    def count_symbols(self) -> int:
        """Count total symbols in database.

        Returns:
            Total number of symbols
        """
        cursor = self.conn.execute("SELECT COUNT(*) FROM symbols")
        row = cursor.fetchone()
        return row[0] if row else 0

    def count_files(self) -> int:
        """Count unique files in database.

        Returns:
            Number of unique files
        """
        cursor = self.conn.execute("SELECT COUNT(DISTINCT file_path) FROM symbols")
        row = cursor.fetchone()
        return row[0] if row else 0

    def count_by_type(self) -> Dict[str, int]:
        """Count symbols by type, including markdown headers."""
        cursor = self.conn.execute(
            "SELECT symbol_type, COUNT(*) FROM symbols GROUP BY symbol_type ORDER BY COUNT(*) DESC"
        )
        counts = {row[0]: row[1] for row in cursor.fetchall()}
        # Normalize: always include 'header' (markdown)
        if 'header' not in counts:
            counts['header'] = 0
        return counts

    def top_files_by_symbols(self, limit: int = 10) -> List[tuple]:
        """Get files with most symbols.

        Args:
            limit: Maximum number of files to return

        Returns:
            List of (file_path, count) tuples
        """
        cursor = self.conn.execute(
            "SELECT file_path, COUNT(*) as cnt FROM symbols "
            "GROUP BY file_path ORDER BY cnt DESC LIMIT ?",
            (limit,)
        )
        return [(row[0], row[1]) for row in cursor.fetchall()]

    # =========================================================================
    # Relationship Methods (Sprint 5)
    # =========================================================================

    @require_connection
    def insert_relationship(
        self,
        source_id: int,
        target_id: int,
        rel_type: str
    ) -> int:
        """Insert a relationship between two symbols.

        Args:
            source_id: ID of the source symbol
            target_id: ID of the target symbol
            rel_type: Type of relationship (e.g., 'inherits-from', 'calls')

        Returns:
            ID of the inserted relationship
        """
        cursor = self.conn.execute(
            """INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type)
               VALUES (?, ?, ?)""",
            (source_id, target_id, rel_type)
        )
        return cursor.lastrowid

    @require_connection
    def insert_pending_relationship(
        self,
        source_id: int,
        target_name: str,
        rel_type: str
    ) -> int:
        """Insert a pending relationship (target not yet resolved).

        Used in two-pass indexing when the target symbol may not exist yet.

        Args:
            source_id: ID of the source symbol
            target_name: Name of the target symbol (to be resolved later)
            rel_type: Type of relationship

        Returns:
            ID of the inserted pending relationship
        """
        cursor = self.conn.execute(
            """INSERT INTO pending_relationships (source_id, target_name, rel_type)
               VALUES (?, ?, ?)""",
            (source_id, target_name, rel_type)
        )
        return cursor.lastrowid

    @require_connection
    def resolve_pending_relationships(self) -> int:
        """Resolve pending relationships after all symbols have been indexed.

        For each pending relationship, tries to find the target symbol by name
        and creates a resolved relationship if found. For imports, creates
        module symbols for external modules. Cleans up pending entries.

        Returns:
            Number of relationships resolved
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id, source_id, target_name, rel_type FROM pending_relationships"
        )
        pending = cursor.fetchall()

        resolved_count = 0
        for row in pending:
            pending_id, source_id, target_name, rel_type = row

            # Try to find target symbol by name, preferring definitions
            # (class/function/method/global) over import symbols to ensure
            # relationships point to the actual definition.
            target_cursor = self.conn.execute(
                """SELECT id FROM symbols WHERE symbol_name = ?
                   ORDER BY CASE symbol_type
                       WHEN 'class' THEN 0
                       WHEN 'function' THEN 1
                       WHEN 'method' THEN 2
                       WHEN 'global' THEN 3
                       WHEN 'module' THEN 4
                       ELSE 5
                   END
                   LIMIT 1""",
                (target_name,)
            )
            target_row = target_cursor.fetchone()

            if target_row:
                # Create resolved relationship
                self.insert_relationship(source_id, target_row[0], rel_type)
                resolved_count += 1
            elif rel_type == 'imports':
                # Check if the target name corresponds to a project file.
                # E.g. target_name 'module_a' -> 'module_a.py' or 'module_a/__init__.py'
                rel_path_base = target_name.replace('.', '/')
                potentials = (f"{rel_path_base}.py", f"{rel_path_base}/__init__.py")
                
                file_cursor = self.conn.execute(
                    """SELECT id, file_path FROM symbols 
                       WHERE symbol_type = 'filepath' AND qualified_name IN (?, ?) 
                       LIMIT 1""",
                    potentials
                )
                project_file_row = file_cursor.fetchone()
                
                if project_file_row:
                    filepath_symbol_id, absolute_file_path = project_file_row
                    
                    # Get or create module symbol with correct project file_path
                    cursor = self.conn.execute(
                        "SELECT id FROM symbols WHERE symbol_name = ? AND symbol_type = 'module' LIMIT 1",
                        (target_name,)
                    )
                    row = cursor.fetchone()
                    if row:
                        module_id = row[0]
                        # If existing module was external, update it
                        self.conn.execute(
                            "UPDATE symbols SET file_path = ? WHERE id = ? AND file_path = '<external>'",
                            (absolute_file_path, module_id)
                        )
                    else:
                        cursor = self.conn.execute(
                            """INSERT INTO symbols
                               (symbol_name, symbol_type, file_path, line_number, qualified_name)
                               VALUES (?, 'module', ?, 0, ?)""",
                            (target_name, absolute_file_path, target_name)
                        )
                        module_id = cursor.lastrowid
                    
                    # Create declares relationships to filename and filepath symbols
                    filename_cursor = self.conn.execute(
                        "SELECT id FROM symbols WHERE symbol_type = 'filename' AND file_path = ? LIMIT 1",
                        (absolute_file_path,)
                    )
                    filename_row = filename_cursor.fetchone()
                    
                    self.insert_relationship(module_id, filepath_symbol_id, 'declares')
                    if filename_row:
                        self.insert_relationship(module_id, filename_row[0], 'declares')
                    
                    self.insert_relationship(source_id, module_id, rel_type)
                    resolved_count += 1
                else:
                    # For external imports, create/get default module symbol
                    module_id = self._get_or_create_module_symbol(target_name)
                    if module_id:
                        self.insert_relationship(source_id, module_id, rel_type)
                        resolved_count += 1
            elif rel_type == 'inherits-from':
                # External base classes/interfaces are still useful relationship anchors.
                class_id = self._get_or_create_external_class_symbol(target_name)
                if class_id:
                    self.insert_relationship(source_id, class_id, rel_type)
                    resolved_count += 1

            # Delete pending entry (resolved or not)
            self.conn.execute(
                "DELETE FROM pending_relationships WHERE id = ?",
                (pending_id,)
            )

        return resolved_count

    def _get_or_create_module_symbol(self, module_name: str) -> int:
        """Get or create a module symbol for external modules.

        Args:
            module_name: Name of the module (e.g., 'os', 'typing')

        Returns:
            Symbol ID of the module
        """
        # Check if module symbol already exists
        cursor = self.conn.execute(
            "SELECT id FROM symbols WHERE symbol_name = ? AND symbol_type = 'module' LIMIT 1",
            (module_name,)
        )
        row = cursor.fetchone()
        if row:
            return row[0]

        # Create new module symbol for external module
        cursor = self.conn.execute(
            """INSERT INTO symbols
               (symbol_name, symbol_type, file_path, line_number, qualified_name)
               VALUES (?, 'module', '<external>', 0, ?)""",
            (module_name, module_name)
        )
        return cursor.lastrowid

    def _get_or_create_external_class_symbol(self, class_name: str) -> int:
        """Get or create an external class-like symbol for unresolved inheritance targets."""
        cursor = self.conn.execute(
            "SELECT id FROM symbols WHERE symbol_name = ? AND symbol_type IN ('class', 'external_class') LIMIT 1",
            (class_name,)
        )
        row = cursor.fetchone()
        if row:
            return row[0]

        cursor = self.conn.execute(
            """INSERT INTO symbols
               (symbol_name, symbol_type, file_path, line_number, qualified_name, symbol_subtype)
               VALUES (?, 'external_class', '<external>', 0, ?, 'external')""",
            (class_name, class_name)
        )
        return cursor.lastrowid

    @staticmethod
    def _add_pattern_clause(
        where_parts: List[str],
        params: List[Any],
        column: str,
        raw_pattern: Optional[str],
        match_op: MatchOp,
        case_sensitive: bool,
        negated: bool = False,
    ) -> None:
        """Append a pattern-matching WHERE clause if *raw_pattern* is non-trivial."""
        if not raw_pattern or raw_pattern == '*':
            return
        col = column
        pat = raw_pattern
        if not case_sensitive:
            col = f"LOWER({column})"
            pat = pat.lower()
        not_prefix = "NOT " if negated else ""
        where_parts.append(f"{not_prefix}{col} {match_op.sql_op} ?")
        params.append(pat)

    @staticmethod
    def _is_import_file_type(relationship_type: str, symbol_type: Optional[str]) -> bool:
        """Return True when an imports query filters on filepath/filename symbols."""
        return relationship_type == 'imports' and symbol_type in ('filepath', 'filename')

    @staticmethod
    def _normalize_declares_direction(
        relationship_type: str,
        subject_pattern: Optional[str],
        object_pattern: Optional[str],
        subject_type: Optional[str],
        object_type: Optional[str],
        subject_qualified: bool,
        object_qualified: bool,
        subject_negated: bool,
        object_negated: bool,
        invert: bool,
    ) -> Tuple[
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[str],
        bool,
        bool,
        bool,
        bool,
        bool,
    ]:
        """Swap subject/object parameters when a declares query puts container on subject side."""
        if relationship_type == 'declares':
            container_types = {'file', 'class', 'filepath', 'filename'}
            subject_is_container = subject_type in container_types
            object_is_container = object_type in container_types
            if subject_is_container and not object_is_container:
                return (
                    object_pattern,
                    subject_pattern,
                    object_type,
                    subject_type,
                    object_qualified,
                    subject_qualified,
                    object_negated,
                    subject_negated,
                    not invert,
                )
        return (
            subject_pattern,
            object_pattern,
            subject_type,
            object_type,
            subject_qualified,
            object_qualified,
            subject_negated,
            object_negated,
            invert,
        )

    @staticmethod
    def _add_result_names_clause(
        where_parts: List[str],
        params: List[Any],
        alias: str,
        qualified: bool,
        result_names: Optional[List[str]],
    ) -> None:
        """Append an IN (...) filter on the returned symbol name when result_names is given."""
        if result_names is None:
            return
        result_col = f"{alias}.qualified_name" if qualified else f"{alias}.symbol_name"
        if result_names:
            placeholders = ", ".join("?" for _ in result_names)
            where_parts.append(f"{result_col} IN ({placeholders})")
            params.extend(result_names)
        else:
            where_parts.append("1=0")

    @staticmethod
    def _add_temporal_clauses(
        where_parts: List[str],
        params: List[Any],
        alias: str,
        newerthan_seconds: Optional[float],
        olderthan_seconds: Optional[float],
    ) -> None:
        """Append mtime bounds on the returned symbol alias."""
        now = time.time()
        if newerthan_seconds is not None:
            where_parts.append(f"{alias}.mtime > ?")
            params.append(now - newerthan_seconds)
        if olderthan_seconds is not None:
            where_parts.append(f"{alias}.mtime < ?")
            params.append(now - olderthan_seconds)

    @staticmethod
    def _add_object_type_clause(
        where_parts: List[str],
        params: List[Any],
        relationship_type: str,
        object_type: Optional[str],
        object_alias: str,
    ) -> None:
        """Append the symbol_type filter clause for the object side of a relationship."""
        if object_type == 'class':
            where_parts.append("(t.symbol_type = ? OR t.symbol_type = 'external_class')")
            params.append(object_type)
        elif relationship_type == 'imports' and object_type == 'import':
            where_parts.append("(t.symbol_type = 'import' OR t.symbol_type = 'module')")
        elif object_type:
            where_parts.append(f"{object_alias}.symbol_type = ?")
            params.append(object_type)

    @classmethod
    def _resolve_positive_joins(
        cls,
        relationship_type: str,
        subject_type: Optional[str],
        object_type: Optional[str],
        invert: bool,
    ) -> Tuple[List[str], str, str, str, str]:
        """Build JOIN clauses and resolve aliases for positive relationship queries."""
        joins = [
            "JOIN symbols s ON r.from_symbol_id = s.id",
            "JOIN symbols t ON r.to_symbol_id = t.id",
        ]
        subject_alias = "s"
        if cls._is_import_file_type(relationship_type, subject_type):
            joins.append("JOIN symbol_references rs ON rs.from_symbol_id = s.id AND rs.reference_type = 'declares'")
            joins.append("JOIN symbols fs ON rs.to_symbol_id = fs.id")
            subject_alias = "fs"

        object_alias = "t"
        if cls._is_import_file_type(relationship_type, object_type):
            joins.append("JOIN symbol_references rt ON rt.from_symbol_id = t.id AND rt.reference_type = 'declares'")
            joins.append("JOIN symbols ft ON rt.to_symbol_id = ft.id")
            object_alias = "ft"

        select_from = object_alias if invert else subject_alias
        anchor_alias = subject_alias if invert else object_alias
        return joins, select_from, subject_alias, object_alias, anchor_alias

    @staticmethod
    def _format_relationship_select(
        alias: str,
        anchor_mtime_expr: str,
        from_clause: str,
        where_clause: str,
        include_symbol_id: bool = False,
        include_order_limit: bool = False,
    ) -> str:
        """Format the standard relationship SELECT query with base_names LEFT JOIN."""
        symbol_id_col = f",\n                {alias}.id AS symbol_id" if include_symbol_id else ""
        tail_clause = (
            f"\n            ORDER BY {alias}.file_path, {alias}.line_number\n            LIMIT ?"
            if include_order_limit
            else ""
        )
        return f"""
            SELECT
                {alias}.symbol_name,
                {alias}.symbol_type,
                {alias}.file_path,
                {alias}.line_number,
                {alias}.byte_offset,
                {alias}.byte_length,
                {alias}.qualified_name,
                {alias}.parent_name,
                {alias}.mtime,
                {anchor_mtime_expr} AS anchor_mtime,
                b.base_names{symbol_id_col}
            FROM {from_clause}
            LEFT JOIN (
                SELECT sr2.from_symbol_id,
                       GROUP_CONCAT(s2.symbol_name, ',') as base_names
                FROM symbol_references sr2
                JOIN symbols s2 ON sr2.to_symbol_id = s2.id
                WHERE sr2.reference_type = 'inherits-from'
                GROUP BY sr2.from_symbol_id
            ) b ON b.from_symbol_id = {alias}.id
            WHERE {where_clause}{tail_clause}
        """

    def _yield_relationship_records(
        self,
        cursor: sqlite3.Cursor,
    ) -> Iterator[MatchRecord]:
        """Yield MatchRecord objects from standard relationship query rows."""
        for row in cursor:
            row_dict = {
                'symbol_name': row[0],
                'symbol_type': row[1],
                'file_path': row[2],
                'line_number': row[3],
                'byte_offset': row[4],
                'byte_length': row[5],
                'qualified_name': row[6],
                'parent_name': row[7],
                'mtime': row[8],
                'base_names': row[10],
            }
            record = self._record_factory.create_from_row(row_dict)
            record.anchor_mtime = row[9]
            yield record

    def _playwright_edge_visibility(self, source_alias: str, edge_alias: str) -> tuple[str, list]:
        """Admit app.js pilot edges only with matching live, index and published revisions."""
        version = self.get_metadata('schema_version') or '0'
        if version.isdigit() and int(version) < 10:
            return '1=1', []  # These schemas predate Playwright ownership.

        path = os.path.join(self.index_root, APP_PATH)
        outside_pilot = f"""{source_alias}.file_path IS NOT ? OR NOT EXISTS (
            SELECT 1 FROM symbols browser_test WHERE browser_test.id = {edge_alias}.to_symbol_id
                AND browser_test.symbol_type = 'test' AND browser_test.runner = 'playwright'
        )"""
        digest = self.get_current_playwright_source_digest()
        if digest is None:
            return f'({outside_pilot})', [path]

        fresh_pilot = f"""EXISTS (
            SELECT 1 FROM files f
            JOIN symbols browser_test ON browser_test.id = {edge_alias}.to_symbol_id
            JOIN test_runs tr ON tr.runner = browser_test.runner AND tr.test_id = browser_test.qualified_name
            WHERE f.path = ? AND f.parsed = 1 AND f.indexed_sha256 = ?
                AND tr.runner = 'playwright' AND tr.language = 'javascript'
                AND CASE WHEN json_valid(tr.details_json) THEN
                    json_extract(tr.details_json, '$.browser_js') = 'measured'
                    AND json_extract(tr.details_json, '$.browser_js_sha256') = ?
                ELSE 0 END
        )"""
        return f'({outside_pilot} OR {fresh_pilot})', [path, APP_PATH, digest, digest]

    def _build_positive_relationship_parts(
        self,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        subject_parent_pattern: Optional[str] = None,
        invert: bool = False,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        result_names: Optional[List[str]] = None,
    ) -> Tuple[List[str], str, str, str, List[Any]]:
        """Build JOINs, WHERE clause, aliases, and params for positive relationship queries."""
        (
            subject_pattern,
            object_pattern,
            subject_type,
            object_type,
            subject_qualified,
            object_qualified,
            subject_negated,
            object_negated,
            invert,
        ) = self._normalize_declares_direction(
            relationship_type,
            subject_pattern,
            object_pattern,
            subject_type,
            object_type,
            subject_qualified,
            object_qualified,
            subject_negated,
            object_negated,
            invert,
        )

        where_parts = ["r.reference_type = ?"]
        params: List[Any] = [relationship_type]
        if relationship_type == 'covered-by':
            visibility, visibility_params = self._playwright_edge_visibility('s', 'r')
            where_parts.append(visibility)
            params.extend(visibility_params)

        joins, select_from, subject_alias, object_alias, anchor_alias = (
            self._resolve_positive_joins(
                relationship_type, subject_type, object_type, invert
            )
        )

        subject_col = f"{subject_alias}.qualified_name" if subject_qualified else f"{subject_alias}.symbol_name"
        object_col = f"{object_alias}.qualified_name" if object_qualified else f"{object_alias}.symbol_name"
        self._add_pattern_clause(where_parts, params, subject_col, subject_pattern, match_op, case_sensitive, subject_negated)
        self._add_pattern_clause(where_parts, params, object_col, object_pattern, match_op, case_sensitive, object_negated)

        result_qualified = object_qualified if invert else subject_qualified
        self._add_result_names_clause(where_parts, params, select_from, result_qualified, result_names)

        if subject_type:
            where_parts.append(f"{subject_alias}.symbol_type = ?")
            params.append(subject_type)

        self._add_pattern_clause(where_parts, params, "s.parent_name", subject_parent_pattern, match_op, case_sensitive)
        self._add_object_type_clause(where_parts, params, relationship_type, object_type, object_alias)
        self._add_temporal_clauses(where_parts, params, select_from, result_newerthan_seconds, result_olderthan_seconds)

        return joins, " AND ".join(where_parts), select_from, anchor_alias, params

    def _build_negative_not_exists_clause(
        self,
        relationship_type: str,
        object_pattern: Optional[str],
        subject_type: Optional[str],
        object_type: Optional[str],
        match_op: MatchOp,
        case_sensitive: bool,
        invert_join: bool,
        object_negated: bool,
        object_qualified: bool,
    ) -> Tuple[str, List[Any]]:
        """Build the NOT EXISTS subquery clause and params for negative relationship queries."""
        is_subject_file = self._is_import_file_type(relationship_type, subject_type)
        is_object_file = self._is_import_file_type(relationship_type, object_type)

        sub_joins: List[str] = []
        sub_params: List[Any] = [relationship_type]
        if is_subject_file:
            sub_table = "symbol_references rs"
            sub_joins.extend([
                "JOIN symbols s_imp ON rs.from_symbol_id = s_imp.id AND s_imp.symbol_type = 'import'",
                "JOIN symbol_references r ON r.from_symbol_id = s_imp.id AND r.reference_type = ?",
                "JOIN symbols t ON r.to_symbol_id = t.id",
            ])
            sub_where = ["rs.to_symbol_id = s.id AND rs.reference_type = 'declares'"]
        else:
            sub_table = "symbol_references r"
            if invert_join:
                sub_anchor = "r.to_symbol_id = s.id"
                sub_joins.append("JOIN symbols t ON r.from_symbol_id = t.id")
            else:
                sub_anchor = "r.from_symbol_id = s.id"
                sub_joins.append("JOIN symbols t ON r.to_symbol_id = t.id")
            sub_where = [sub_anchor, "r.reference_type = ?"]

        object_alias = "t"
        if is_object_file:
            sub_joins.append("JOIN symbol_references rt ON rt.from_symbol_id = t.id AND rt.reference_type = 'declares'")
            sub_joins.append("JOIN symbols ft ON rt.to_symbol_id = ft.id")
            object_alias = "ft"

        self._add_object_type_clause(sub_where, sub_params, relationship_type, object_type, object_alias)

        object_col = f"{object_alias}.qualified_name" if object_qualified else f"{object_alias}.symbol_name"
        self._add_pattern_clause(sub_where, sub_params, object_col, object_pattern, match_op, case_sensitive, object_negated)
        if relationship_type == 'covered-by':
            source_alias = 't' if invert_join else 's'
            visibility, visibility_params = self._playwright_edge_visibility(source_alias, 'r')
            sub_where.append(visibility)
            sub_params.extend(visibility_params)

        not_exists_clause = (
            f"NOT EXISTS (SELECT 1 FROM {sub_table} "
            f"{' '.join(sub_joins)} "
            f"WHERE {' AND '.join(sub_where)})"
        )
        return not_exists_clause, sub_params

    def _build_negative_relationship_parts(
        self,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        invert_join: bool = False,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        result_names: Optional[List[str]] = None,
    ) -> Tuple[str, List[Any]]:
        """Build outer WHERE clause and params for negative (--sans) relationship queries."""
        outer_where: List[str] = []
        outer_params: List[Any] = []

        if subject_type:
            outer_where.append("s.symbol_type = ?")
            outer_params.append(subject_type)

        subject_col = "s.qualified_name" if subject_qualified else "s.symbol_name"
        self._add_pattern_clause(outer_where, outer_params, subject_col, subject_pattern, match_op, case_sensitive, subject_negated)
        self._add_result_names_clause(outer_where, outer_params, "s", subject_qualified, result_names)
        self._add_temporal_clauses(outer_where, outer_params, "s", result_newerthan_seconds, result_olderthan_seconds)

        not_exists_clause, sub_params = self._build_negative_not_exists_clause(
            relationship_type=relationship_type,
            object_pattern=object_pattern,
            subject_type=subject_type,
            object_type=object_type,
            match_op=match_op,
            case_sensitive=case_sensitive,
            invert_join=invert_join,
            object_negated=object_negated,
            object_qualified=object_qualified,
        )
        outer_where.append(not_exists_clause)

        where_clause = " AND ".join(outer_where) if outer_where else "1=1"
        return where_clause, outer_params + sub_params

    @require_connection
    def query_relationships(
        self,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        subject_parent_pattern: Optional[str] = None,
        invert: bool = False,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        limit: int = 100,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        result_names: Optional[List[str]] = None,
    ) -> Iterator[MatchRecord]:
        """Query symbols by relationship.

        When invert=False (default):
            Returns subjects that have the relationship TO objects matching pattern.
            Example: Find classes that inherit from 'BaseClass'

        When invert=True:
            Returns targets that have the relationship FROM subjects matching pattern.
            Example: Find what 'ChildClass' inherits from

        Args:
            relationship_type: Type of relationship (e.g., 'inherits-from')
            subject_pattern: Pattern to filter subject symbols
            object_pattern: Pattern to filter object (target) symbols
            subject_type: Symbol type filter for subjects
            object_type: Symbol type filter for objects
            subject_parent_pattern: Pattern to filter subject's parent_name (e.g. class name for methods)
            invert: If True, swap subject/object in query
            match_op: Match operator for pattern matching
            case_sensitive: Whether pattern matching is case-sensitive
            limit: Maximum results to return
            result_newerthan_seconds: Filter returned symbols to symbols newer than N seconds ago
            result_olderthan_seconds: Filter returned symbols to symbols older than N seconds ago
            subject_negated: If True, negate subject match pattern
            object_negated: If True, negate object match pattern
            subject_qualified: If True, match subject against qualified_name
            object_qualified: If True, match object against qualified_name
            result_names: Optional list of names to filter returned symbols

        Yields:
            MatchRecord objects for matching symbols
        """
        joins, where_clause, select_from, anchor_alias, params = (
            self._build_positive_relationship_parts(
                relationship_type=relationship_type,
                subject_pattern=subject_pattern,
                object_pattern=object_pattern,
                subject_type=subject_type,
                object_type=object_type,
                subject_parent_pattern=subject_parent_pattern,
                invert=invert,
                match_op=match_op,
                case_sensitive=case_sensitive,
                result_newerthan_seconds=result_newerthan_seconds,
                result_olderthan_seconds=result_olderthan_seconds,
                subject_negated=subject_negated,
                object_negated=object_negated,
                subject_qualified=subject_qualified,
                object_qualified=object_qualified,
                result_names=result_names,
            )
        )
        from_clause = f"symbol_references r\n            {' '.join(joins)}"
        query = self._format_relationship_select(
            alias=select_from,
            anchor_mtime_expr=f"{anchor_alias}.mtime",
            from_clause=from_clause,
            where_clause=where_clause,
            include_order_limit=True,
        )
        params.append(limit)

        cursor = self.conn.execute(query, params)
        yield from self._yield_relationship_records(cursor)

    @require_connection
    def query_negative_relationships(
        self,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        limit: int = 100,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        invert_join: bool = False,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        result_names: Optional[List[str]] = None,
    ) -> Iterator[MatchRecord]:
        """Query symbols that do NOT have the specified relationship (--sans semantics).

        Returns subjects that have NO relationship of relationship_type to any
        symbol matching object_pattern.

        Args:
            relationship_type: Type of relationship (e.g., 'inherits-from')
            subject_pattern: Pattern to filter subject symbols
            object_pattern: Pattern to filter object symbols in the NOT EXISTS check
            subject_type: Symbol type filter for subjects
            object_type: Symbol type filter for objects in the NOT EXISTS check
            match_op: Match operator for pattern matching
            case_sensitive: Whether pattern matching is case-sensitive
            limit: Maximum results to return
            result_newerthan_seconds: Filter subjects to symbols newer than N seconds ago
            result_olderthan_seconds: Filter subjects to symbols older than N seconds ago
            invert_join: If True, invert the NOT EXISTS subquery join anchor
            subject_negated: If True, negate subject match pattern
            object_negated: If True, negate object match pattern
            subject_qualified: If True, match subject against qualified_name
            object_qualified: If True, match object against qualified_name
            result_names: Optional list of names to filter returned symbols

        Yields:
            MatchRecord objects for matching symbols
        """
        where_clause, params = self._build_negative_relationship_parts(
            relationship_type=relationship_type,
            subject_pattern=subject_pattern,
            object_pattern=object_pattern,
            subject_type=subject_type,
            object_type=object_type,
            match_op=match_op,
            case_sensitive=case_sensitive,
            result_newerthan_seconds=result_newerthan_seconds,
            result_olderthan_seconds=result_olderthan_seconds,
            invert_join=invert_join,
            subject_negated=subject_negated,
            object_negated=object_negated,
            subject_qualified=subject_qualified,
            object_qualified=object_qualified,
            result_names=result_names,
        )
        query = self._format_relationship_select(
            alias="s",
            anchor_mtime_expr="NULL",
            from_clause="symbols s",
            where_clause=where_clause,
            include_order_limit=True,
        )
        all_params = params + [limit]

        cursor = self.conn.execute(query, all_params)
        yield from self._yield_relationship_records(cursor)

    def _build_relationship_cte_sql(
        self,
        index: int,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        subject_parent_pattern: Optional[str] = None,
        invert: bool = False,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        is_first: bool = False,
    ) -> Tuple[str, List[Any]]:
        joins, where_clause, select_from, anchor_alias, params = (
            self._build_positive_relationship_parts(
                relationship_type=relationship_type,
                subject_pattern=subject_pattern,
                object_pattern=object_pattern,
                subject_type=subject_type,
                object_type=object_type,
                subject_parent_pattern=subject_parent_pattern,
                invert=invert,
                match_op=match_op,
                case_sensitive=case_sensitive,
                result_newerthan_seconds=result_newerthan_seconds,
                result_olderthan_seconds=result_olderthan_seconds,
                subject_negated=subject_negated,
                object_negated=object_negated,
                subject_qualified=subject_qualified,
                object_qualified=object_qualified,
            )
        )
        from_clause = f"symbol_references r\n                {' '.join(joins)}"
        if is_first:
            sql = self._format_relationship_select(
                alias=select_from,
                anchor_mtime_expr=f"{anchor_alias}.mtime",
                from_clause=from_clause,
                where_clause=where_clause,
                include_symbol_id=True,
            )
        else:
            sql = f"""
                SELECT {select_from}.id AS symbol_id
                FROM {from_clause}
                WHERE {where_clause}
            """
        return sql, params

    def _build_negative_relationship_cte_sql(
        self,
        index: int,
        relationship_type: str,
        subject_pattern: Optional[str] = None,
        object_pattern: Optional[str] = None,
        subject_type: Optional[str] = None,
        object_type: Optional[str] = None,
        match_op: MatchOp = MatchOp.GLOB,
        case_sensitive: bool = True,
        result_newerthan_seconds: Optional[float] = None,
        result_olderthan_seconds: Optional[float] = None,
        invert_join: bool = False,
        subject_negated: bool = False,
        object_negated: bool = False,
        subject_qualified: bool = False,
        object_qualified: bool = False,
        is_first: bool = False,
    ) -> Tuple[str, List[Any]]:
        where_clause, params = self._build_negative_relationship_parts(
            relationship_type=relationship_type,
            subject_pattern=subject_pattern,
            object_pattern=object_pattern,
            subject_type=subject_type,
            object_type=object_type,
            match_op=match_op,
            case_sensitive=case_sensitive,
            result_newerthan_seconds=result_newerthan_seconds,
            result_olderthan_seconds=result_olderthan_seconds,
            invert_join=invert_join,
            subject_negated=subject_negated,
            object_negated=object_negated,
            subject_qualified=subject_qualified,
            object_qualified=object_qualified,
        )
        if is_first:
            sql = self._format_relationship_select(
                alias="s",
                anchor_mtime_expr="NULL",
                from_clause="symbols s",
                where_clause=where_clause,
                include_symbol_id=True,
            )
        else:
            sql = f"""
                SELECT s.id AS symbol_id
                FROM symbols s
                WHERE {where_clause}
            """
        return sql, params

    @require_connection
    def query_relationships_chained(
        self,
        stages: List[Dict[str, Any]],
        limit: int = 100,
        case_sensitive: bool = True,
    ) -> Iterator[MatchRecord]:
        """Query symbols by a chain of positive/negative relationships using nested CTEs."""
        ctes = []
        all_params = []
        for i, args in enumerate(stages):
            is_first = (i == 0)
            is_negative = args.get('is_negative', False)
            if not is_negative:
                sql, params = self._build_relationship_cte_sql(
                    index=i,
                    relationship_type=args['relationship_type'],
                    subject_pattern=args.get('subject_pattern'),
                    object_pattern=args.get('object_pattern'),
                    subject_type=args.get('subject_type'),
                    object_type=args.get('object_type'),
                    subject_parent_pattern=args.get('subject_parent_pattern'),
                    invert=args.get('invert', False),
                    match_op=args.get('match_op', MatchOp.GLOB),
                    case_sensitive=case_sensitive,
                    result_newerthan_seconds=args.get('result_newerthan_seconds'),
                    result_olderthan_seconds=args.get('result_olderthan_seconds'),
                    subject_negated=args.get('subject_negated', False),
                    object_negated=args.get('object_negated', False),
                    subject_qualified=args.get('subject_qualified', False),
                    object_qualified=args.get('object_qualified', False),
                    is_first=is_first,
                )
            else:
                sql, params = self._build_negative_relationship_cte_sql(
                    index=i,
                    relationship_type=args['relationship_type'],
                    subject_pattern=args.get('subject_pattern'),
                    object_pattern=args.get('object_pattern'),
                    subject_type=args.get('subject_type'),
                    object_type=args.get('object_type'),
                    match_op=args.get('match_op', MatchOp.GLOB),
                    case_sensitive=case_sensitive,
                    result_newerthan_seconds=args.get('result_newerthan_seconds'),
                    result_olderthan_seconds=args.get('result_olderthan_seconds'),
                    invert_join=args.get('invert_join', False),
                    subject_negated=args.get('subject_negated', False),
                    object_negated=args.get('object_negated', False),
                    subject_qualified=args.get('subject_qualified', False),
                    object_qualified=args.get('object_qualified', False),
                    is_first=is_first,
                )
            ctes.append(f"rel_{i} AS (\n{sql}\n)")
            all_params.extend(params)

        # Build main query selecting from rel_0
        filters = []
        for i in range(1, len(stages)):
            filters.append(f"symbol_id IN (SELECT symbol_id FROM rel_{i})")

        filter_clause = " AND ".join(filters)
        where_clause = f" WHERE {filter_clause}" if filters else ""

        query = f"""
            WITH {', '.join(ctes)}
            SELECT
                symbol_name,
                symbol_type,
                file_path,
                line_number,
                byte_offset,
                byte_length,
                qualified_name,
                parent_name,
                mtime,
                anchor_mtime,
                base_names
            FROM rel_0
            {where_clause}
            ORDER BY file_path, line_number
            LIMIT ?
        """
        all_params.append(limit)

        cursor = self.conn.execute(query, all_params)
        yield from self._yield_relationship_records(cursor)

    @require_connection
    def get_counts(self) -> dict:
        """Return file and symbol counts for the index.

        Returns:
            dict with keys 'files' (int) and 'symbols' (int).
        """
        file_count = self.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        symbol_count = self.conn.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
        return {"files": file_count, "symbols": symbol_count}

    @require_connection
    def get_last_indexed_iso(self) -> Optional[str]:
        """Return the most recent indexed_at timestamp as an ISO8601 UTC string.

        Returns:
            ISO8601 string (e.g. '2026-03-22T20:00:00+00:00') or None if no
            files are indexed.
        """
        import datetime as _dt
        row = self.conn.execute("SELECT MAX(indexed_at) FROM files").fetchone()
        if row is None or row[0] is None:
            return None
        ts = float(row[0])
        return _dt.datetime.fromtimestamp(ts, tz=_dt.timezone.utc).isoformat()

    # =========================================================================
    # Test Run Methods (Sprint 27)
    # =========================================================================

    @require_connection
    def upsert_test_run(
        self,
        test_id: str,
        status: str,
        duration_seconds: float,
        last_run_at: str,
        language: str = 'python',
        *,
        runner: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Record the latest outcome for a globally identified test.

        Args:
            test_id: Canonical test id (e.g. 'tests/unit/test_x.py::test_y')
            status: 'pass', 'fail', 'error', or 'skip'
            duration_seconds: Wall-clock duration of the test run
            last_run_at: ISO8601 timestamp of the run
            language: Source language ('python' or 'javascript')
            runner: Collector ownership; inferred from language for legacy callers
            details: Optional normalized source and runner result metadata

        Returns:
            True when written, False when the id belongs to another runner or language.
        """
        runner = runner if runner is not None else test_runner_for_language(language)
        cursor = self.conn.execute(
            """INSERT INTO test_runs
                   (test_id, status, duration_seconds, last_run_at, language, runner, details_json)
               SELECT ?, ?, ?, ?, ?, ?, ?
               WHERE NOT EXISTS (
                   SELECT 1 FROM symbols
                   WHERE symbol_type = 'test' AND symbol_name = ? AND runner <> ?
               )
               ON CONFLICT(test_id) DO UPDATE SET
                   status = excluded.status,
                   duration_seconds = excluded.duration_seconds,
                   last_run_at = excluded.last_run_at,
                   details_json = excluded.details_json
               WHERE test_runs.runner = excluded.runner AND test_runs.language = excluded.language""",
            (test_id, status, duration_seconds, last_run_at, language, runner,
             json.dumps(details) if details is not None else None, test_id, runner),
        )
        self._commit_if_needed()
        return cursor.rowcount > 0

    @require_connection
    def clear_test_runs(
        self, language: Optional[str] = None, *, runner: Optional[str] = None,
    ) -> None:
        """Delete test runs within the supplied scope, or all runs when omitted."""
        if language is None and runner is None:
            self.conn.execute("DELETE FROM test_runs")
        else:
            scope, params = self._test_owner_scope(language, runner)
            self.conn.execute(f"DELETE FROM test_runs WHERE {scope}", params)
        self._commit_if_needed()

    @staticmethod
    def _test_owner_scope(language: Optional[str], runner: Optional[str]) -> Tuple[str, tuple]:
        if runner is not None:
            if not isinstance(runner, str) or not runner:
                raise ValueError("test ownership requires a non-empty runner")
            if language is not None:
                return "language = ? AND runner = ?", (language, runner)
            return "runner = ?", (runner,)
        if not isinstance(language, str) or not language:
            raise ValueError("test ownership requires an explicit language or runner")
        return "language = ?", (language,)

    @require_connection
    def delete_test_symbols(
        self, language: Optional[str] = None, *, runner: Optional[str] = None,
    ) -> None:
        """Delete synthetic test symbols and cascading edges in an explicit scope."""
        scope, params = self._test_owner_scope(language, runner)
        self.conn.execute(
            f"DELETE FROM symbols WHERE symbol_type = 'test' AND {scope}", params,
        )
        self._commit_if_needed()

    @require_connection
    def count_test_symbols(
        self, language: Optional[str] = None, *, runner: Optional[str] = None,
    ) -> int:
        """Count synthetic test symbols within an explicit ownership scope."""
        scope, params = self._test_owner_scope(language, runner)
        return self.conn.execute(
            f"SELECT COUNT(*) FROM symbols WHERE symbol_type = 'test' AND {scope}", params,
        ).fetchone()[0]

    @require_connection
    def count_test_runs(
        self, language: Optional[str] = None, *, runner: Optional[str] = None,
    ) -> int:
        """Count recorded test runs within an explicit ownership scope."""
        scope, params = self._test_owner_scope(language, runner)
        return self.conn.execute(
            f"SELECT COUNT(*) FROM test_runs WHERE {scope}", params,
        ).fetchone()[0]

    @require_connection
    def index_has_inputs(self) -> tuple[bool, bool]:
        """(any measured `covered-by` edge, any recorded test run), across every language and runner."""
        edges, runs = self.conn.execute(
            "SELECT EXISTS(SELECT 1 FROM symbol_references WHERE reference_type = 'covered-by'),"
            " EXISTS(SELECT 1 FROM test_runs)"
        ).fetchone()
        return bool(edges), bool(runs)

    @require_connection
    def get_test_run(self, test_id: str, *, include_details: bool = False) -> Optional[dict]:
        """Return the latest recorded run for a test, or None if never recorded.

        Returns:
            dict with keys 'test_id', 'status', 'duration_seconds', 'last_run_at'
        """
        row = self.conn.execute(
            "SELECT test_id, status, duration_seconds, last_run_at, details_json"
            " FROM test_runs WHERE test_id = ?",
            (test_id,),
        ).fetchone()
        if row is None:
            return None
        run = {
            'test_id': row[0],
            'status': row[1],
            'duration_seconds': row[2],
            'last_run_at': row[3],
        }
        if include_details:
            run['details'] = json.loads(row['details_json']) if row['details_json'] is not None else None
        return run

    @require_connection
    def get_runner_test_runs(self, runner: str, *, partial: bool = False) -> List[Dict[str, Any]]:
        """Read published outcomes or the latest partial observations for one runner."""
        table = 'test_run_observations' if partial else 'test_runs'
        rows = self.conn.execute(
            f"""SELECT test_id, status, duration_seconds, last_run_at, language, runner, details_json
                FROM {table} WHERE runner = ? ORDER BY test_id""",
            (runner,),
        )
        results = []
        for row in rows:
            record = dict(row)
            details = record.pop('details_json')
            record['details'] = json.loads(details) if details is not None else None
            results.append(record)
        return results

    def get_runner_capture(self, runner: str) -> Dict[str, Any]:
        """Read the latest attempt and admitted complete/partial manifest for a runner."""
        return json.loads(self.get_metadata(f'test_runner_capture:{runner}') or '{}')

    def set_runner_capture(self, runner: str, manifest: Dict[str, Any]) -> None:
        self.set_metadata(f'test_runner_capture:{runner}', json.dumps(manifest))

    @require_connection
    def get_or_create_test_symbol(self, test_id: str, language: str, runner: str) -> int:
        """Reuse a stable test symbol when accepting outcomes in a runner transaction."""
        symbols = self.conn.execute(
            "SELECT id, runner, COALESCE(language, 'python') FROM symbols"
            " WHERE symbol_type = 'test' AND symbol_name = ? ORDER BY id", (test_id,),
        ).fetchall()
        run = self.conn.execute(
            "SELECT runner, language FROM test_runs WHERE test_id = ?", (test_id,),
        ).fetchone()
        owner = (runner, language)
        if (run is not None and tuple(run) != owner) or any(tuple(row)[1:] != owner for row in symbols):
            raise sqlite3.IntegrityError("test ID is already owned by another runner or language")
        if symbols:
            return symbols[0]['id']
        return self.insert_symbol(test_id, 'test', '<test>', 0, test_id, language=language, runner=runner)

    @require_connection
    def clear_test_run_observations(self, runner: str) -> None:
        """Reset only one runner's sparse partial results."""
        self.conn.execute("DELETE FROM test_run_observations WHERE runner = ?", (runner,))
        self._commit_if_needed()

    @require_connection
    def insert_test_run_observation(
        self, test_id: str, symbol_id: int, status: str, duration_seconds: float, last_run_at: str,
        *, language: str, runner: str, details: Dict[str, Any],
    ) -> None:
        """Write a partial result attached to its existing shared test identity."""
        self.conn.execute(
            """INSERT INTO test_run_observations
                  (test_id, symbol_id, status, duration_seconds, last_run_at, language, runner, details_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (test_id, symbol_id, status, duration_seconds, last_run_at, language, runner, json.dumps(details)),
        )
        self._commit_if_needed()

    @require_connection
    def clear_runner_covered_by(self, runner: str) -> None:
        """Remove only measured edges pointing to test symbols owned by one runner."""
        self.conn.execute(
            """DELETE FROM symbol_references WHERE reference_type = 'covered-by'
               AND to_symbol_id IN (
                   SELECT id FROM symbols WHERE symbol_type = 'test' AND runner = ?
               )""",
            (runner,),
        )
        self._commit_if_needed()

    @require_connection
    def prune_runner_test_symbols(self, runner: str) -> None:
        """Remove obsolete synthetic test identities that have no retained result or evidence."""
        self.conn.execute(
            """DELETE FROM symbols AS test
               WHERE test.symbol_type = 'test' AND test.runner = ?
                 AND NOT EXISTS (
                     SELECT 1 FROM test_runs r WHERE r.test_id = test.symbol_name AND r.runner = test.runner
                 )
                 AND NOT EXISTS (
                     SELECT 1 FROM test_run_observations o WHERE o.test_id = test.symbol_name
                         AND o.runner = test.runner
                 )
                 AND NOT EXISTS (SELECT 1 FROM symbol_references r WHERE r.from_symbol_id = test.id)
                 AND NOT EXISTS (SELECT 1 FROM symbol_references r WHERE r.to_symbol_id = test.id)
                 AND NOT EXISTS (
                     SELECT 1 FROM test_evidence e WHERE e.runner = test.runner AND e.test_id = test.symbol_name
                 )""",
            (runner,),
        )
        self._commit_if_needed()

    @require_connection
    def record_test_evidence(self, evidence: TestEvidence) -> None:
        """Upsert one assertion site on an existing, stable runner/test identity."""
        cursor = self.conn.execute(
            """INSERT INTO test_evidence (
                   runner, test_id, target_kind, target_key, target_revision, evidence_kind,
                   source, source_path, source_line, source_revision, run_key, attempt,
                   capture_scope, test_result, assertion_result, expected_failure, flaky
               )
               SELECT :runner, :test_id, :target_kind, :target_key, :target_revision, :evidence_kind,
                      :source, :source_path, :source_line, :source_revision, :run_key, :attempt,
                      :capture_scope, :test_result, :assertion_result, :expected_failure, :flaky
               WHERE EXISTS (
                   SELECT 1 FROM symbols
                   WHERE symbol_type = 'test' AND runner = :runner AND symbol_name = :test_id
               )
               ON CONFLICT DO UPDATE SET source_revision = excluded.source_revision,
                   run_key = excluded.run_key, attempt = excluded.attempt,
                   capture_scope = excluded.capture_scope, test_result = excluded.test_result,
                   assertion_result = excluded.assertion_result,
                   expected_failure = excluded.expected_failure, flaky = excluded.flaky""",
            asdict(evidence),
        )
        if not cursor.rowcount:
            raise ValueError("test evidence requires an existing owned test identity")
        self._commit_if_needed()

    @require_connection
    def get_test_evidence(self, target_kind: str, target_key: str) -> List[TestEvidence]:
        """Read bounded evidence for one target, including older revisions."""
        rows = self.conn.execute(
            """SELECT * FROM test_evidence WHERE target_kind = ? AND target_key = ?
               ORDER BY run_key DESC, runner, test_id LIMIT 2048""",
            (target_kind, target_key),
        )
        evidence = []
        for row in rows:
            values = dict(row)
            values.update(expected_failure=bool(row['expected_failure']), flaky=bool(row['flaky']))
            try:
                evidence.append(TestEvidence(**values))
            except ValueError:
                continue
        return evidence

    # =========================================================================
    # Test Quality Visualization Methods (Sprint 27 Phase 2)
    # =========================================================================

    @require_connection
    def get_symbol_coverage_counts(self) -> List[Dict[str, Any]]:
        """Return per-symbol test-coverage fan-in for functions/methods/classes.

        Each row's `covering_test_count` is the number of distinct tests whose
        `covered-by` edge points at that symbol — the raw input to the Sprint
        27 Phase 2 intensity heatmap and outlier detection. `line_number`/
        `line_end` are included so callers can size leaves by lines of code;
        `line_end` is NULL for symbols indexed before the `line_end` column
        was added (schema v8) until the project is re-indexed.

        Returns:
            List of dicts with keys: id, symbol_name, symbol_type, file_path,
            parent_name, line_number, line_end, covering_test_count.
        """
        return self.get_symbol_coverage_counts_for(None)

    @require_connection
    def get_symbol_coverage_counts_for(self, language: Optional[str]) -> List[Dict[str, Any]]:
        """`get_symbol_coverage_counts` restricted by language (ADR-29-7).

        None: every symbol (the web heatmap); 'javascript': JS/TS symbols
        only; any other value ('python'): everything that is not JS/TS, so
        the pytest safety net never counts JS symbols.
        """
        where = "s.symbol_type IN ('function', 'method', 'class')"
        if language == 'javascript':
            where += " AND s.language IN ('javascript', 'typescript')"
        elif language is not None:
            where += " AND COALESCE(s.language, '') NOT IN ('javascript', 'typescript')"
        visibility, params = self._playwright_edge_visibility('s', 'sr') if language != 'python' else ('1=1', [])
        rows = self.conn.execute(
            f"""
            SELECT s.id, s.symbol_name, s.symbol_type, s.file_path, s.parent_name,
                   s.line_number, s.line_end,
                   COUNT(DISTINCT sr.to_symbol_id) AS covering_test_count
            FROM symbols s
            LEFT JOIN symbol_references sr
                   ON sr.from_symbol_id = s.id AND sr.reference_type = 'covered-by' AND {visibility}
            WHERE {where}
            GROUP BY s.id
            """, params,
        ).fetchall()
        return [
            {
                'id': row[0],
                'symbol_name': row[1],
                'symbol_type': row[2],
                # symbols.file_path is stored absolute (see FileInfo.path in
                # core/discovery.py) — relativize here so the hierarchy build
                # roots its package tree at the project root, not the
                # filesystem root (e.g. 'via/pipeline/...', not
                # 'home/drusifer/Projects/via/pipeline/...').
                'file_path': self._to_relative_path(row[3]),
                'parent_name': row[4],
                'line_number': row[5],
                'line_end': row[6],
                'covering_test_count': row[7],
            }
            for row in rows
        ]

    @require_connection
    def get_symbol_detail(self, symbol_id: int) -> Optional[Dict[str, Any]]:
        """Return identifying fields for one symbol, for the coverage heatmap's
        leaf drill-down (qualified name + enough to re-locate it in source for
        docstring/signature extraction).

        `file_path` is returned absolute (matching the rest of the query API,
        e.g. `via/web/api/query.py`'s results) since callers need to actually
        open the file on disk to re-extract the docstring/signature; the
        frontend already has a `relPath()` helper for display-time stripping.

        Returns:
            dict with keys: id, symbol_name, symbol_type, qualified_name,
            file_path, line_number, language — or None if not found.
        """
        row = self.conn.execute(
            """
            SELECT id, symbol_name, symbol_type, qualified_name, file_path,
                   line_number, language
            FROM symbols WHERE id = ?
            """,
            (symbol_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            'id': row[0],
            'symbol_name': row[1],
            'symbol_type': row[2],
            'qualified_name': row[3],
            'file_path': row[4],
            'line_number': row[5],
            'language': row[6],
        }

    @require_connection
    def get_test_efficiency_data(
        self, language: str = 'python', *, runner: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return per-test duration vs. covered-symbol-count for the efficiency table.

        Only tests of *language* are returned (default 'python', so JavaScript
        rows never leak into the pytest path; ADR-29-7). Pass a runner to
        select one collector within that language.

        Joins `test_runs` (status/duration/last-run) against each test
        symbol's `covered-by` fan-out so callers can compute a
        symbols-per-second ratio without a second round trip.

        Returns:
            List of dicts with keys: test_id, status, duration_seconds,
            last_run_at, covered_symbol_count.
        """
        rows = self.conn.execute(
            """
            SELECT tr.test_id, tr.status, tr.duration_seconds, tr.last_run_at,
                   COUNT(sr.from_symbol_id) AS covered_symbol_count
            FROM test_runs tr
            LEFT JOIN symbols test_sym
                   ON test_sym.symbol_name = tr.test_id AND test_sym.symbol_type = 'test'
                  AND COALESCE(test_sym.language, 'python') = tr.language
                  AND test_sym.runner = tr.runner
            LEFT JOIN symbol_references sr
                   ON sr.to_symbol_id = test_sym.id AND sr.reference_type = 'covered-by'
            WHERE tr.language = ? AND (? IS NULL OR tr.runner = ?)
            GROUP BY tr.test_id
            """,
            (language, runner, runner),
        ).fetchall()
        return [
            {
                'test_id': row[0],
                'status': row[1],
                'duration_seconds': row[2],
                'last_run_at': row[3],
                'covered_symbol_count': row[4],
            }
            for row in rows
        ]

    @require_connection
    def get_test_covered_file_counts(
        self, language: str = 'python', *, runner: Optional[str] = None,
    ) -> Dict[str, Dict[str, int]]:
        """Return `{test_id: {relative_file_path: covered_symbol_count}}` for tests of *language*.

        Reuses `_to_relative_path()` so keys match relative project module paths
        resolved from test-file imports.
        """
        rows = self.conn.execute(
            """
            SELECT test_sym.symbol_name, src.file_path, COUNT(DISTINCT sr.from_symbol_id)
            FROM symbol_references sr
            JOIN symbols test_sym
              ON test_sym.id = sr.to_symbol_id AND test_sym.symbol_type = 'test'
            JOIN symbols src
              ON src.id = sr.from_symbol_id
            WHERE sr.reference_type = 'covered-by'
              AND COALESCE(test_sym.language, 'python') = ?
              AND (? IS NULL OR test_sym.runner = ?)
            GROUP BY test_sym.symbol_name, src.file_path
            """,
            (language, runner, runner),
        ).fetchall()
        by_test: Dict[str, Dict[str, int]] = {}
        for test_id, file_path, count in rows:
            rel = self._to_relative_path(file_path).replace('\\', '/')
            by_test.setdefault(test_id, {})[rel] = count
        return by_test

    @require_connection
    def get_test_covered_symbol_ids(
        self, language: str = 'python', *, runner: Optional[str] = None,
    ) -> Dict[str, set]:
        """Return `{test_id: {covered_symbol_id, ...}}` for the `covered-by` edges of *language* tests."""
        rows = self.conn.execute(
            """
            SELECT test_sym.symbol_name, sr.from_symbol_id
            FROM symbol_references sr
            JOIN symbols test_sym
              ON test_sym.id = sr.to_symbol_id AND test_sym.symbol_type = 'test'
            WHERE sr.reference_type = 'covered-by'
              AND COALESCE(test_sym.language, 'python') = ?
              AND (? IS NULL OR test_sym.runner = ?)
            """,
            (language, runner, runner),
        ).fetchall()
        result: Dict[str, set] = {}
        for test_id, symbol_id in rows:
            result.setdefault(test_id, set()).add(symbol_id)
        return result
