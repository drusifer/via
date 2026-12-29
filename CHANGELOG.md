# Changelog
TLDR: Detailed record of project features, fixes, and sprint-based milestones.


All notable changes to **via** are documented here.

---

## [0.4.0] — 2026-12-29

One way to index and one way to report. You run your own tests with per-test coverage, then run `via coverage report`; via never runs your tests. This release removes `via coverage run`, `via coverage import-contexts` and every legacy report path, with no compatibility layer.

### Changed (BREAKING)

- **via now requires Python 3.15 or newer** (it was 3.10). The project toolchain, the publish workflow and `requires-python` all use the latest Python.
- **`via coverage run` is removed.** Run pytest yourself (`COVERAGE_CORE=ctrace pytest --cov=<pkg> --cov-branch --cov-context=test --junitxml=junit.xml`) and Vitest through the `via:vitest` task, then run `via coverage report`. via no longer starts any process.
- **`via coverage import-contexts` is removed; `via coverage report` does it all.** It re-indexes (creating the index if needed), imports whatever your runs wrote (Python `.coverage` or `coverage.json` plus JUnit, Vitest data under `.via/js`, `.via/js/playwright.json`), prints the same `Missing:` / `Note:` guidance when something is absent, and writes the report. It takes `--coverage-file` and `--junit`. A repeat run skips the import when the inputs and indexed code are unchanged, so it costs only report generation.
- **JUnit XML is the only source of test status and duration.** The `via.pytest_plugin` and the `.via/test_runs.json` fallback are removed.
- **Source-scope options are removed:** `--source`, `--js-source` and `[tool.via.coverage] source`. The standard exclusions and the JavaScript auto-exclusions always apply. `via install` now writes only the capture files and the Taskfile include; it no longer edits `pyproject.toml`.
- **Playwright results are imported, not captured.** The managed `--playwright` run and the `--playwright-js` Chromium pilot are removed, with the requirements and DOM-element evidence views that only they could fill. Write a JSON report to `.via/js/playwright.json` and `report` imports the outcomes.
- **The index schema is one version.** An index written by a different via version is dropped and rebuilt automatically by the next run; there are no migrations.

### Added

- **`via index` mirrors the file system.** Files that were deleted, moved or newly excluded are removed with their symbols, and a file is re-parsed when its modification time or size differs (so `git checkout` and restores are picked up).
- **Index runs never queue.** A run that finds another one in progress (the database is locked), or one that finished under 30 seconds ago, prints `Index is already fresh` and exits 0. `--force`, or deleting `.via/index.db`, rebuilds at once. Connections never wait for a locked database.
- **Report.** The slow + low coverage zone is back on the Duration vs. Symbols Covered chart, drawn from the same thresholds `classify_test` uses, with a labelled duration axis; smell badges (`TAUTOLOGY`, `NO ASSERTS`, …) show in the audit rows; the page has outer margins. unittest data and `[shared run]` rows are read as before.
- **Checked-in reference data.** `coverage-baseline.json` (the pinned comparison) and `coverage-history.json` (the rolling run history, moved out of `.via/`) live at the project root so every clone compares against the same runs; the generated report `coverage/via-test-quality-report.html` is checked in too.

### Fixed

- A deleted file's symbols stayed in the index forever, so reports ran on a stale index.
- `--slow-threshold-js` had no effect on test flags: every language used the Python threshold.
- The report content touched the window edge below 1120 px wide.

### Removed

- The legacy report renderer and `legacy_metrics` path (`report.js` went from 2,390 to about 700 lines), the Python-only report wrapper, source-scope code, JS runner and process-sweeping code, schema migrations v4–v14, and the unreachable store, parser and pipeline code behind them.

---

## [0.3.0] — 2026-12-22

### Added

- **Playwright in the test-quality report.** `via coverage run --playwright` adds browser outcomes to the shared test table. `--playwright-js` also measures the Chromium JavaScript pilot and attributes verified app coverage to the individual test.
- **Shared coverage model.** One scoped set of targets and test evidence drives coverage counts, the Test Pyramid, Duration vs. Symbols Covered, Before vs. After, and the audit. Language and runner filters apply to that shared data. DOM elements and requirements have their own denominators and link to the same test rows.
- **Report navigation.** Shared filters stay available while scrolling. Coverage follows the audit, the Test Pyramid shows a scale and numeric labels, and Before and After scatter points show test details on hover.

