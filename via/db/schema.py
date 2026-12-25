"""
SQL DDL constants and schema version for the VIA index database.

TLDR:
    Defines CREATE TABLE and CREATE INDEX statements for the VIA index:
    metadata, files, symbols, symbol_references, pending_relationships,
    line_offsets, test_runs and element_tokens. The symbols table is
    intentionally denormalized (file_path stored inline) to enable zero-JOIN
    lookups. Pending relationships support the two-pass cross-file resolution
    strategy used during indexing. ALL_TABLES and CREATE_INDEXES are consumed
    by the store's initializer, which creates the one current schema; an index
    with a different SCHEMA_VERSION is rejected, never migrated.

Author: Drew Gutstein
------------------------------------------------------------------------------
$Id$

License: GPL-3.0
"""

# Schema version of the index; bump it whenever the schema below changes
SCHEMA_VERSION = 15

# SQL statements for creating tables
CREATE_METADATA_TABLE = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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
    oversized BOOLEAN DEFAULT 0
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

# The id and class tokens of an HTML element symbol, matched by element queries.
CREATE_ELEMENT_TOKENS_TABLE = """
CREATE TABLE IF NOT EXISTS element_tokens (
    symbol_id INTEGER NOT NULL REFERENCES symbols(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('id', 'class')),
    value TEXT NOT NULL,
    PRIMARY KEY (symbol_id, kind, value)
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

    # Symbol temporal, language, subtype and test-runner lookups
    "CREATE INDEX IF NOT EXISTS idx_symbols_mtime ON symbols(mtime);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_language ON symbols(language);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_subtype ON symbols(symbol_subtype);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_test_runner ON symbols(runner) WHERE symbol_type = 'test';",

    # Test run lookups
    "CREATE INDEX IF NOT EXISTS idx_test_runs_language ON test_runs(language);",
    "CREATE INDEX IF NOT EXISTS idx_test_runs_runner ON test_runs(runner);",
]

# All table creation statements in dependency order
ALL_TABLES = [
    CREATE_METADATA_TABLE,
    CREATE_FILES_TABLE,
    CREATE_SYMBOLS_TABLE,
    CREATE_REFERENCES_TABLE,
    CREATE_PENDING_RELATIONSHIPS_TABLE,
    CREATE_LINE_OFFSETS_TABLE,
    CREATE_TEST_RUNS_TABLE,
    CREATE_ELEMENT_TOKENS_TABLE,
]
