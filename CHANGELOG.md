# Changelog
TLDR: Detailed record of project features, fixes, and sprint-based milestones.


All notable changes to **via** are documented here.

---

## [Unreleased]

### Changed

- **Unified test-quality report.** `via coverage run` and `via coverage report` now write one HTML report for Python and JavaScript: a global All/Python/JS filter (URL hash, keyboard operable), per-language KPI cards with their own slow threshold (`--slow-threshold`, new `--slow-threshold-js`), `PY`/`JS` badges, "not run" banners and empty states, JavaScript symbol coverage (V8 gives no statement or branch figures), `assertion analysis: not available for JS`, tool versions, import notes and the `Parse warnings` count. The page is built without `innerHTML` and the embedded data escapes `<`, `>`, `&`, U+2028 and U+2029.
- The report shows `Source scope:` in the header and on every KPI card, and the comparison with the previous run says `source scope changed (was ..., now ...)` when the measured scope differs (for example after the switch from whole-project to `auto`). History snapshots now record per-language totals and the scope; older snapshots read as Python-only with an unrecorded scope.
- A failing pytest test now shows a FAILED badge and counts as flagged in the report (it used to look healthy when it covered code). Skipped tests are never flagged; JavaScript skipped tests are listed but left out of the totals. In the report data, `flagged_count` stays the quality-flag count (unchanged for existing consumers) and the new `flagged_total` is the user-facing number that includes failed tests.

- `.via/test_runs.json` is now read through a hardened loader: a symlinked or non-regular file is refused (warning, no run history imported), invalid JSON or `NaN` warns instead of crashing, and individual bad entries are skipped and counted instead of discarding the file. The pytest plugin records any outcome other than passed/failed/skipped as `error`.
- JavaScript per-test import (`via coverage import-contexts --language javascript`): never crashes on a locked or read-only index (clean error, nothing changed); a bad `VIA_JS_ROOTS`/`roots.json` fails closed with a non-zero exit instead of replacing the JS edges with none.

## [0.2.0] — 2026-11-25

### Added

- **Branch-Aware Test Quality Report (`via coverage report`)**
  - Standalone interactive HTML report (`coverage/via-test-quality-report.html`) powered by branch-arc contexts (`--cov-branch --cov-context=test`, subprocess coverage via `coverage.py` `patch = ["subprocess"]`) and VIA's `covered-by` graph.
  - Headline KPIs with prominent Before/After deltas, smooth animated `Before` / `After` scatter transition, Before vs. After metrics and biggest per-file runtime changes.
  - Ranked Test Quality Audit with branch-arc overlap detection (`SUB` strict subsets & Jaccard similarity), static AST assertion smelliness (`tautology`, `swallowed-assert`, `broad-raises`, `conditional-only`, `no-asserts`, `mock-only-asserts`), and static shared-fixture coverage attribution.
  - Interactive **Symbol → Covering Tests Lookup** across all indexed production symbols with one-click `Copy via CLI` (`via -mg '*' --via covers -mg '<symbol>' -n 0`), Coverage Safety Net (idempotent `.via/coverage_history.json` regression alerts, `<85%` modules, top uncovered symbols by LOC), and copyable Agent Instructions playbook.

- **Sprint 28 — Hygiene, Security Scans, Coverage UX Polish & Domain Model**
  - Build-time dependency security scan Makefile targets (`security-scan-python` via `pip-audit`, `security-scan-npm` via `npm audit --audit-level=high`, and aggregate `security-scan`), with all Python (0 vulns) and npm (0 vulns; Vitest upgraded to `^5.1.1`) advisories remediated.
  - Canonical Domain Model document (`docs/DOMAIN.md`, linked from `README.md`) capturing VIA's four bounded contexts, ubiquitous language glossary, Mermaid context map and lifecycle diagram, aggregate invariants, domain events, and documented architectural drifts.
  - Web UI Coverage **Efficiency** empty-state hint (`#coverage-efficiency-empty`) guiding users to run `make test-coverage` while keeping sortable column headers visible, plus higher-contrast `"Adequate (100%)"` legend swatch (`#legend-mid`).
  - Refactored all Ruff complexity/hygiene findings across `via/` (`via/db/store.py` and 6 CLI/pipeline modules) so `ruff check via/` and `make lint-fast` exit 0 cleanly; added `node_modules/` to `.gitignore` and untracked 1,041 vendored files from git.

