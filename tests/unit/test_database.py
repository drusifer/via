"""Unit tests for database layer.

TLDR:
    Verifies the full lifecycle of DatabaseStore operations: connection management,
    context-manager usage, schema initialisation, and CRUD operations on file records.
    Also covers transaction commit/rollback semantics and automatic absolute-to-relative
    path conversion when storing and retrieving file entries.
    Key test class: TestDatabaseStore — exercises connect/close, context manager,
    schema init, file insert/update/delete/get-all, and relative-path conversion.
    Role: protects the SQLite persistence layer that underpins the via index store.

"""

import os
import tempfile
import time
from pathlib import Path

import pytest
from via.db.schema import SCHEMA_VERSION
from via.db.store import DatabaseStore


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        index_root = tmpdir
        yield db_path, index_root


@pytest.fixture
def db_store(temp_db):
    """Create a DatabaseStore instance."""
    db_path, index_root = temp_db
    store = DatabaseStore(db_path, index_root)
    with store:
        store.initialize_schema()
        yield store


class TestDatabaseStore:
    """Test DatabaseStore class."""

    def test_connect_and_close(self, temp_db):
        """Test database connection and closing."""
        db_path, index_root = temp_db
        store = DatabaseStore(db_path, index_root)

        assert store.conn is None
        store.connect()
        assert store.conn is not None
        store.close()
        assert store.conn is None

    def test_context_manager(self, temp_db):
        """Test context manager usage."""
        db_path, index_root = temp_db
        store = DatabaseStore(db_path, index_root)

        with store:
            assert store.conn is not None
        assert store.conn is None

    def test_initialize_schema(self, temp_db):
        """Test schema initialization."""
        db_path, index_root = temp_db
        store = DatabaseStore(db_path, index_root)

        with store:
            store.initialize_schema()

            # Check metadata
            assert store.get_metadata("index_root") == index_root
            assert store.get_metadata("schema_version") == str(SCHEMA_VERSION)

            # Check tables exist
            cursor = store.conn.cursor()
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            tables = [row[0] for row in cursor.fetchall()]

            expected_tables = [
                "files",
                "metadata",
                "pending_relationships",
                "symbol_references",
                "symbols",
            ]
            # sqlite_sequence is auto-created for AUTOINCREMENT columns
            assert all(t in tables for t in expected_tables)

    def test_index_from_a_different_version_is_dropped_and_recreated_empty(self, temp_db):
        db_path, index_root = temp_db
        with DatabaseStore(db_path, index_root) as store:
            store.initialize_schema()
            store.initialize_schema()  # the current version opens as often as needed
            store.insert_file(path=os.path.join(index_root, "old.py"), language="python", size_bytes=1, mtime=1.0)
            store.set_metadata("schema_version", str(SCHEMA_VERSION - 1))

        with DatabaseStore(db_path, index_root) as store:
            store.initialize_schema()  # no error, no migration: the old data is gone

            assert store.get_metadata("schema_version") == str(SCHEMA_VERSION)
            assert store.get_all_files() == []

    def test_insert_and_get_file(self, db_store):
        """Test file insertion and retrieval."""
        test_path = os.path.join(db_store.index_root, "test.py")

        # Insert file
        file_id = db_store.insert_file(
            path=test_path,
            language="python",
            size_bytes=1024,
            mtime=time.time(),
            parsed=True,
        )

        assert file_id > 0

        # Get by path
        file_record = db_store.get_file_by_path(test_path)
        assert file_record is not None
        assert file_record["id"] == file_id
        assert file_record["path"] == "test.py"  # Relative path
        assert file_record["language"] == "python"
        assert file_record["size_bytes"] == 1024
        assert file_record["parsed"] == 1

    def test_update_file(self, db_store):
        """Test file update."""
        test_path = os.path.join(db_store.index_root, "test.py")

        file_id = db_store.insert_file(path=test_path, parsed=False)

        # Update
        db_store.update_file(file_id, language="python", parsed=True)

        file_record = db_store.get_file_by_path(test_path)
        assert file_record["language"] == "python"
        assert file_record["parsed"] == 1

    def test_delete_file_completely(self, db_store):
        """Test file deletion."""
        test_path = os.path.join(db_store.index_root, "test.py")

        db_store.insert_file(path=test_path)
        assert db_store.get_file_by_path(test_path) is not None

        db_store.delete_file_completely(test_path)
        assert db_store.get_file_by_path(test_path) is None

    def test_get_all_files(self, db_store):
        """Test getting all files."""
        path1 = os.path.join(db_store.index_root, "test1.py")
        path2 = os.path.join(db_store.index_root, "test2.py")

        db_store.insert_file(path=path1, parsed=True)
        db_store.insert_file(path=path2, parsed=False)

        all_files = db_store.get_all_files()
        assert len(all_files) == 2

        parsed_files = db_store.get_all_files(parsed_only=True)
        assert len(parsed_files) == 1
        assert parsed_files[0]["path"] == "test1.py"

    def test_transaction_commit(self, db_store):
        """Test transaction commit."""
        test_path = os.path.join(db_store.index_root, "test.py")

        db_store.begin_transaction()
        db_store.insert_file(path=test_path)
        db_store.commit_transaction()

        assert db_store.get_file_by_path(test_path) is not None

    def test_transaction_rollback(self, db_store):
        """Test transaction rollback."""
        test_path = os.path.join(db_store.index_root, "test.py")

        db_store.begin_transaction()
        db_store.insert_file(path=test_path)
        db_store.rollback_transaction()

        assert db_store.get_file_by_path(test_path) is None

    def test_relative_path_conversion(self, db_store):
        """Test relative path conversion."""
        # Test with nested path
        nested_path = os.path.join(db_store.index_root, "subdir", "test.py")

        file_id = db_store.insert_file(path=nested_path)
        file_record = db_store.get_file_by_path(nested_path)

        assert file_record["path"] == os.path.join("subdir", "test.py")
        assert file_record["id"] == file_id