- **Coverage breadth histogram in the test-quality report.** Compare the breadth distribution of the selected baseline and latest run with the report's Before/After control. Filter by language or combine languages. Switch between test counts and recorded time across the same breadth bands.

- **Automatic Vitest run: `via coverage run` now runs Vitest automatically.** When a project has Vitest (`vitest` in `package.json` or a `vitest.config.*`) and `node` plus `node_modules/.bin/vitest` (Vitest 4 or newer) are available, one run captures per-test coverage for pytest and Vitest together and writes one report. Opt out with `--no-js` (or `--python-only`); `--no-python` (or `--js-only`) skips pytest; `--js-arg` passes extra arguments to `vitest run` and `--js-timeout` bounds the run. A project without JavaScript behaves as before. If Node or Vitest is missing, via prints the cause and the command to fix it (it never installs anything) and continues with Python.
- **JavaScript assertion analysis.** The report now flags false-green Vitest tests with the same badges as Python: `TAUTOLOGY`, `SWALLOWED`, `BROAD RAISES`, `NO ASSERTS`, `LOOP/IF ONLY` and `MOCK ASSERTS`, plus two JavaScript-only smells: `NO MATCHER` (`expect(x)` with no matcher call, for example `expect(add(1, 2))`) and `NOT-THROW ONLY` (every assertion is `.not.toThrow()`, so nothing is checked). Assertions in shared `beforeEach`/helper functions are credited to the tests they apply to.
- **`--js-source`, and `--source` for Python.** `--source PKG` chooses the Python roots and `--js-source DIR` the JavaScript roots (both repeatable); either flag replaces auto-detection for its own language only. `via coverage run` prints what it chose, for example `Auto-detected Python sources: via` and `Auto-detected JS sources: src (from tsconfig include)`. JavaScript precedence, highest first: `--js-source`, Vitest `coverage.include`, tsconfig `include`, directories derived from the via index, then the whole project with a note.
- **`Parse warnings`.** `via index` (and step 1 of `via coverage run`) lists files that did not parse cleanly, as `Parse warnings: <N> file(s)` followed by `  <path>: syntax error near line <L>` (or `file too large to parse`), at most 20 lines; the report header shows the same count. Exit codes are unchanged.
- **`.tsx` parsing fix.** `.tsx` files containing JSX now index without parse errors and without lost symbols (details under Fixed).

### Changed

- **JavaScript module-pattern symbols.** The index now extracts functions from IIFE, UMD and revealing-module bodies, function expressions assigned to variables, object-literal methods, and `exports.x =` / `module.exports =` assignments. It also extracts one level of functions nested inside IIFE/UMD module functions, such as `initReport.renderHeader`. Files using these patterns gain real symbols and coverage attribution instead of false `slow + 0 cov` findings. JavaScript symbol counts will rise on affected projects. Callbacks, deeper nesting, prototype assignments, AMD `define()` and generator functions remain outside the symbol model; call/string extraction for module-pattern functions is still limited.
- **JavaScript auto scope and report scope agree.** Auto scope skips a top-level `agents/`, hidden agent/skill directories, via's Vitest harness files and test/coverage output directories, including `htmlcov`, `playwright-report`, `test-results` and `storybook-static`. `src/agents/` and ordinary `scripts/` remain eligible. A note reports skipped agent-folder files. An explicit `--js-source DIR` bypasses these auto exclusions; `node_modules`, `.via`, `.git` and test-named files stay excluded. JavaScript symbol coverage is limited to the run's source roots. Roots inferred from Vitest `coverage.include` or tsconfig still use the report's auto exclusions; use explicit `--js-source` when measuring an otherwise excluded directory. Python scope is unchanged.

