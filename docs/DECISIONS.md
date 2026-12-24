# Architecture Decision Records

> **TL;DR** Durable architecture decisions for via. Sprint 29's unified Python + JavaScript test-quality analysis is ADR-29-1 to ADR-29-10. The JS module-pattern extraction and source-scope follow-up is ADR-30-1 to ADR-30-2. Each entry gives status, context, decision, consequences and source pointers. Where an entry lists no alternatives, the source plan did not record any, and none are invented here.

## Contents

- [Conventions](#conventions)
- [Sprint 29 index](#sprint-29-index)
- [ADR-29-1: Per-test JS attribution by in-process V8 precise coverage](#adr-29-1-per-test-js-attribution-by-in-process-v8-precise-coverage)
- [ADR-29-2: Normalize V8 ranges to line sets; body-range tightening](#adr-29-2-normalize-v8-ranges-to-line-sets-body-range-tightening)
- [ADR-29-3: JS test analysis in a report-time analyzer module](#adr-29-3-js-test-analysis-in-a-report-time-analyzer-module)
- [ADR-29-4: Language-adapter seam first, characterization-tested](#adr-29-4-language-adapter-seam-first-characterization-tested)
- [ADR-29-5: Per-language stale data and schema v9](#adr-29-5-per-language-stale-data-and-schema-v9)
- [ADR-29-6: Test-id namespacing](#adr-29-6-test-id-namespacing)
- [ADR-29-7: One report, one DB, language as a dimension](#adr-29-7-one-report-one-db-language-as-a-dimension)
- [ADR-29-8: Run matrix, CLI and degradation contract](#adr-29-8-run-matrix-cli-and-degradation-contract)
- [ADR-29-9: Parser routing and parse-error surfacing for TS/TSX/JSX](#adr-29-9-parser-routing-and-parse-error-surfacing-for-tstsxjsx)
- [ADR-29-10: Source-root resolution for both languages](#adr-29-10-source-root-resolution-for-both-languages)
- [ADR-30-1: Shared bounded extraction of JS module-pattern symbols](#adr-30-1-shared-bounded-extraction-of-js-module-pattern-symbols)
- [ADR-30-2: Shared JS auto exclusions and report source scope](#adr-30-2-shared-js-auto-exclusions-and-report-source-scope)

## Conventions

- **Status** values: Proposed, Accepted, Rejected, Deprecated, Superseded. "Accepted (amended ...)" means the original decision stands and the listed amendments refine it.
- **Deciders** are the persona or user who made the call; Morpheus is the architect of record for Sprint 29. Gate conditions come from Smith (UX) and Switch (security) and are cited where they shaped a decision.
- **Source** lines point at the authoritative working document. The originals are long; this file keeps the decision, the reason and the cost.
- Template: `agents/templates/_template_DECISION.md` (condensed: drivers and options are folded into Context and Alternatives).

## Sprint 29 index

Sprint goal: one `via coverage run` report analysing Python (pytest) and JavaScript (Vitest) with per-test attribution, AST-based JS test analysis, per-language KPIs and a global language filter.

Primary source for every Sprint 29 ADR below: `agents/morpheus/SPRINT29_PLAN.md` (written 2026-12-15, inputs `agents/cypher/SPRINT29_USER_STORIES.md` STORY-VIA-286..294 and `agents/smith/SPRINT29_GATE1.md`). Amendments cite their own sources; Sprint 30 follow-up entries list theirs separately.

| ADR | Decision in one line | Status |
|---|---|---|
| 29-1 | Per-test JS coverage from in-process V8 precise coverage, one Vitest run, injected setup file | Accepted (amended A1: size-honest overhead budget) |
| 29-2 | V8 ranges become line sets; Python-side tree-sitter body ranges tighten them | Accepted |
| 29-3 | JS test analysis is a new report-time module, not part of the parser; smell list ratified in Task 5.1 | Accepted (amended: ratified smell list, resolver caps) |
| 29-4 | Introduce a minimal `TestLanguageAdapter` seam first, behind a golden-payload test | Accepted (amended A2: JS overlap by symbol sets) |
| 29-5 | `test_runs.language` (schema v9), per-language clear, visible "not run" banners | Accepted |
| 29-6 | JS test ids are `file::suite > title`, `#n` for duplicates; `language` column is authoritative | Accepted |
| 29-7 | One DB, one report, language as a dimension; per-language KPIs and thresholds | Accepted (amended: `flagged_total`, template split, union count dropped) |
| 29-8 | Detect by intent, then resolve tools; flags, degradation and process-execution rules | Accepted |
| 29-9 | `.tsx` gets the TSX grammar; parse errors become visible `Parse warnings` | Accepted |
| 29-10 | `--source auto` default for both languages, whole-project opt-out, validated roots | Accepted (amended: safety net scoped to resolved roots) |

---

## ADR-29-1: Per-test JS attribution by in-process V8 precise coverage

- **Status:** Accepted. Amended 2026-12-16 (A1, overhead budget).
- **Deciders:** Morpheus. Amendment A1: Morpheus (Task 2.4 decision), with Smith condition 2 and 3 on the accepted limit.
- **Date:** 2026-12-15 (A1: 2026-12-16)
- **Related:** STORY-VIA-287; Smith Gate 1 item 8; ADR-29-2, ADR-29-8.

### Context

via needs, for every Vitest test, the set of source lines it executed (the JS equivalent of pytest-cov dynamic contexts). Prototype evidence in the plan section 0: V8 precise coverage taken in-process works for all 109 prototype tests without per-test-file runs, at roughly +6 to 15% wall time on that suite.

### Decision

Run Vitest once for the whole project. `via` generates `.via/js/vitest.via.config.mjs`, a wrapper that `mergeConfig`s the user's own config and adds `setupFiles`, `reporters: ['default', 'json']` and `pool: 'forks'`. The user's `vitest.config.js` is never edited. A helper script shipped as package data (`via/data/js/via_vitest_setup.mjs`) is copied into `.via/js/` per run. It discards a baseline coverage take in `beforeAll`, takes one `Profiler.takePreciseCoverage` per test in `afterEach`, converts ranges to line sets in Node and appends per-worker `.via/js/cov/<pid>.json` (`{test_id, status, lines}`). Python reads only JSON line sets, never V8 ranges. Skipped and todo tests get their status from the JSON reporter output (`.via/js/results.json`), merged by id.

### Alternatives

| Option | Outcome |
|---|---|
| (a) One Vitest run per test file | Rejected: coarse, cannot say "per test". |
| (c) `-t` filter, one process per test | Rejected: N process starts, infeasible at 109 tests and hopeless at 1000+. |
| `@vitest/coverage-v8` whole-run output | Rejected: no per-test dimension; `coverage-final.json` is not needed. |
| In-process precise coverage via setup file | Chosen. |

### Consequences

- Requires `pool: forks`; `isolate: false` and `vmThreads` are unsupported, so the wrapper forces isolation and warns when it overrides the user's setting.
- Question OQ-8 resolved: STORY-VIA-290 (assertion analysis) stays in the sprint because the expensive branch of OQ-1 did not materialise.
- The Python side stays free of V8 detail; the only contract is the JSON line-set artefact.
- Superseded by BKL-CAPTURE-1 (CAP-2.1): the generated wrapper config, the per-run copy of the setup file, `config.json`, `roots.json`/`VIA_JS_ROOTS` and the `SHA256SUMS` pins are gone. `via install` writes the setup file once into `.via/js`, the owner lists it in `setupFiles`, and `VIA_CAPTURE=1` (set by the `via:vitest` task and by `via coverage run`) turns capture on; the trust boundary is the installed via version.

### Amendment A1 (2026-12-16): overhead budget is per-test

- **Evidence (N=7 alternating runs, this repo, 129 jsdom tests):** plain 2.177 s, capture 3.0 s, +0.85 s (+39%). The js_only fixture (11 tests) cost +0.08 s (+13%). About 1.06 s of the roughly 1.25 s in-hook time is `Profiler.takePreciseCoverage` walking every loaded script (jsdom loads about 1000), roughly 6.6 ms per test and independent of test duration. A percentage of wall time is therefore the wrong unit.
- **Budget now:** PASS when overhead is at most `max(10% of plain, 0.5 s)` OR at most `8 ms x tests + 0.2 s`, and in all cases at most +1.0 s on this repo's 129-test suite (regression ceiling). The 8 ms figure is a regression guard and must not be weakened; Trin re-measures at Phase 5.
- **Alternatives judged:** `NODE_V8_COVERAGE` writes only at process exit (no per-test boundary); `getBestEffortCoverage` does not reset counters and has the same walk; the inspector has no per-script filter; `callCount: false` loses lines. Nothing keeps per-test attribution cheaper, so no prototype was built.
- **Accepted limit (Smith condition 2):** off this repo the per-test clause is unbounded (about 8 s at 1000 tests). The only user-side bounds are `--no-js` and `--js-arg`.
- **Deferred, not built:** opt-in `--js-granularity file` (file-level `<test>` symbols, changes the data model, needs a UX decision) is a Sprint 30 candidate in `agents/cypher/BACKLOG.md`.
- **Large-suite Note (Smith condition 3, shipped as Task 2.4a):** above 500 JS tests via prints once `Note: JS capture adds about <S> s for <N> tests (about 7 ms per test on jsdom suites). Use --no-js to skip JavaScript or --js-arg to narrow the run.` (`via/commands/js_runner.py`, threshold `LARGE_SUITE_TESTS`).

---

## ADR-29-2: Normalize V8 ranges to line sets; body-range tightening

- **Status:** Accepted.
- **Deciders:** Morpheus.
- **Date:** 2026-12-15
- **Related:** STORY-VIA-288 AC2-3; ADR-29-1, ADR-29-7.

### Context

V8 reports byte ranges into the transformed module. The prototype showed Vitest's transform preserves line numbers for JS and TS, and that sampling the first non-blank character of a line is inconsistent for headers: `export function f` reads as uncovered while a bare `function f` reads as covered. First tests in a file also inherit import-time execution when a test does a dynamic `import()`.

### Decision

- A source line is covered iff the innermost V8 range at the line's first non-blank character has a count above zero (per-test deltas). Source maps are applied through `@jridgewell/trace-mapping` only when the script carries a `sourceMapURL` (not observed under Vitest 5; kept defensively and covered by a TS + JSX fixture). The package is checked at start-up and a missing one degrades with a message.
- Recorded files are `file://` URLs under the project root, excluding `node_modules`, `.via` and test files; paths are realpath-checked and stored as POSIX relative paths, identical to `symbols.file_path`.
- Python-side AST tightening (`_js_body_ranges(abs_path)`, tree-sitter `statement_block` to first body statement line and closing line; arrow expression bodies use the expression's lines) replaces header-line sampling and is the single source of truth for what counts as "inside a symbol".
- Istanbul is out of the per-test path.

### Consequences

- Body-range tightening is mandatory, not optional (the header inconsistency makes sampled results unreliable).
- Documented limitation: callbacks and `const` globals are not symbols, so JS safety-net figures understate; module-level arrow functions and class methods (the web UI's code shape) are covered. Dart is unsupported.
- Risk accepted and mitigated: a future Vitest major that stops preserving line numbers would silently skew lines; the source-map path and a fixture asserting line equality guard it.

---

## ADR-29-3: JS test analysis in a report-time analyzer module

- **Status:** Accepted. Amended 2026-12-17 (Task 5.1 ratification of the smell list; Task 5.4 resolver and analyzer bounds).
- **Deciders:** Morpheus; smell list ratified by Morpheus on Trin's recommendations.
- **Date:** 2026-12-15 (ratified 2026-12-17)
- **Related:** STORY-VIA-290; ADR-29-4, ADR-29-9; `agents/morpheus/SPRINT29_TASK51_RATIFY.md`, `agents/morpheus/SPRINT29_TASK52_REVIEW.md`; `tests/fixtures/js_smells/README.md`; `agents/switch/SPRINT29_SECURITY_REVIEW.md` sections 20-22.

### Context

Python test-quality analysis (`_analyze_test_file_ast`) is already report-time. JS needs the same signal (assertion counts, smells) without polluting the symbol index.

### Decision

A new module `via/parsers/js_test_analyzer.py` (with `js_test_ids.py` for runtime-id matching), a peer of `_js_body.py`, analyses test files at report time through `JavaScriptParser.get_tree_sitter_parser(path)` (extension-only grammar routing). It is a pure function of (path, source), uses tree-sitter only (no regex over source), and is imported lazily by `JavaScriptAdapter.test_ast_info`; `coverage_report` does not import it and `via index` never calls it. Entry key is `(suite path, title template, occurrence)`; runtime ids are matched by exact title, else `it.each`/`describe.each` template tokens.

Rationale: index-time `it(...)` symbols would pollute the symbol index and `via query`; Python's equivalent is already report-time; no `ParseResult` schema churn.

### Alternatives

| Option | Outcome |
|---|---|
| Treat `it(...)` callbacks as symbols at index time | Rejected: pollutes symbol index and query output. |
| Extend `JavaScriptParser` / `ParseResult` | Rejected: schema churn, a stated non-goal. |
| Regex scraping of test files | Rejected: via stays AST-first. |
| Report-time analyzer module | Chosen. |

### Amendment: ratified smell list (Task 5.1, 2026-12-17)

The authoritative list, codes and counting/detection rules live in `tests/fixtures/js_smells/README.md` plus `manifest.json` (the oracle). Where the original plan bullet differs, the ratified list wins. Ratified decisions:

| # | Decision | Reason |
|---|---|---|
| 1 | Keep `mock-only-asserts` | Python parity, same presentation, already in `SMELL_META`. |
| 2 | New codes `no-matcher` (`expect(x)` with no matcher call) and `not-throw-only` (every assertion is `.not.toThrow()`) | Named by the story; more actionable than `no-asserts`; added to the closed `SMELL_META` allow-list (C11). |
| 3 | `broad-raises` only for `toThrow(Error)` / `toThrowError(Error)`; bare `toThrow()` is not flagged | Bare form is idiomatic; zero-false-positive criterion. |
| 4 | `shared_helpers` = `beforeAll` / `afterAll` only; `beforeEach` asserts are still added to each test's own `asserts` | Once-per-scope is "shared"; `beforeEach` is the test's own setup. |
| 5 | `conditional-only` also covers non-literal loops/callbacks (Python parity) | Same smell, same presentation. |

The full smell set is therefore: `no-asserts` (code is `no-asserts`, not the plan's `no-assert`), `tautology`, `swallowed-assert`, `broad-raises` (narrowed), `conditional-only` (includes empty-literal loops and never-invoked callbacks), `mock-only-asserts`, `no-matcher`, `not-throw-only`. Explicitly not added: missing-`await` detection, const-table heuristics, weak-but-not-provably-trivial matchers (`toBeTruthy` on a variable), regex over source. The plan's original "`toBeTruthy` on a literal" and "empty `[]` loop" items survive only in the forms the README defines.

Assertion and attribution rules recorded in the README and confirmed in the Task 5.2/5.3 review: counted assertions are static call sites; local assertion helpers add one per call; hook assertions attribute to every test the hook applies to; an unresolved or ambiguous runtime id, `it.todo`, a syntax error or an unreadable file yields no entry and the report says `assertion analysis: not available for JS` rather than `0 assertions`. The `%s` placeholder matches numeric text only when the arguments are numeric (confirmed by Morpheus as exact, not heuristic); wider shapes fall to "no entry or ambiguous", the safe direction.

### Amendment: bounded analyzer and resolver (Switch gate 5.4, 2026-12-17)

Switch found Medium SEC-P5-1 (hostile test files could make `via coverage report` hang or exhaust memory) and follow-ups P5-2, P5-4, P5-5. Fixed in commits `e8432bb` and `4f76a27`; gate cleared ("security gate (phase 5): No blocking findings"). The rule recorded as architecture: **a cap hit is always "no entry / not available", never an exception and never a less specific match.**

| Module | Cap | Effect on hit |
|---|---|---|
| `js_test_ids.py` | `MAX_RUNTIME_ID` 4096; `MAX_TEMPLATE_CHARS` 8192; `MAX_SUITE_DEPTH` 256; `MAX_PLACEHOLDERS` 32 | Template never tokenised or never matches |
| `js_test_ids.py` | `MATCH_STEP_BUDGET` 200,000 per template; `LOOKUP_STEP_BUDGET` 1,000,000 per lookup | Whole lookup answers "no entry" (P5-4: an exhausted template never falls back to an earlier, less specific match) |
| `js_test_analyzer.py` | `MAX_FILE_BYTES` 2 MiB | File returns `{}` |
| `js_test_analyzer.py` | `MAX_SCOPE_DEPTH` 256 (hard, equals the resolver limit) | Tests below it get no entry (P5-5). This supersedes the first fix's cumulative `MAX_PATH_ELEMENTS` 100,000 as the primary depth bound; the 10,000-deep fixtures now expect `entries: 0`, while C26 (no `RecursionError`, iterative walks) still holds |
| `js_test_analyzer.py` | `MAX_PATH_ELEMENTS` 100,000 (sets `truncated`, which disables the single-entry `#n` repeat fallback) | Remaining tests dropped |
| `js_test_analyzer.py` | `MAX_LABEL_DEPTH` 16, `MAX_LABEL_ELEMENTS` 100,000, `_LABEL_CHARS` 256, `MAX_HELPER_HOPS` 64 | Fixture-sharing under-counted on hostile files only (fails safe) |

File reads use `O_RDONLY|O_NONBLOCK|O_NOFOLLOW` with an `fstat` regular-file check (P5-2); resolver construction degrades on `OSError`, `ImportError` and `RuntimeError` (P5-3). All analyzer tree walks are iterative with an explicit stack (C26), enforced by a call-graph test and 10,000-deep fixtures for all six nesting kinds under `setrecursionlimit(300)`.

### Consequences

- Positive: no index-time cost or schema churn; a hostile test file cannot hang the report; zero-false-positive discipline (Task 5.3 repo run, every hit fixed or listed in `tests/fixtures/js_smells/TRIAGE.md`).
- Cost: a 928-line analyzer module (acceptable as one cohesive walker; split the `_is_tautology` family if Phase 6 adds smells); `JavaScriptAdapter` imports a private function from `via.web.api.coverage` (existing inversion, do not widen; candidate to move into `via/core`).
- Open follow-ups: Info items P5-6 and P5-7 are optional; the new smell codes and `%s` rule belong in `docs/ARCH.md` when that file exists (see Maintenance notes).

---

## ADR-29-4: Language-adapter seam first, characterization-tested

- **Status:** Accepted. Amended 2026-12-16 (A2, Phase 4 review).
- **Deciders:** Morpheus. A2: Morpheus (Task 4.5), concurring Smith Gate 4 ruling.
- **Date:** 2026-12-15 (A2: 2026-12-16)
- **Related:** STORY-VIA-289 AC2-4; ADR-29-7.

### Context

`coverage_report.py` is about 2.1k lines and Python-specific. Adding JS directly would risk the 1,410-test suite.

### Decision

Add only a minimal seam in `via/commands/test_languages.py`: a `TestLanguageAdapter` protocol (`parse_test_id`, `test_ast_info`, `overlap_sets`, `module_coverage`, plus `language`, `label`, `default_slow_threshold`), a `PythonAdapter` wrapping the existing functions verbatim, and a `JavaScriptAdapter`. `build_test_quality_data(...)` keeps its signature as a thin Python-compatible wrapper; a new `build_unified_quality_data` loops per language, tags each test `lang`, and computes overlap pools, classification and KPIs per language. The payload schema is additive (`tests[].lang`, `kpis_by_lang`, `languages`, `coverage_by_lang`; `kpis` retained). `get_test_efficiency` dispatches through the adapter (JS returns `mock_call_count=None`).

Gate: Phase 1 lands a golden-payload characterization test (Python-only fixture, byte-identical modulo additive keys) before any JS code.

### Alternatives

| Option | Outcome |
|---|---|
| Rewrite the 2.1k-line file around a language abstraction | Rejected: only the seam, wrappers not rewrites. |
| Seam first with golden-test gate | Chosen. Other options (for example extending the Python paths in place) are not recorded in the plan; the plan's risk table rates a `coverage_report.py` regression during the seam as Medium likelihood, High impact. |

### Amendment A2 (2026-12-16): JS overlap compares symbol sets, with a page warning

JS overlap uses DB symbol-id sets, not line sets (STORY-VIA-289 AC4 amended to match). Reasons: JS line sets are not in the DB; re-reading `.via/js/cov` at report time adds an untrusted-input read for a secondary signal; symbol sets match the tightened body ranges. Effect: two tests touching the same functions but different lines look identical, so SLOW + OVERLAP can be over-reported for JS, the unsafe direction for "delete this test". Mitigation (required and shipped): when JS is in view the overlap note reads `JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.` (`JS_OVERLAP_NOTE` in `via/data/report/report.js`). Python keeps branch arcs. Line-set overlap for JS is on the Sprint 30 backlog.

### Consequences

- The golden test pins Python behaviour; JS cannot regress it.
- Mild debt: `JavaScriptAdapter` and `PythonAdapter` import private helpers from `via.web.api.coverage` (see ADR-29-3 consequences).

---

## ADR-29-5: Per-language stale data and schema v9

- **Status:** Accepted.
- **Deciders:** Morpheus; Smith Gate 1 item 7 and Gate 2 R2.
- **Date:** 2026-12-15
- **Related:** STORY-VIA-288 AC4; OQ-5, OQ-6; Task 1.3.

### Context

A `--no-js` run must not wipe JS data and vice versa. Failed, skipped and zero-coverage tests have no test symbol, so language cannot be derived from symbols alone.

### Decision

- Migration **v9**: `ALTER TABLE test_runs ADD COLUMN language TEXT NOT NULL DEFAULT 'python'` (existing rows are Python by construction; idempotent via the `_ensure_*_column` pattern) plus `idx_test_runs_language`. Test symbols (`symbol_type='test'`, file `<test>`) set `symbols.language` (column exists since v6).
- Store: `clear_test_runs(language=None)`, `delete_test_symbols(language)`, `count_test_symbols(language)`; `import_contexts(..., language='python')` and new `import_js_contexts`. Each clears only its own language. The shrink warning names the language (`JavaScript: this import covers 12 tests, 100 were previously tracked...`).
- Report behaviour for a language not run in this invocation: a text banner above the KPI cards, `role="status"`, in three literal forms: `JavaScript: not run (<reason>)`, `... - showing results from <timestamp>`, `... - no data`. Stale-language cards and rows carry a visible `stale` marker. Never silent, never "0 JS tests". A project with no JS intent shows no banner, filter or JS cards; a JS project run with `--no-js` does show the banner.

### Consequences

- A `language` column is required rather than derived, at the cost of one more column and index.
- Python-only users see no JS surface (R8); mixed users get an explicit signal when data is stale.

---

## ADR-29-6: Test-id namespacing

- **Status:** Accepted.
- **Deciders:** Morpheus; Smith Gate 1 items 3 and 6.
- **Date:** 2026-12-15
- **Related:** OQ-5; STORY-VIA-288.

### Decision

Pytest ids are unchanged. A JS id is `tests/js/utils.test.js::esc > escapes ampersand` (POSIX relative file, `::`, suite path joined by ` > `, title). Duplicate titles in one file get a deterministic `#2`, `#3` suffix in declaration order (same rule in the setup file and the analyzer). `_parse_test_nodeid` stays pytest-only; the JS adapter owns `parse_test_id`. The UI shows `PY`/`JS` badge text plus the path, never colour alone. `tid.split('::',1)[0]` file rollups remain valid.

### Consequences

- Collision-free because the file part carries a JS/TS extension (never `.py`) and `test_runs.language` is authoritative for classification.
- Alternatives: the plan records none for this ADR.

---

## ADR-29-7: One report, one DB, language as a dimension

- **Status:** Accepted. Amended 2026-12-16 (Phase 4 review, Task 4.5) and by the Phase 4 implementation deviations.
- **Deciders:** Morpheus; Smith Gate 1 items 4 and 5; Cypher for the Phase 4 copy decisions.
- **Date:** 2026-12-15 (amendments 2026-12-16 to 2026-12-17)
- **Related:** STORY-VIA-289; ADR-29-4, ADR-29-5; `agents/cypher/SPRINT29_PHASE4_DECISIONS.md`.

### Context

Sprint 27 already decided one DB, one `<test>` symbol namespace and one `covered-by` edge type. JS must join that model rather than fork it.

### Decision

- Single `.via/index.db`, single namespace, single `covered-by` type. JS line sets enter through the existing, language-agnostic `_link_covered_symbols`, with `_python_body_ranges` generalised to a per-extension `body_ranges(abs_path)` dispatch.
- Overlap pools are filtered by language (a JS and a Python test never overlap) and the report says so.
- Thresholds per language: `--slow-threshold` (Python, default 0.5 s) and `--slow-threshold-js` (default 0.1 s); the active threshold shows on each KPI card.
- KPI layout in the All view: per-language cards side by side, with the blended "All" row de-emphasised (Smith #4).
- History: fingerprint is sha256 of the `.coverage` bytes plus the JS artefact bytes; snapshots gain `by_lang` (`total_tests, total_dur, slow_dur, flagged_count`); a snapshot without `by_lang` reads as Python-only; snapshots record `source_scope` and the comparison shows `source scope changed (was <old>, now <new>)` when it differs. Deltas are per language plus overall.
- JS module coverage: V8 provides no executable-line denominator, so the JS headline is **symbol coverage** (covered / total JS production symbols from `_compute_symbol_safety_net`), labelled "symbol coverage", never "module coverage". `stmts/branches` shows `n/a (JS)` with the explanation `V8 provides no executable-line denominator`.

### Amendments

1. **Union-of-test-lines count dropped (Task 4.5).** It existed only in the plan sentence, never in an acceptance criterion; the headline is symbol coverage only (Smith Gate 4 ruling 3 concurs).
2. **`flagged_total` versus golden `flagged_count` (Task 4.5).** `kpis['flagged_count']` stays golden-pinned and keeps its meaning (`flag != ok`). The additive `kpis['flagged_total']` is the user-facing number: failed or `flag != ok`, never skipped. It is defined once in `coverage_report._counts_as_flagged` and mirrored in `report.js`; any new consumer of "flagged" must use `flagged_total`. History reads `flagged_total` with fallback to `flagged_count` so old snapshots keep working. No new ADR was needed. Mild debt: two keys for one concept; collapse at the next payload version bump (Sprint 30 note).
3. **Python flagged semantics change (user-visible).** A failing pytest test now shows FAILED and counts as flagged (before, a failing test that covered code looked healthy). Recorded in CHANGELOG under `Changed`.
4. **Template split under `via/data/report/` (Phase 4 deviation, reported by Neo in `agents/CHAT.md` at the Phase 4 handoff).** The roughly 2.1k-line `_HTML_TEMPLATE` string moved out of `coverage_report.py` into `via/data/report/template.html` and `via/data/report/report.js`. `coverage_report._load_template()` inlines `report.js` into the page at import time, so the output is still one self-contained, offline HTML file. Both files ship as package data (`pyproject.toml`: `data/report/*.html`, `data/report/*.js`). Consequence: the front end is lintable and unit-testable under Vitest (`tests/js/report.test.js`), and the C11 template lint (no unsafe sinks, no `innerHTML`) applies to `report.js`. Other Phase 4 deviations noted at the same time: an optional fourth `symbols[]` element, `failed`/`skipped` flags, and the dropped union count.
5. **Overlap wording** follows ADR-29-4 A2 (symbol-set JS overlap with the page warning). The Python overlap note keeps its pre-Sprint-29 tail (`... high overlap with distinct assertions is a fixture-sharing candidate.`) per Cypher's N2 decision.
6. **Header and filter counts (Cypher N4).** The header shows `<total> tests (<n> skipped)` when uncounted JS skipped tests exist, so `total + uncounted` equals the All filter count; Python-only reports are byte-identical.

### Consequences

- Positive: Python reports are unchanged; JS arrives as additive keys; history stays backward compatible.
- Costs: JS coverage is symbol-level and not comparable with Python's percentage (by design, labelled); two flagged keys until the next payload bump.
- Alternatives: the plan records none for the single-DB decision beyond the Sprint 27 baseline.

---

## ADR-29-8: Run matrix, CLI and degradation contract

- **Status:** Accepted.
- **Deciders:** Morpheus; Smith Gate 1 items 1, 2, 9 and Gate 2 R1, R8, R10.
- **Date:** 2026-12-15
- **Related:** STORY-VIA-291; ADR-29-5, ADR-29-9, ADR-29-10; Tasks 2.2, 2.3.

### Context

`via coverage run` must serve Python-only projects exactly as before, run Vitest when it can, and say precisely why when it cannot. This repo's `make test-coverage` is itself affected.

### Decision

- **Detect by intent, then resolve tools** (two separate steps). JS is detected iff `package.json` lists `vitest` or a `vitest.config.*` exists. Tools are then resolved: `node`, local `node_modules/.bin/vitest`, `@jridgewell/trace-mapping`. The `Detected:` line reports the outcome: `Detected: Python (pytest), JavaScript (vitest 5.1.1)`, or `... JavaScript (vitest) - not runnable: <cause>` with a Fix line, or `Detected: JavaScript (jest) - unsupported, skipping`. A Python-only project prints exactly `Detected: Python (pytest)` and nothing JS-related.
- **Flags:** `--no-js` / `--python-only`, `--no-python` / `--js-only` (both skips is an error, exit `EXIT_ERROR`, no report), `--slow-threshold-js`, `--js-arg ARG` (repeatable; values starting with `-` need the `--js-arg=--bail` form). Passthrough `-- ...` stays pytest-only.
- **Degradation:** auto-detected JS with a missing tool prints `JavaScript skipped: <cause>. Fix: <exact command>. Continuing Python-only.` and exit is unchanged; forced `--js-only` with missing tooling exits non-zero. The report banner states `JavaScript: not run (reason)`.
- **Progress:** Python-only keeps `[1/4]..[4/4]`; mixed is `[1/6] Indexing .. [6/6] Report`. The footer lists pytest, vitest and node versions and any forced `pool:forks`/`isolate:true` override.
- **Process execution:** never `npx` without `--no-install`; run `node_modules/.bin/vitest` as an argv list, `shell=False`, `cwd=root`, bounded timeout, inherited environment plus only `VIA_JS_OUT`, `VIA_JS_ROOTS` and `VIA_USER_CONFIG` (C4). Vitest exit codes 0 and 1 are analysable; any other is an error.
- **Behaviour change** (documented in `--help`, README and CHANGELOG): `via coverage run` now runs Vitest automatically when it finds it; opt out with `--no-js`.
- `make test-coverage` stays Python-usable without Node. Fixture projects `tests/fixtures/coverage_projects/{py_only,js_only,mixed,node_missing}` back the matrix; `node_missing` is simulated by a `PATH` scrub in a subprocess test.

### Consequences

- Existing users of this repo's `make test-coverage` get Vitest automatically; Node-less environments skip with a notice and exit 0.
- Trust model: running a coverage report runs the project's tests and its `vitest.config.*` (documented; `index`, `query` and `serve` never execute tests).
- More surface in `--help`; mitigated by one-line alias documentation.

---

## ADR-29-9: Parser routing and parse-error surfacing for TS/TSX/JSX

- **Status:** Accepted. Amends ADR-29-3 (analyzer obtains its parser through the routed accessor).
- **Deciders:** Morpheus; Switch C24, C26; Smith D2.
- **Date:** 2026-12-15
- **Related:** STORY-VIA-293 AC1-6; Tasks 1.0, 1.4a.

### Context

Evidence verified by the main agent: `_TS_EXTENSIONS` includes `.tsx` but only `language_typescript()` was loaded, so JSX in `.tsx` produced `has_error=True` there and `False` under `language_tsx()`. User-reported in other projects. Parse errors set `result.parse_error` and returned valid symbols, but the indexer only logged a warning, so the defect went unnoticed.

### Decision

- **Routing:** `.tsx` uses `tree_sitter_typescript.language_tsx()`; `.ts/.mts/.cts` stay on `language_typescript()` (angle-bracket assertions `<T>x` conflict with JSX under the TSX grammar); `.js/.mjs/.cjs/.jsx/.es/.es6/.jsm` use the JavaScript grammar. `_language_for_path` returns `'tsx'`; `ParseResult.language` stays `'typescript'` for `.tsx` so storage and queries are unchanged. Parsers are lazily created and class-cached (`_tsx_parser/_tsx_lang`).
- **Parse warnings stay non-fatal but become visible**, with an exact, assertable contract: nothing printed at zero warnings; otherwise `Parse warnings: <N> file(s)` then one `  <path>: <message>` line per file (`syntax error near line <L>` or `file too large to parse`, never raw tree-sitter output), at most 20 lines, then `  +<M> more`; every path and message passes `safe_display()` (C24); exit code unchanged. Surfaces: end of `via index`, step 1 of `via coverage run`, and the report header count. MCP/JSON outputs are unchanged.
- **C26:** the parser cache is keyed only on `{'javascript','typescript','tsx'}` (anything else raises `ValueError`), routing is by extension only, never file content; the max-size cap applies to `.tsx`.
- Public accessor `JavaScriptParser.get_tree_sitter_parser(path)` was added in Task 1.0 and consumed by the Phase 5 analyzer.

### Consequences

- Fix lands first (Task 1.0) because Task 2.0 fixtures, source detection and Phase 5 depend on it.
- Terminal injection through file or directory names is closed by one shared helper (`via/core/safe_display.py`), reused by ADR-29-10 output.
- Alternatives: the plan records none beyond keeping `.ts` on the TS grammar.

---

## ADR-29-10: Source-root resolution for both languages

- **Status:** Accepted. Amended 2026-12-17 (D1: Python symbol safety net scoped to the run's resolved roots).
- **Deciders:** the user (final decisions 2026-12-15 on the `auto` default and the fallback omit list); Morpheus (mechanism, additions); Switch (C9, C16-C26); Smith (D3-D5 copy).
- **Date:** 2026-12-15 (amendment 2026-12-17)
- **Related:** STORY-VIA-294, STORY-VIA-291; Tasks 0.2a, 0.3, 2.2a, 6.3; `agents/morpheus/SPRINT29_D1_REVIEW.md`, `agents/neo/SPRINT29_D1_FIX.md`.

### Context

Without roots, test files, `node_modules`, build output and `.venv` become `covered-by` targets and distort coverage and the symbol safety net. v0.2.0 measured the whole project by default.

### Decision

- **Flags:** `--source <pkg|dir|auto|.>` (repeatable, Python roots) and `--js-source <dir|auto|.>` (repeatable, JS/TS roots). Bare `--source auto` and the omitted default resolve both languages; explicit values never affect the other language. Whole-project opt-out per language: `--source .` and `--js-source .` (literal `.` accepted only in this form; `--source all` is rejected, one mechanism per language). Baseline of v0.2.0 with JS present is `--source . --js-source .`.
- **User decisions (final):** (1) `--source auto` is the default for `via coverage run`, replacing the whole-project default; (2) the whole-project fallback (auto finds nothing, or explicit `.`) omits `tests/*` and `.venv/*`. Architect additions to the standard exclude list: `venv/*`, `node_modules/*`, `.git/*`, `.via/*`, `build/*`, `dist/*`, `*.egg-info/*`, `.tox/*` (hidden dirs are covered by `.*`, `.via`, `.git`).
- **Omit mechanism:** coverage `omit` cannot be passed on the pytest-cov CLI, so in fallback mode only, via writes `.via/coveragerc` whose `[run] omit` is the user's resolved `run.omit` plus the standard excludes, copies only allow-listed `[run]` keys (C16; this repo relies on `patch = ["subprocess"]`, `parallel`, `sigterm`) and passes `--cov-config`. In auto mode no rc is written. The report's module-coverage reader applies the same exclusions in every mode.
- **Per-language fallback:** if auto finds nothing for one language, only that language falls back to whole project (tests and `node_modules` still excluded) with the literal `Note: no <Python|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)`; the run does not fail.
- **JS precedence:** `--js-source` > Vitest `coverage.include` (read inside the wrapper, written to `.via/js/roots.json`, only whitelisted glob forms understood, C22) > tsconfig `include` (string-aware tokenizer, C23) > index-derived > whole project with Note.
- **Output:** source lines print right after `Detected:` and before `[1/N]`, one per language, Python first: `Auto-detected Python sources: via`, `Auto-detected JS sources: src (from tsconfig include)`, or `Python sources (--source): pkg`. The report header and every KPI card show `Source scope: <roots>`; the history comparison shows `source scope changed (was <old>, now <new>)`.
- **Enforcement and validation:** the Node setup file prunes line sets to `VIA_JS_ROOTS` and the importer re-applies the same roots authoritatively, never trusting the setup file; roots reach Node only via env, never interpolated into generated code (C5). One pure `validate_source_root()` covers discovered and user roots (relative POSIX, no NUL, backslash, drive, `//`, `..`, no `, : =` or whitespace or leading `-`; realpath must be a directory inside the project, not `node_modules/.git/.via`; count cap 64). Violations are errors for explicit flags and are dropped and counted for discovered roots. Shared helpers `via/core/safe_write.py` (C6/C17) and `via/core/safe_display.py` (C24) are built once in Task 0.2a and reused.

### Alternatives

| Option | Outcome |
|---|---|
| Whole-project default (v0.2.0) | Rejected as default; kept as the explicit `--source .` opt-out. |
| Omit by editing the user's coverage config | Rejected. |
| Auto-detect only for Python | Rejected. |

### Amendment (2026-12-17, Task 6.3 D1): safety net scoped to resolved roots

**Defect:** the Python branch of `_compute_symbol_safety_net` ignored the run's source scope and the standard omits, so the symbol table and the module table disagreed. **Fix** (commit `38b38f4`, approved by Morpheus; Trin re-check PASS): `source_roots.is_in_python_roots(rel_path, roots)` (directory, `.py` module and dotted-name roots; `None` or `.` means everywhere) and `coverage_report._is_python_production_path`, which reuses `is_excluded_path` so one owner defines the omit semantics. Plumbing: `coverage_run._python_run_info` (adds `roots`) to `normalize_run_info` (trust boundary, `_clean_roots`) to `build_unified_quality_data` to `_analyze(source_roots=)` to `_compute_symbol_safety_net(roots=)`. Fails open: unusable roots mean whole project minus standard omits, which only widens. Standalone `via coverage report` and legacy runs carry no run info, so they apply the omits only and the golden payload is unchanged. The JS branch is untouched.

Clarification recorded with it: `vendor_x/` and `scripts/` are not in the documented standard omit set, so a project-local vendor directory is excluded only when auto narrows to real source roots; it stays measured under `--source .` and in the whole-project fallback. CHANGELOG and README were reworded accordingly (Cypher).

### Consequences

- **Behaviour change vs v0.2.0** (High likelihood, Medium impact): coverage percentages, covered-symbol counts and history comparisons shift for existing users. Mitigations: printed detection lines, the `--source .` opt-out, the CHANGELOG `Changed` entry, `--help` text and the `source scope changed` history note.
- Security: the rc generator is the highest-risk new code and was gated in Phase 0 (Task 0.3), before the first commit that took the tree.
- Debt (non-blocking, from the D1 review): `_clean_roots` in `coverage_unified` re-implements character and segment checks that `source_roots` owns; prefer a `sanitize_roots` in `source_roots` later so one module owns root validity.

---

## ADR-30-1: Shared bounded extraction of JS module-pattern symbols

- **Status:** Accepted; implemented, with fix-round-2 refinements.
- **Deciders:** Morpheus (architecture), user (extract real symbols); Switch reviewed the bounded walker and identity fix.
- **Date:** 2026-12-17
- **Related:** ADR-29-2, ADR-29-9; Sprint 30 backlog item 2; Switch P30-1/P30-2; Trin D1.
- **Sources:** [Morpheus plan, sections 0–1 and 6](../agents/morpheus/JS_FALSE_POSITIVES_PLAN.md), [Neo fix-round-2 record](../agents/neo/JS_FALSE_POSITIVES_FIX2.md), [Switch re-gate](../agents/switch/JS_FALSE_POSITIVES_SECURITY_REVIEW.md), [Trin UAT](../agents/trin/JS_FALSE_POSITIVES_UAT.md).

### Context and decision drivers

The report's own `report.js` is an IIFE with its renderers nested inside `initReport`. Top-level extraction found only two symbols, producing false `slow + 0 cov` flags. Function expressions were also missed because the grammar calls them `function_expression`, not `function`. The parser and coverage body-range reader must describe the same identities, work on untrusted source within bounds, and update existing indexes after a parser upgrade.

### Alternatives

| Option | Benefit | Cost / disposition |
|---|---|---|
| Keep top-level extraction and report the limitation | No parser expansion | Leaves real module functions invisible; rejected in favor of the user's extraction decision. |
| Extract module functions without their nested renderers | Smaller symbol set | Most report tests still cover the same enclosing function; the plan selected one nested level to distinguish renderers. |
| Share a bounded module-pattern walker between parser and body ranges | Both consumers agree on names, parents and bodies | More symbol shapes and explicit limits; selected by the plan. |

### Decision and justification

`via/parsers/_js_scopes.py` supplies descriptors to both `javascript_parser.py` and `js_body_ranges.py`. It walks program scope and IIFE, UMD wrapper/factory and revealing-module bodies. It adds function-expression assignments, object literals containing methods, supported `exports`/`module.exports` (and equivalent member) assignments, and one direct level of nested functions **only within IIFE/UMD module scopes**. Ordinary ES-module nesting is unchanged. Object containers are stored as `class` with subtype `object_literal`; methods retain their object parent. Nested functions retain their enclosing function as `parent_name`.

The traversal is iterative. New module-pattern child traversal uses one lazy `_named_children(node, limit)` cursor instead of indexed child reads or named-child list materialization. Constants cap module depth at 4, inspected statement/member nodes at 100,000, members or call arguments at 1,000, module-pattern symbols at 10,000, wrapper peeling at 8 and names at 256 bytes. Partial parses retain recovered symbols. The parser ledger and range claims give an existing top-level identity precedence, then use the first matching declaration inside module scopes; two IIFEs declaring `init` do not merge their bodies. Existing duplicate declarations in program scope keep their previous behavior.

`ParserABC.symbol_version` defaults to 1 and `JavaScriptParser.symbol_version` is 2. The index stores language versions under metadata key `parser_versions` in the same transaction as symbol rows. A version difference, including a downgrade, re-parses that language even when mtimes are unchanged. Missing or invalid ordinary stamps fall back to version 1, so legacy JS indexes re-parse once and Python stays unchanged. This avoids requiring users to discover a stale index and force it manually.

### Consequences

- JS symbol counts increase for supported module patterns; body attribution agrees with indexed identities. No schema migration or new dependency is needed.
- Call edges, HTTP calls and string constants are still extracted only from the existing top-level shapes. Callbacks, deeper nesting, class-field arrows, generators, prototype assignments and AMD `define()` remain outside symbol coverage. Identity de-duplication intentionally loses later same-identity declarations instead of crediting intervening lines to a merged body.
- Bounds can omit symbols in large files. The cost tests are coarse regression guards, not evidence that the old tree-sitter implementation was quadratic: Neo could not reproduce that cost on this installed library. Iterator tests and the source guard pin the cursor implementation.
- A per-file re-parse failure can retain old rows while the language stamp advances (P30-8); a later file change or `via index --force` retries it. A planted deeply nested metadata value can escape the JSON reader as `RecursionError` (P30-9); the textual child-access guard can miss other index-access spellings (P30-10). These remain optional follow-ups from Switch's cleared gate.
- Extraction does not establish test independence. The last pre-restructuring dogfood run reported 20 real `slow + overlap` flags, not the initial target of at most two. Report-test restructuring is a separate follow-up; flagging thresholds are unchanged.

### Evidence

The parser/range corpus, module-pattern linking, bounded-cost and parser-version tests pin the decision (`tests/unit/test_javascript_parser_module_patterns.py`, `test_js_body_ranges.py`, `test_js_module_pattern_linking.py`, `test_js_scopes_cost.py`, `test_indexing_parser_versions.py`). Trin verified a real old index changed `report.js` from 2 to 62 symbols on a plain run without `--force`; the next index run re-parsed zero files. Switch cleared P30-1/P30-2 in commit `5ab2ba4`.

---

## ADR-30-2: Shared JS auto exclusions and report source scope

- **Status:** Accepted; implemented, with P30-5 narrowing documented below.
- **Deciders:** User (exclude run machinery, agent folders and output; retain `scripts/`); Morpheus (closed lists and shared predicate).
- **Date:** 2026-12-17
- **Related:** ADR-29-10; Sprint 30 backlog item 3; Switch P30-5.
- **Sources:** [Morpheus plan, sections 0 and 2–3](../agents/morpheus/JS_FALSE_POSITIVES_PLAN.md), [Neo implementation](../agents/neo/JS_FALSE_POSITIVES_IMPL.md), [Neo fix-round-2 record](../agents/neo/JS_FALSE_POSITIVES_FIX2.md), [Switch re-gate](../agents/switch/JS_FALSE_POSITIVES_SECURITY_REVIEW.md).

### Context and decision drivers

Discovery exclusions alone could not fix the JS headline: the report ignored the run's JS roots and counted indexed harness and agent tooling. The report must measure project source within the resolved scope, preserve an explicit override for real code in otherwise excluded directories, and keep generated output and run machinery out of auto scope. Python's established scope behavior and golden payload must stay unchanged.

### Alternatives

| Option | Benefit | Cost / disposition |
|---|---|---|
| Add discovery-only exclusions | Small local change | Importer and report can still disagree with discovery; insufficient for the reported defect. |
| Share JS exclusions and pass roots through the report | Consistent auto policy and scoped counts | Requires roots and strict boolean override plumbing; selected. |
| Apply the new top-level `agents/` exclusion to Python too | Superficially symmetric rules | Can hide a real Python package named `agents`; unnecessary here because Python auto discovery requires `__init__.py`. Python remains unchanged. |

### Decision and justification

`source_roots.is_js_auto_excluded` owns the auto policy reused by discovery, runner, importer and report. It excludes hidden directories, the existing non-source/output set, and these additions:

- Top-level agent folders: `agents`, `.agents`, `.claude`, `.codex`, `.continue`, `.cursor`, `.gemini`, `.windsurf`, `.aider`, `.roo`, `.cline`, `.kiro`. `agents` is matched as the first path segment only, so `src/agents/` stays measurable; hidden-directory exclusions still apply at any depth.
- Harness files by basename at any depth: `via_vitest_setup.mjs`, `vitest.via.config.mjs` (the runner imports the same name constants).
- Additional output directories at any depth: `htmlcov`, `playwright-report`, `test-results`, `storybook-static`, alongside existing `coverage`, `dist`, `build`, `out` and `target` exclusions.

Ordinary project tooling under `scripts/` stays measurable. Auto discovery prints `Note: skipped N JS file(s) in agent folders` when applicable. The run's resolved JS roots now reach both the JS symbol safety net and module-coverage counts. `normalize_run_info` validates roots and accepts an override only when the JS `explicit` value is exactly boolean `True`, produced for `--js-source`.

An explicit `--js-source DIR` bypasses auto exclusions within the chosen roots, including agent, harness and output exclusions. It never bypasses `.git`, `.via`, `node_modules`, or test-named files. Existing root validation and in-project containment remain in force. Python receives no new exclusion or payload behavior.

### Consequences

- JS headline counts and uncovered-symbol lists now follow the run's source roots; comparisons with earlier reports can change because tooling is no longer counted.
- Real source in a top-level `agents/` directory is omitted by auto scope. Use `--js-source agents` to include it. Real source in `src/agents/` remains eligible automatically.
- Known narrowing P30-5: roots derived from Vitest `coverage.include` or tsconfig are not marked explicit. Import can record files beneath those roots while the report still applies auto exclusions, including `agents/`. Use `--js-source` when that override is intended. Threading the include origin through root resolution remains deferred; this record documents current behavior, not a new decision to change it.
- There is no new dependency, runtime, make target or Python exclusion change. `tests/unit/test_js_report_scope.py`, `test_js_source_roots.py` and importer/runner tests pin root and override behavior; the Python golden test remains unchanged.

---

## Maintenance notes

- `docs/ARCH.md` does not exist yet. Morpheus asked (Task 5.2 review) that the new smell codes and the `%s` numeric-only rule be added to an architecture document's JS-analysis paragraph when Phase 5 closes; until that file exists, the authoritative statement is ADR-29-3 above and `tests/fixtures/js_smells/README.md`.
- Sprint 30 candidates referenced above (tracked in `agents/cypher/BACKLOG.md` and the plan): `--js-granularity file`, JS line-set overlap, collapsing `flagged_count`/`flagged_total`, JS callbacks and `const` symbols, `vi.mock` counting, Jest/Mocha adapters, moving `_resolve_under_root` into `via/core`.
