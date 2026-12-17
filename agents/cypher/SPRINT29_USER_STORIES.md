# Sprint 29 User Stories — Unified Python + JavaScript Test-Coverage Analysis

**Author**: Cypher (PM) | **Date**: 2026-12-15 | **Status**: Draft, awaiting Smith Gate 1
**Numbering**: STORY-VIA-286.. (Sprint 28 ended at 285; the "281" in the brief was the first Sprint 28 story, so we continue from 286 to avoid ID collisions)

## Problem
`via coverage run` gives per-test attribution, efficiency, redundancy, smelly-assertion and symbol-safety-net
analysis for Python only. The repo's JS (Vitest, ~188 tests; web UI in via/web/static) is invisible to the report,
even though Vitest already emits Istanbul `coverage-final.json`. Developers want ONE report covering both
languages, with JS analysis built on via's tree-sitter AST (`JavaScriptParser`) like Python's uses `ast`.

## Findings that shape scope
- `import_contexts` is already language-agnostic downstream: `_link_covered_symbols` maps {test_id: {file: lines}} to symbols
  via parser ranges. The JS gap is (a) producing per-test line sets, (b) test-run metadata, (c) JS test AST analysis.
- `_iter_symbol_ranges` yields only classes/methods/functions; JS module-level arrow functions are FunctionEntity (fine),
  but callbacks and `const x = ...` globals are not symbols. Python gets body-range tightening (`_python_body_ranges`); JS has no equivalent.
- `JavaScriptParser` (tree-sitter, JS+TS) extracts symbols/imports/calls but NOT `describe`/`it`/`test` blocks or `expect(...)` assertions.
  Per-test AST smell analysis needs a new JS test-structure extraction.
- Vitest/Istanbul coverage is whole-run. Per-test attribution is the central technical risk (see OQ-1).
- `coverage_report.py` `build_test_quality_data` assumes pytest node ids, coverage.py `.coverage` arcs, and Python AST; it is 2,100 lines.

## Summary table
| Story | Priority | Depends on | Notes |
|---|---|---|---|
| 286 | P0 | none | Commit pending work, including Python `--source auto` |
| 293 | P0 defect | none | `.tsx` JSX grammar fix; blocks 287, 288, 290 |
| 287 | P0 | 293 | Per-test JS capture |
| 288 | P0 | 293, 287 | JS `covered-by` via AST |
| 289 | P0 | 288 | Combined report |
| 290 | P1 | 293, 287 | JS assertion smells |
| 291 | P1 | 287 | CLI ergonomics, detection, degradation |
| 294 | P1 | 286, 288 | `--source auto` default (user decided), JS/TS half, overrides, opt-out, `source_scope` |
| 292 | P2 | all | Dogfood, stretch |

Suggested order: 286 and 293 first (parallel), then 287, 288, 289, then 290, 291, 294, 292.

## Stories (priority order)

### STORY-VIA-286 (P0): Commit the pending `via coverage run` work
As the maintainer, I want the uncommitted pipeline work landed so Sprint 29 builds on a clean, reviewed base.
- AC1: Makefile, conftest.py, pyproject.toml, via/commands/coverage.py, coverage_report.py, via/pytest_plugin.py,
  tests/unit/test_coverage_run_pipeline.py are reviewed (Morpheus), security-checked (Switch) and committed on main
  only after explicit user authorization per docs/SDLC.md section 6.
- AC2: `make test` green; stray `.agents`/`.claude`/`.codex`/`.gemini` untracked tooling dirs are explicitly decided (commit vs gitignore), not silently swept in.
- AC3: `coverage/via-test-quality-report.html` regeneration policy decided (tracked artifact vs ignored).
- AC4: The already-built Python `--source auto` work (`discover_source_packages` in via/commands/coverage.py, with its 2 tests) is included in this commit and credited to STORY-VIA-291 AC5 (Python half) and STORY-VIA-294.