- **`via coverage run` now defaults to `--source auto` (auto-detected Python packages and JS/TS source dirs) instead of measuring the whole project; whole-project runs use `--source .` and omit tests, `.venv`, `node_modules` and build output; coverage numbers will differ from 0.2.0.** v0.2.0 measured the whole project unless you passed `--source`. Now, with no `--source`/`--js-source`, via picks the real source packages and directories and excludes tests, `.venv`/`venv`, `node_modules`, hidden directories, `build`/`dist`, `*.egg-info`, `.tox`, and for JavaScript also `*.d.ts` and `*.min.js`, so tests and dependency/build directories no longer appear as measured targets. A project-local vendor directory (for example `vendor_x/`) is not in that list: it is excluded only when auto narrows to real source roots, and it stays measured under `--source .` and in the whole-project fallback. Percentages and module lists will therefore differ from earlier runs; the report's `source scope changed (was ..., now ...)` line says so when you compare against an older run. To restore the v0.2.0 behavior use `--source .` (Python) and `--js-source .` (JavaScript), which measure the whole project with the same standard omits (the same fallback is used, with a printed `Note:`, when nothing narrower is found). `--help` documents this.

- **Unified test-quality report.** `via coverage run` and `via coverage report` now write one HTML report for Python and JavaScript: a global All/Python/JS filter (URL hash, keyboard operable), per-language KPI cards with their own slow threshold (`--slow-threshold`, new `--slow-threshold-js`), `PY`/`JS` badges, "not run" banners and empty states, JavaScript symbol coverage (V8 gives no statement or branch figures), JavaScript assertion analysis (see Added), tool versions, import notes and the `Parse warnings` count. The page is built without `innerHTML` and the embedded data escapes `<`, `>`, `&`, U+2028 and U+2029.
- The report shows `Source scope:` in the header and on every KPI card, and the comparison with the previous run says `source scope changed (was ..., now ...)` when the measured scope differs (for example after the switch from whole-project to `auto`). History snapshots now record per-language totals and the scope; older snapshots read as Python-only with an unrecorded scope.
- A failing pytest test now shows a FAILED badge and counts as flagged in the report (it used to look healthy when it covered code). Skipped tests are never flagged; JavaScript skipped tests are listed but left out of the totals. In the report data, `flagged_count` stays the quality-flag count (unchanged for existing consumers) and the new `flagged_total` is the user-facing number that includes failed tests.

- `.via/test_runs.json` is now read through a hardened loader: a symlinked or non-regular file is refused (warning, no run history imported), invalid JSON or `NaN` warns instead of crashing, and individual bad entries are skipped and counted instead of discarding the file. The pytest plugin records any outcome other than passed/failed/skipped as `error`.
- JavaScript per-test import (`via coverage import-contexts --language javascript`): never crashes on a locked or read-only index (clean error, nothing changed); a bad `VIA_JS_ROOTS`/`roots.json` fails closed with a non-zero exit instead of replacing the JS edges with none.

### Fixed

- **Parser upgrades refresh unchanged JavaScript files.** Incremental indexing now stores each language's symbol-parser version and re-parses that language when the version changes. Existing unstamped indexes refresh JavaScript once, so `via index` and `via coverage run` gain module-pattern symbols without `--force`; unchanged Python files are unaffected. A file that fails during the refresh can retain old symbols until it changes or `via index --force` is run.
- Duplicate names declared in separate IIFE/UMD scopes now use the first symbol and its body range consistently, preventing coverage from being attributed to the gap between unrelated function bodies.
- **`.tsx` files containing JSX now index cleanly.** via used the plain TypeScript grammar for `.tsx`, so every JSX element was reported as a parse error and symbols were lost. `.tsx` now uses the TSX grammar; `.ts` keeps the TypeScript grammar (angle-bracket type assertions still parse), and `.js`/`.jsx` are unchanged.

### Security

- **Trust model for `via coverage run`.** `via coverage run` executes the project's own pytest and Vitest code (`conftest.py`, plugins, `vitest.config.*`, `setupFiles`, tests) with your environment and without a sandbox; run it only on code you would run with `pytest` or `npx vitest`. `.via/`, `.coverage*` and Vitest output are produced by that code and are treated as untrusted input. `index`, `query`, `serve`, `import-contexts` and `report` never execute project code. The HTML report is a data artifact that is safe to share. Untrusted names printed by the new messages are escaped for control, ANSI and bidi characters.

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
