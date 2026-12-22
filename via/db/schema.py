"""
SQL DDL constants and schema version for the VIA index database.

TLDR:
    Defines CREATE TABLE and CREATE INDEX statements for all five VIA tables:
    metadata, schema_migrations, files, symbols, symbol_references, and
    pending_relationships. The symbols table is intentionally denormalized
    (file_path stored inline) to enable zero-JOIN lookups. Pending
    relationships support the two-pass cross-file resolution strategy used
    during indexing. ALL_TABLES and CREATE_INDEXES are consumed by the
    store's initializer to bootstrap or migrate the database.

Author: Drew Gutstein
------------------------------------------------------------------------------
$Id$

License: GPL-3.0
"""

# Schema version for migrations
SCHEMA_VERSION = 14

# SQL statements for creating tables
CREATE_METADATA_TABLE = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

CREATE_SCHEMA_MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at REAL NOT NULL,
    description TEXT
);
"""

CREATE_FILES_TABLE = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    language TEXT,
    size_bytes INTEGER,
    mtime REAL,
    indexed_at REAL,
    parsed BOOLEAN DEFAULT 0,
    oversized BOOLEAN DEFAULT 0,
    indexed_sha256 TEXT
);
"""

# Denormalized symbols table for fast matching
CREATE_SYMBOLS_TABLE = """
CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol_name TEXT NOT NULL,
    symbol_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    line_number INTEGER NOT NULL,
    line_end INTEGER,
    byte_offset INTEGER,
    byte_length INTEGER,
    qualified_name TEXT NOT NULL,
    parent_name TEXT,
    mtime REAL,
    language TEXT,
    symbol_subtype TEXT,
    runner TEXT
);
"""

# Symbol references table for relationship queries
CREATE_REFERENCES_TABLE = """
CREATE TABLE IF NOT EXISTS symbol_references (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_symbol_id INTEGER NOT NULL,
    to_symbol_id INTEGER NOT NULL,
    reference_type TEXT NOT NULL,
    line_number INTEGER,
    FOREIGN KEY (from_symbol_id) REFERENCES symbols(id) ON DELETE CASCADE,
    FOREIGN KEY (to_symbol_id) REFERENCES symbols(id) ON DELETE CASCADE
);
"""

# Pending relationships for two-pass indexing
CREATE_PENDING_RELATIONSHIPS_TABLE = """
CREATE TABLE IF NOT EXISTS pending_relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL,
    target_name TEXT NOT NULL,
    rel_type TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES symbols(id) ON DELETE CASCADE
);
"""

# Line byte offset index for -mL line slice queries
CREATE_LINE_OFFSETS_TABLE = """
CREATE TABLE IF NOT EXISTS line_offsets (
    file_id     INTEGER NOT NULL,
    line_number INTEGER NOT NULL,
    byte_offset INTEGER NOT NULL,
    byte_length INTEGER NOT NULL,
    PRIMARY KEY (file_id, line_number),
    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
);
"""

# Per-test run metadata (status/duration/last-run) for `via coverage import-contexts`.
# Upsert-only: one row per test id, latest run overwrites the previous one —
# no run history is kept (test quality analysis needs current health, not a log).
CREATE_TEST_RUNS_TABLE = """
CREATE TABLE IF NOT EXISTS test_runs (
    test_id           TEXT PRIMARY KEY,
    status            TEXT NOT NULL,
    duration_seconds  REAL NOT NULL,
    last_run_at       TEXT NOT NULL,
    language          TEXT NOT NULL DEFAULT 'python',
    runner            TEXT NOT NULL DEFAULT 'pytest',
    details_json      TEXT
);
"""