- **Sprint 27 — Test Coverage & Quality Analysis (Phase 1 & Phase 2)**
  - Per-test coverage capture (`via coverage import-contexts`, `make test-coverage`) storing per-test `covered-by` relationships and `test_runs` metadata (status, duration, last-run).
  - Web UI **Coverage** view with D3 zoomable-icicle intensity heatmap (leaf size = lines of code via schema v8 `symbols.line_end`, color = coverage intensity % on a colorblind-safe blue→orange scale, peer-relative outlier marker, leaf drill-down with signature & docstring via `GET /api/coverage/symbol`).
  - Web UI **Efficiency** sortable table (`GET /api/coverage/test-efficiency`) showing test duration, covered symbols, **Imported Covered** (`imported_module_covered_count`), symbols/sec, and static AST **Mocks** count (`mock_call_count`), flagging `mocks_only` tests that touch mocks while covering 0 symbols in their imported project modules.
  - Project SDLC governance doc (`docs/SDLC.md`) and gitleaks pre-commit hook (`.githooks/pre-commit`, `make install-hooks`).
  - PyPI trusted-publishing pipeline for `via-index` (`make release`, hardened `.github/workflows/publish.yml`).

### Changed

- Migrated MCP server mode from the removed MCP 1.x `FastMCP` import to the
  MCP 2.x `mcp.server.MCPServer` API.
- Raised the runtime requirement to Python 3.10+ and the MCP dependency to
  `mcp>=2.0`.
- Dropped legacy BobProtocol targets from `Makefile` in favor of `bobp make <target>`.

## Sprint 12: Web UI + UX Polish

**Released:** 2026-03-23

### Added

- **Web interface** (`via web`) — full-featured single-page app served at `http://localhost:<port>/`
  - Left controls panel: match type, pattern, case-insensitive, qualified names, symbol type chips, filters (limit, newer-than, older-than), relationship, output format toggle
  - Right results panel: list cards, sortable table, Mermaid diagram
  - Status bar: indexed directory, file/symbol counts, last-indexed time-ago, watch indicator
  - Toast notification on live re-index
- **JavaScript/TypeScript test suite** (Vitest + jsdom) — 74 unit tests covering all app.js exported functions
- **Playwright E2E tests** — 22 tests covering status bar, query flow, output formats, reset, error handling, and UX regression suite

### Fixed (UX Polish — Smith Review)

- **UX-001** — Result count now uses correct singular/plural: "1 result" vs "N results"
- **UX-002** — Temporal filter placeholders changed from `1h`/`2d` (looked like active values) to `e.g. 1h`/`e.g. 2d`
- **UX-003** — Run Query / Reset button row is now `position: sticky` at the bottom of the controls panel — always reachable without scrolling
- **UX-004** — File paths in results are now relative to the indexed root (e.g. `example.py:4` instead of `/home/user/.../example.py:4`)
- **UX-005** — Results panel shows "Enter a pattern and click Run Query to search." on first load instead of blank space

### Known Issues (P3 — deferred)

- UX-006: Mermaid diagram renders left-anchored in wide canvas
- UX-007: Watch dot in status bar is small (6–8px); no pulse animation
- UX-008: Table File column dominates width; Name/Type columns cramped

---

## [0.1.0] — Sprints 1–11

- Symbol indexing (Python, TypeScript/JavaScript, C/C++, Markdown)
- CLI: `via query`, `via index`, `via watch`, `via status`, `via serve`
- MCP server (`via mcp serve`) — Claude Desktop integration
- Relationship queries (inherits-from, calls, imports, references, has, declares)
- Temporal filters (`--newerthan`, `--olderthan`), stale detection (`--stale`)
- SQLite-backed index with thread-safe connection pooling
- JSON, table, diagram output formats