### STORY-VIA-287 (P0): Per-test JavaScript coverage capture
As a developer, I want each Vitest test's covered lines attributed to that test so JS shows up in the same per-test model as Python.
- AC1: One command run (no hand-picking) captures per-test line coverage for all `tests/js/**/*.test.js` (or the project's configured Vitest include).
- AC2: Test ids are stable and namespaced (e.g. `tests/js/utils.test.js::suite > test name`) and cannot collide with pytest node ids.
- AC3: A failing JS test does not abort capture; its status is recorded.
- AC4: Output is a documented intermediate artifact under `.via/` consumed by the importer; no change required to the user's `vitest.config.js` beyond what `via coverage run` injects at invocation (no permanent config edits without consent).
- AC5: Missing Node/Vitest degrades gracefully: Python-only run proceeds with a clear notice (see 291).

### STORY-VIA-288 (P0): JS coverage becomes `covered-by` edges via the AST
As a developer, I want JS symbols linked to the JS tests that cover them, using the same `covered-by` relationship as Python.
- AC1: JS per-test line data is imported through the existing `_link_covered_symbols` path using `JavaScriptParser` symbol ranges; no second relationship type (consistent with the Sprint 27 decision).
- AC2: Executable-body range tightening for JS (analogue of `_python_body_ranges`) so a function declaration line executed at import time does not mark an unused function covered.
- AC3: JS and TS (`.ts/.tsx`) files supported wherever `JavaScriptParser` supports them; Dart explicitly not (non-goal).
- AC4: JS test runs (status, duration, last-run) land in `test_runs` alongside pytest rows; `import-contexts` clears and re-imports both languages together (existing stale-data / shrink warning logic still applies, now per language so a Python-only run does not wipe JS data and vice versa, or the behavior is explicitly documented).
- AC5: `via query` can answer "which tests cover this JS function" and "what does this JS test cover" using existing syntax.

### STORY-VIA-289 (P0): One combined report with a language dimension
As a developer, I want a single HTML report covering Python and JS, with language visible and filterable.
- AC1: `via coverage run` runs both suites by default when JS tests are detected, producing one report file.
- AC2: Every existing section (KPIs, slow/low-coverage/overlapping tests, module coverage, symbol lookup, hierarchy heatmap) includes JS data; each row/test shows a language badge and a Python/JS/All filter is available.
- AC3: KPIs are shown overall and per language; thresholds (slow, redundancy) apply per language since Vitest tests are ms-scale and pytest tests are not comparable on one threshold (or one threshold is justified).
- AC4 (amended 2026-12-16, Morpheus plan 3e / ADR-29-4 A2; CONFIRMED by Cypher): Overlap/redundancy is computed within a language only (a JS and a Python test never "overlap"). Python overlap compares covered lines (unchanged). JS overlap compares covered-symbol (function) sets, not lines, because JS line sets are not stored in the DB. Known limitation: two JS tests that touch the same functions but different lines look identical, so SLOW + OVERLAP can be over-reported for JS. Whenever JS is in view the overlap note must read exactly: `JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.` (the `symbols (JavaScript)` header alone is not sufficient) and a test asserts it. The union-of-test-lines count is dropped (it was never an AC). Line-level JS overlap is a Sprint 30 backlog follow-up.
- AC5: Before/after history and comparison (`_update_coverage_history`) work with mixed-language runs.
- AC6: Report remains self-contained/offline; Smith UX review of the language filter and badges required.

### STORY-VIA-293 (P0 defect, prerequisite for 287, 288, 290): `.tsx` files with JSX must parse
As a developer indexing a React/TypeScript project, I want `.tsx` files with JSX to index cleanly, because today via parses `.tsx` with the plain TypeScript tree-sitter grammar and every JSX element is a parse error (reported by the user in other projects; verified: `language_typescript()` gives `has_error=True` on a typed component with JSX, `language_tsx()` gives False).
- AC1: A `.tsx` file containing JSX (typed component, fragments, props, nested elements) indexes with no `parse_error` and yields its functions, classes and imports as symbols.
- AC2: `.ts` files using angle-bracket type assertions (`<Foo>x`) still parse without error (they are invalid under the TSX grammar, so `.ts` must keep the plain TypeScript grammar).
- AC3: `.jsx` and `.js` files with JSX still parse as before (no regression).
- AC4: A mixed repo (`.ts`, `.tsx`, `.js`, `.jsx` together) indexes with each file using the right grammar; grammar choice is by extension only.
- AC5: Regression tests cover each case above, including a fixture that fails on the pre-fix code.
- AC6: A file that genuinely fails to parse is still indexed with whatever valid symbols the partial parse recovered, `parse_error` is recorded, and the failure is never silent. Exact output (ADR-29-9, Task 1.0), asserted by tests: nothing is printed when there are zero warnings; otherwise the header `Parse warnings: <N> file(s)`, then one line `  <path>: <message>` per failing file, where `<message>` is user-readable: `syntax error near line <L>` (from the first ERROR/MISSING node) or `file too large to parse`; raw tree-sitter output and source snippets are never shown. At most 20 file lines, then `  +<M> more` when N > 20 (M exact). Total output bounded (8 KiB). Printed once, at the end of `via index`, repeated in step 1 of `via coverage run`, and the same count appears in the report header (Task 4.3). Exit code is unchanged (non-fatal). Paths and messages pass `safe_display()` (AC7). Trace: Task 1.0, Task 1.4a, Task 4.3.
- AC7 (Switch C24): Every untrusted string printed (file paths, parse messages) passes one shared `safe_display` helper that escapes control characters, ANSI/OSC escape sequences, and bidi/zero-width characters, collapses newlines, and truncates long values. Tests use file names containing `ESC[31m`, `\r`, and U+202E and assert escaped output.
- Dependencies: 287, 288 and 290 depend on this; schedule first in Phase 1.

### STORY-VIA-290 (P1): AST-based assertion-smell analysis for JS tests
As a developer, I want the same "smelly test" detection for Vitest tests that Python tests get.
- AC1: Using the tree-sitter AST (reuse JavaScriptParser's parser/grammar, extend it for `describe`/`it`/`test`/`expect`), each JS test reports assertion count and smell flags.
- AC2: Smells at parity where meaningful: no assertions, tautologies (`expect(true).toBe(true)`, `expect(x).toBe(x)`), `.not.toThrow`-only / swallowed try-catch, assertions in unreachable/never-invoked callbacks, empty-literal loops, `expect(...)` with no matcher call. Parity list finalized by Morpheus/Trin; Python-only smells (fixture attribution) are out.
- AC3: Shared helpers/`beforeEach` assertions are attributed so helper-based tests are not false positives (analogue of `_resolve_shared_fixture_attribution`).
- AC4: Smell results appear in the combined report next to Python's with the same presentation.
- AC5: Fixture corpus of JS test snippets (good + each smell) under tests/ proves detection, with a zero-false-positive check against this repo's own ~188 Vitest tests (about 188 `it(` sites; originally estimated at 109) (any hit either fixed or triaged).

### STORY-VIA-291 (P1): CLI ergonomics, detection and graceful degradation
As a developer, I want `via coverage run` to just work for Python-only, JS-only and mixed projects.
- AC1: Auto-detect JS tests (vitest/jest config or package.json test script); flags to force/skip: e.g. `--no-js` / `--no-python` (names for Morpheus).
- AC2: Clear, actionable errors for missing `node`, `npx`, `vitest`, coverage provider; Python-only behavior unchanged and regression-tested.
- AC3: `pyproject`/docs list the optional JS prerequisites; README and `docs/` coverage section updated.
- AC4: `make test-coverage` exercises the combined pipeline on this repo.
- AC5: Source auto-detection for the Python half (`discover_source_packages`, already built, committed under STORY-VIA-286 AC4) is covered by tests and its printed line follows STORY-VIA-294 AC3; the user-facing source-selection behavior (default, overrides, opt-outs) is specified in STORY-VIA-294 and is not duplicated here.

### STORY-VIA-294 (P1): `--source auto` source-target auto-detection (Python and JS/TS)
As a developer, I want `via coverage run --source auto` to pick the right code to measure so tests, configs, vendored and build output never show up as "covered targets".
Python half is already built (uncommitted; lands under STORY-VIA-286): `discover_source_packages` selects top-level Python packages, 2 tests. This story covers the JS/TS half and the shared UX.
- AC1: For JS/TS, auto selects source directories from the index, excluding tests (`tests/`, `__tests__`, `*.test.*`, `*.spec.*`), config files, `node_modules`, `dist`, `build`, `coverage`, hidden dirs, `*.d.ts` and `*.min.js`.
- AC2: Precedence, highest first: `--js-source` flag > vitest `coverage.include` > tsconfig `include` > index-derived directories > whole project with an explicit note that nothing narrower was found.
- AC3: The run prints what it chose and why, one line per language, e.g. `Auto-detected Python sources: via` and `Auto-detected JS sources: src (from tsconfig include)`; exact wording is tested.
- AC4: When nothing is found for a language, the run prints a clear note, falls back to the whole project for that language (tests/node_modules still excluded), and does not fail.
- AC5: Verified on three layouts: `src/` layout, monorepo (multiple packages, each with own src), and flat (sources at root).
- AC6: Tests, `node_modules`, `.venv` and hidden dirs never appear as covered targets in the report in any mode, auto or explicit.
- AC7: Python-only and JS-only projects behave correctly (the other language's detection is skipped silently).
- DECIDED by the user (no longer open): `--source auto` is the DEFAULT for `via coverage run`; an explicit `--source` / `--js-source` overrides it; the whole-project fallback omits `tests/` and `.venv`.
- AC8 (new default): With no `--source`/`--js-source` flags, `via coverage run` behaves as `--source auto` for both languages; bare `--source auto` also resolves both languages (Python via `discover_source_packages`, JS/TS via the index). Trace: Task 0.2a (Python default flip), Task 2.2a (JS), Task 2.3 (CLI defaults).
- AC9 (override): An explicit `--source` (Python only) or `--js-source` (JS only) replaces auto-detection for that language only; the other language stays on auto. Printed as `Python sources (--source): pkg` / `JS sources (--js-source): src`. Explicit roots are validated (inside the project, realpath/symlink-safe per Switch C21); invalid ones fail with exit code 2 and an escaped message (C25). Trace: Task 2.2a, Task 2.3, Task 2.5 (Switch gate).
- AC10 (whole-project fallback): When detection finds nothing for a language the run falls back to the whole project for that language, omitting tests, `.venv`, `node_modules` and build output, and prints exactly (ADR-29-10): `Note: no <Python|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)` The test asserts this literal. Trace: Task 0.2a, Task 2.2a.
- AC11 (whole-project opt-out, FINAL, accepted by Morpheus in ADR-29-10): `--source .` (Python) and `--js-source .` (JS) are both accepted as the explicit whole-project request for that language, with the same standard omits as the fallback (tests, `.venv`, `node_modules`, hidden dirs, build output; JS also `*.d.ts`, `*.min.js`). Bare `--source auto` resolves both languages. `--help` documents `--source . --js-source .` with the one-line text from ADR-29-10 (asserted verbatim). Trace: Task 2.2a, Task 2.3.
- AC12 (visible scope): The report header and every KPI card show `Source scope: <roots>` (for example `Source scope: Python: via; JavaScript: src` (shipped form) or `Source scope: whole project (fallback)`). The history snapshot records `source_scope`, and the comparison shows `source scope changed (was <old>, now <new>)` when it differs, including a legacy snapshot with no `source_scope` compared with an `auto` run. CHANGELOG (`Changed`) and `--help` describe the new default. Trace: Task 4.2, Task 4.3, Task C.4, Task 6.1.
- AC13 (Switch C24/C25): All `Auto-detected ...` and `Note:` lines and errors echoing user-supplied roots pass the shared `safe_display` helper (directory names are untrusted); tests include a directory named with ANSI/bidi characters. Trace: Task 0.2a, Task 2.2a, Task 2.5.

### STORY-VIA-292 (P2, stretch): Dogfood and quality gate on via's own JS
As the maintainer, I want the new analysis run on via's own web UI JS and its findings triaged.
- AC1: Report generated for this repo; JS smells/uncovered symbols in `via/web/static/*.js` triaged into backlog items (not necessarily fixed this sprint).
- AC2: Sprint retro records baseline JS numbers (tests, % symbols covered, smells).

## Scope decisions
In scope: `.tsx` grammar fix (293), source auto-detection for Python and JS/TS (294), Vitest (JS/TS unit tests), one combined report, per-test `covered-by` for JS, JS assertion smells via tree-sitter, status/duration for JS tests.
Non-goals (this sprint):
- Playwright E2E (tests/e2e): browser-driven, coverage needs browser V8 coverage plumbing and is a different attribution model. Backlog candidate. Its test files must not be mistaken for Vitest tests (config include keeps them separate).
- Dart/Flutter tests and Jest/Mocha/Node-test runners (Vitest only; runner abstraction left as an extension point if Morpheus finds it cheap).
- Branch/arc-level and line-level overlap for JS (Python has line/arc overlap; JS overlap is covered-symbol-level this sprint per STORY-VIA-289 AC4; line-level is a Sprint 30 follow-up).
- New relationship types or schema redesign beyond what language tagging needs.
- Pushing/releasing (v0.3.0 packaging is a separate decision for Tank/user).
- The pre-existing backlog items (boolean queries, DatabaseStore split) stay deferred.

## Open Questions for Morpheus
- OQ-1 (central): Per-test JS attribution mechanism. Options: (a) one Vitest run per test file with Istanbul/V8 coverage (file-level attribution only, cheap but coarse; does it satisfy "per test"?); (b) per-test via a custom Vitest reporter/setup hook using V8 coverage snapshots between tests (`node:inspector` Profiler.takePreciseCoverage in a setup file `beforeEach/afterEach`), true per-test; (c) run each test in isolation with `-t` (too slow?). Which is feasible with Vitest 5 + jsdom, and what is the overhead on 109 tests?
- OQ-2: V8 byte-offset ranges vs Istanbul line maps: which do we normalize to line sets, and do we need source maps for TS?
- OQ-3: Where does JS test-structure extraction live: extend `JavaScriptParser`/`ParseResult` (new entity for test blocks) or a separate analyzer module beside `_js_body.py`? Can index-time symbols for `it(...)` blocks double as the "test symbol" the report needs?
- OQ-4: `coverage_report.py` is 2.1k lines Python-specific. Refactor into a language-adapter seam (pytest/coverage.py vs vitest) first, or bolt on? Effect on `build_test_quality_data` signature and on the payload schema/D3 front end.
- OQ-5: Test-id namespacing and `test_runs` schema: is a `language` column needed, or is it derived from the test symbol's path?
- OQ-6: Shrink-warning and stale-data deletion (`delete_symbols_by_file('<test>')`, `clear_test_runs`) are global today; how to make them per-language safely?
- OQ-7: JS body-range tightening and symbols for callbacks/`const` globals (currently not symbols): sufficient for useful "symbol safety net" numbers?
- OQ-9: Grammar selection for 293: pick `language_tsx()` vs `language_typescript()` by extension only, or fall back to the other grammar on error? Where is the parse-error count surfaced (index summary, `via status`)?
- OQ-11: CLOSED. Morpheus accepted `--source .` and `--js-source .` as the whole-project opt-out (ADR-29-10); see STORY-VIA-294 AC11.
- OQ-10: Where does JS source detection read vitest `coverage.include` and tsconfig `include` from (parse config files directly vs ask Node), and how are JSON-with-comments tsconfigs handled?
- OQ-8: Sizing: is 289 plus 287 achievable in one sprint, or should 290 slide to Sprint 30 if OQ-1 lands on the expensive option?

## Handoff
Smith Gate 1 (user value/discoverability, language filter UX) -> Morpheus (architecture, OQ-1..8) -> Smith Gate 2 -> Switch -> Mouse.
