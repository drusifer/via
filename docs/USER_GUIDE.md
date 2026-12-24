# VIA User Guide

TLDR: Comprehensive entry point for VIA documentation. The guide has been distilled into atomic, focused specifications.

## Documentation Index

### 1. [Installation & Indexing](specs/installation_and_indexing.md)
Detailed setup instructions, re-indexing commands, supported programming languages, incremental update tracking, and watch mode triggers.

### 2. [Search Pipeline Syntax](specs/search_pipeline.md)
Reference for glob, regex, and SQL LIKE pattern matching, symbol type filters, context options, and the natural language interpreter grammar.

### 3. [Output Formatting](specs/output_formats.md)
Guide to configuring CLI outputs using lists, tables, syntax-highlighted source, docstring usage, and JSON arrays.

### 4. [Relationships & Container Filters](specs/relationships_and_filters.md)
Advanced querying for tracing inheritance, call graphs, import dependencies, symbol references, file containment constraints, and using the programmatic Python API.

### 5. [Temporal Filters](specs/temporal_queries.md)
Syntax and duration formats for querying files modified within or outside of specific time windows (e.g. `--newerthan`, `--olderthan`).

### 6. [Integrations (MCP & Web UI)](specs/integrations.md)
How to configure and start the Model Context Protocol (MCP) server for Claude Code and access the interactive web dashboard.

### 7. [Real-World Query Handbook & Troubleshooting](specs/real_world_queries.md)
20 common developer questions answered with exact commands, troubleshooting common errors, quick command references, and legacy syntax maps.

### 8. [Test Coverage & Quality Visualization](specs/test_coverage.md)
Run `via coverage run` for pytest and Vitest analysis, or add `--playwright` for browser outcomes or `--playwright-js` for the VIA Chromium pilot in the same report. The guide covers shared coverage filters and run comparisons, drilling down from symbols, DOM elements or requirements to their tests, and querying execution links with `-Vcovered-by`. To set up JavaScript capture run `via install` once, then add the one `setupFiles` line it prints to your Vitest config. To import coverage your project already produced, use `via coverage import-contexts` (one run imports Python, Vitest and Playwright); if a file is missing it prints `Missing:` with `Why:` and `Fix:` lines. See "Files the project must produce" for the files.