class TestQueryRelationshipsStale:
    """S10-2: query_relationships returns mtime + anchor_mtime on each record."""

    def _insert_sym(self, store, name, sym_type, file_path, mtime):
        return store.insert_symbol(
            symbol_name=name,
            symbol_type=sym_type,
            file_path=file_path,
            line_number=1,
            qualified_name=name,
            mtime=mtime,
        )

    def test_result_has_mtime_and_anchor_mtime(self, db_store):
        """Results from query_relationships carry mtime and anchor_mtime."""
        anchor_path = os.path.join(db_store.index_root, "base.py")
        result_path = os.path.join(db_store.index_root, "child.py")
        anchor_mtime = 1000.0
        result_mtime = 900.0  # result is older than anchor (stale)

        anchor_id = self._insert_sym(db_store, 'Base', 'class', anchor_path, anchor_mtime)
        result_id = self._insert_sym(db_store, 'Child', 'class', result_path, result_mtime)
        db_store.conn.execute(
            "INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type) VALUES (?, ?, ?)",
            (result_id, anchor_id, 'inherits-from')
        )
        db_store.conn.commit()

        results = list(db_store.query_relationships('inherits-from'))
        assert len(results) == 1
        r = results[0]
        assert r.mtime == result_mtime
        assert r.anchor_mtime == anchor_mtime

    def test_stale_result_identified_by_mtime(self, db_store):
        """result.mtime < anchor.mtime identifies a stale result."""
        anchor_path = os.path.join(db_store.index_root, "base.py")
        result_path = os.path.join(db_store.index_root, "child.py")

        anchor_id = self._insert_sym(db_store, 'Base', 'class', anchor_path, 2000.0)
        result_id = self._insert_sym(db_store, 'Child', 'class', result_path, 1000.0)
        db_store.conn.execute(
            "INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type) VALUES (?, ?, ?)",
            (result_id, anchor_id, 'inherits-from')
        )
        db_store.conn.commit()

        results = list(db_store.query_relationships('inherits-from'))
        assert len(results) == 1
        r = results[0]
        assert r.mtime < r.anchor_mtime  # stale

    def test_fresh_result_identified_by_mtime(self, db_store):
        """result.mtime >= anchor.mtime identifies a fresh result."""
        anchor_path = os.path.join(db_store.index_root, "base.py")
        result_path = os.path.join(db_store.index_root, "child.py")

        anchor_id = self._insert_sym(db_store, 'Base', 'class', anchor_path, 1000.0)
        result_id = self._insert_sym(db_store, 'Child', 'class', result_path, 2000.0)
        db_store.conn.execute(
            "INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type) VALUES (?, ?, ?)",
            (result_id, anchor_id, 'inherits-from')
        )
        db_store.conn.commit()

        results = list(db_store.query_relationships('inherits-from'))
        assert len(results) == 1
        r = results[0]
        assert r.mtime >= r.anchor_mtime  # fresh

    def test_none_mtime_when_not_indexed(self, db_store):
        """anchor_mtime and mtime are None when symbols have no mtime."""
        anchor_path = os.path.join(db_store.index_root, "base.py")
        result_path = os.path.join(db_store.index_root, "child.py")

        anchor_id = self._insert_sym(db_store, 'Base', 'class', anchor_path, None)
        result_id = self._insert_sym(db_store, 'Child', 'class', result_path, None)
        db_store.conn.execute(
            "INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type) VALUES (?, ?, ?)",
            (result_id, anchor_id, 'inherits-from')
        )
        db_store.conn.commit()

        results = list(db_store.query_relationships('inherits-from'))
        assert len(results) == 1
        r = results[0]
        assert r.mtime is None
        assert r.anchor_mtime is None