# Latest partial observations share the indexed test identity and do not replace its published result.
CREATE_TEST_RUN_OBSERVATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS test_run_observations (
    test_id           TEXT PRIMARY KEY,
    symbol_id         INTEGER NOT NULL REFERENCES symbols(id) ON DELETE CASCADE,
    status            TEXT NOT NULL,
    duration_seconds  REAL NOT NULL,
    last_run_at       TEXT NOT NULL,
    language          TEXT NOT NULL,
    runner            TEXT NOT NULL,
    details_json      TEXT
);
"""

# Target identity is independent of replaceable index symbol row IDs.
CREATE_DOM_DOCUMENTS_TABLE = """
CREATE TABLE IF NOT EXISTS dom_documents (
    document TEXT PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    revision TEXT NOT NULL
);
"""

CREATE_DOM_ELEMENTS_TABLE = """
CREATE TABLE IF NOT EXISTS dom_elements (
    symbol_id INTEGER PRIMARY KEY REFERENCES symbols(id) ON DELETE CASCADE,
    document TEXT NOT NULL REFERENCES dom_documents(document) ON DELETE CASCADE,
    control INTEGER NOT NULL
);
"""

CREATE_ELEMENT_TOKENS_TABLE = """
CREATE TABLE IF NOT EXISTS element_tokens (
    symbol_id INTEGER NOT NULL REFERENCES dom_elements(symbol_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('id', 'class')),
    value TEXT NOT NULL,
    PRIMARY KEY (symbol_id, kind, value)
);
"""

CREATE_TEST_EVIDENCE_TABLE = """
CREATE TABLE IF NOT EXISTS test_evidence (
    runner            TEXT NOT NULL,
    test_id           TEXT NOT NULL,
    target_kind       TEXT NOT NULL,
    target_key        TEXT NOT NULL,
    target_revision   TEXT NOT NULL,
    evidence_kind     TEXT NOT NULL,
    source            TEXT NOT NULL,
    source_path       TEXT NOT NULL,
    source_line       INTEGER NOT NULL,
    source_revision   TEXT NOT NULL,
    run_key           TEXT NOT NULL,
    attempt           INTEGER NOT NULL,
    capture_scope     TEXT NOT NULL,
    test_result       TEXT NOT NULL,
    assertion_result  TEXT NOT NULL,
    expected_failure  INTEGER NOT NULL,
    flaky             INTEGER NOT NULL,
    PRIMARY KEY (runner, test_id, target_kind, target_key, target_revision, evidence_kind,
                 source, source_path, source_line)
);
"""

# Index definitions for performance
CREATE_INDEXES = [
    # Files indexes
    "CREATE INDEX IF NOT EXISTS idx_files_path ON files(path);",
    "CREATE INDEX IF NOT EXISTS idx_files_language ON files(language);",
    "CREATE INDEX IF NOT EXISTS idx_files_parsed ON files(parsed);",

    # Symbols indexes
    "CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(symbol_name);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_type ON symbols(symbol_type);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_type_name ON symbols(symbol_type, symbol_name);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_file ON symbols(file_path);",

    # Symbol references indexes
    "CREATE INDEX IF NOT EXISTS idx_symbol_references_from ON symbol_references(from_symbol_id);",
    "CREATE INDEX IF NOT EXISTS idx_symbol_references_to ON symbol_references(to_symbol_id);",
    "CREATE INDEX IF NOT EXISTS idx_symbol_references_type ON symbol_references(reference_type);",

    # Pending relationships indexes
    "CREATE INDEX IF NOT EXISTS idx_pending_rel_source ON pending_relationships(source_id);",
    "CREATE INDEX IF NOT EXISTS idx_pending_rel_target ON pending_relationships(target_name);",

    # Line offsets index
    "CREATE INDEX IF NOT EXISTS idx_line_offsets_file ON line_offsets(file_id);",
    "CREATE INDEX IF NOT EXISTS idx_test_observations_runner ON test_run_observations(runner);",
    "CREATE INDEX IF NOT EXISTS idx_evidence_target ON test_evidence(target_kind, target_key);",
    "CREATE INDEX IF NOT EXISTS idx_dom_elements_document ON dom_elements(document);",

    # Indexes on columns added by migrations are created after the ALTER TABLE.
]

# All table creation statements in dependency order
ALL_TABLES = [
    CREATE_METADATA_TABLE,
    CREATE_SCHEMA_MIGRATIONS_TABLE,
    CREATE_FILES_TABLE,
    CREATE_SYMBOLS_TABLE,
    CREATE_REFERENCES_TABLE,
    CREATE_PENDING_RELATIONSHIPS_TABLE,
    CREATE_LINE_OFFSETS_TABLE,
    CREATE_TEST_RUNS_TABLE,
    CREATE_TEST_RUN_OBSERVATIONS_TABLE,
    CREATE_TEST_EVIDENCE_TABLE,
    CREATE_DOM_DOCUMENTS_TABLE,
    CREATE_DOM_ELEMENTS_TABLE,
    CREATE_ELEMENT_TOKENS_TABLE,
]
