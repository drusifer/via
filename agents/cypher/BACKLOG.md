# Product Backlog & Roadmap

**Author**: Cypher (PM)
**Last Updated**: 2026-12-17 (Sprint 29 launch note, Trin dogfood triage)

## Product Backlog

### Features & Capabilities
1. **Boolean operators in queries**
   - *Description*: Support boolean logic (AND, OR, NOT) across pipeline stages to allow complex filtering patterns.
   - *Status*: Open backlog item.
2. **Interactive TUI**
   - *Description*: An interactive terminal user interface (TUI) to browse, filter, and view symbol source code.
   - *Status*: Open backlog item (deferred from Sprint 2).
3. **Git integration**
   - *Description*: Query codebase based on history (`git blame`, time of last change, commit ranges).
   - *Status*: Open backlog item.
4. **Cross-project queries**
   - *Description*: Ability to register and query across multiple index databases (`.via/index.db`).
   - *Status*: Open backlog item.
5. **Broader link extraction / auto route resolution**
   - *Description*: Automatically index relationships between JavaScript/TypeScript call sites and REST route entrypoints.
   - *Status*: Open backlog item (from Sprint 17).
6. **Additional languages**
   - *Description*: AST parsers for Go, Rust, Java/Kotlin, or Swift.
   - *Status*: Open backlog item.
7. **Sankey view: test-suite-to-code-area flow**
   - *Description*: Directory-level Sankey diagram showing flow from test directories/suites to the code areas (package/module) they exercise, toggleable between **coverage weight** (symbol count) and **time weight** (`test_runs.duration_seconds`).
   - *Status*: Open backlog item — parked after Sprint 27 until the hierarchy heatmap is used in practice.
8. **Lambda / anonymous-function own-leaf coverage** *(from Sprint 27 Phase 2)*
   - *Description*: Index Python lambdas as distinct symbols if standalone leaf visibility in the coverage heatmap is ever needed (currently rolled into the enclosing function/method).
   - *Status*: Open backlog item.

### Security & Architecture Tech Debt (from Sprint 28 Retro & `docs/DOMAIN.md`)
1. **Resolve pre-existing gitleaks history finding** *(Switch / Tank — owner action)*
   - *Description*: Verify/rotate the key in `.continue/agents/config.yaml:10` (commit `9817f24`) and decide on git history remediation so `make security-scan-secrets` exits 0 cleanly.
   - *Status*: Open — awaits repo owner action.
2. **Domain drift remediation (optional Architecture Sprint)** *(Morpheus — tracked in `docs/DOMAIN.md` §3)*
   - *Description*: Split `DatabaseStore` (~2,240 lines) by bounded context (`Indexing` / `Querying` / `Test Quality`), align `SymbolType` enum with DB-stored `'test'`/`'external_class'`/`'module'` kinds, decouple CLI/rendering mixins from `MatchRecord`, and unify `Relation` vs `ReferenceType` in `ViaQueryBuilder` & Web API.
   - *Status*: Open backlog item (captured in `docs/DOMAIN.md`).

## Recently Shipped (Archived from Backlog)
- **Sprint 26**: Unified CLI/executor registries, CTE chained relationship performance optimization, `FunctionBodyAnalyzer` unit tests, polymorphic relationship type hierarchy (`any-ref`/`upstream-ref`/`downstream-ref`, `blast`).
- **Sprint 27 (Phase 1 & Phase 2)**: Per-test coverage capture (`via coverage import-contexts`, `test_runs`), D3 zoomable-icicle intensity heatmap (LOC sizing, outlier markers, leaf drill-down), test efficiency table + imported-module coverage & `mocks_only` signal, `docs/SDLC.md`, PyPI `via-index 0.1.0` trusted publishing.
- **Sprint 28**: `security-scan-python` / `security-scan-npm` / `security-scan` targets + 0 Python & 0 npm advisories (Vitest 5), `ruff check via/` at 0 errors, `node_modules/` gitignored & untracked, Coverage Efficiency empty-state hint & `#legend-mid` contrast, canonical `docs/DOMAIN.md`.
- **Sprint 29** (see `agents/cypher/SPRINT29_LAUNCH.md`): unified Python + JavaScript test-quality report; automatic Vitest per-test capture; JS assertion smells; `--source auto` default plus `--js-source`; `.tsx` parsing fix; `Parse warnings`; trust-model docs; ADR-29-1..10 in `docs/DECISIONS.md`.

## Next Sprint Recommendations
- **Option A (HCI Focus)**: Boolean operators in queries (`AND`, `OR`, `NOT`).
- **Option B (Architecture Tech Debt — Tier 2)**: Address `docs/DOMAIN.md` §3 drifts (`DatabaseStore` split, `SymbolType` alignment, `MatchRecord` decoupling, unified `Relation` API).
- **Option C (Developer Productivity)**: Git history integration (`git blame` / commit ranges) or Cross-project queries.

### Sprint 30 candidates (from Sprint 29 Gate 2)
- [ ] **`--js-granularity file`** (opt-in coarse JS capture for very large jsdom suites). Per-test capture costs about 6.6-8 ms/test (about 8 s at 1000 tests; budget is unbounded off this repo, ADR-29-1 A1). Needs a UX decision: file-level `<test>` symbols, no per-test efficiency. Source: Smith R7 re-gate, Morpheus A1.
- [ ] **Quieter "Python not run" notice for JS-only projects** (Smith Gate 4 N9). When Python was not run only because the project has no pytest tests, show a single low-key note instead of a banner plus a `Python (0)` filter button.
- [ ] **Line-level JS overlap** (follow-up to STORY-VIA-289 AC4 / ADR-29-4 A2). Sprint 29 compares JS tests by covered-symbol sets, which can over-report overlap (the unsafe direction for "delete this test"). Persist per-test JS line sets (or read `.via/js/cov` at report time with untrusted-input hardening) and compute line-level overlap; then drop the on-page JS warning. Source: Morpheus plan 3e, Cypher AC4 confirmation. Priority: P2.

### Sprint 30 candidates (from Sprint 29 Task 6.2 dogfood; triaged by Cypher 2026-12-17; source `agents/trin/SPRINT29_DOGFOOD.md`)
Baseline on this repo (commit f3dab68): wall 256 s; 2985 tests (Python 2779, JS 206); flagged 149 (Python 130, JS 19); failed 9 (false, see 1); Python coverage 88.4%; JS symbol coverage 38/62 = 61.3%; 91 slow tests = 72.3% of test time; report 2.4 MiB. Suggested Sprint 30 targets: failed 9 -> 0, JS flagged 19 -> <=2, JS symbol coverage >=90% in product scope, Python conditional-only 57 -> 0.

1. [ ] **Plugin-state tests report false failures** (Trin F1; priority P1; size S).
   - *Problem*: 9 passing tests are shown as `error` / FAILED in the report (the failed-count and dark outlines are wrong on a clean repo). They monkeypatch `pytest_plugin._TEST_RUNS`, so the plugin's `call` report lands in the replacement dict and the real store keeps a `setup` entry with `status=None`, which `pytest_sessionfinish` turns into `error`. Affected: `tests/unit/test_pytest_plugin_safety.py` (2), `tests/unit/test_coverage_phase3_invariants.py` (3), `tests/unit/test_coverage_import_js_hardening.py::test_plugin_writes_only_known_statuses` (4 params).
   - *Status*: **Test-side fix in progress now by Neo (test-only change, Sprint 29 closeout).** Remaining backlog part (only if still relevant after Neo's fix): plugin robustness, i.e. a stable store reference in `via/pytest_plugin.py` (or a documented seam for tests), and a guard test that a passing pytest run never yields `error` in `test_runs.json`.
2. [ ] **JS module-pattern symbol extraction** (Trin F2; priority P2; size M).
   - *Problem*: IIFE/UMD/object-literal modules such as `via/data/report/report.js` yield 0 symbols, so all 77 tests in `tests/js/report.test.js` show 0 covered symbols and 17 of them are flagged "slow + 0 cov" (17 of 19 JS flags) although they are not hollow. A documented limit ("understated"), but the biggest JS signal on this repo.
   - *Options*: extract IIFE, object-literal and exported function-expression symbols; interim: show a "symbols not extractable" note instead of a flag for a JS file whose symbols are all unextractable. Related to the earlier backlog item "JS callbacks / `const` symbols" in the Sprint 29 retro feed (Task C.3).
3. [ ] **Exclude tool harness and agent scripts from JS auto scope** (Trin F3; priority P2; size S).
   - *Problem*: auto scope on this repo includes `via/data/js` (22 uncovered harness symbols, 92% of uncovered JS) and `agents/trin/sprint29_phase5_screenshots`, `scripts`; with only `via/web/static` the figure would be 38/40 = 95.0%. Proposal: never auto-detect `agents/**`; for this repo omit `via/data/js/**` or unit-test its pure helpers (`decodeMappings`, `lineStartsOf`, `parseRoots`, `toPosix`). Echoes the D1 scoping fix. Needs a UX/product check (Smith) before changing the auto default.
4. [ ] **Cover `renderDiagram` and `renderIcicleD3` in `via/web/static/app.js`** (Trin JS triage; priority P3; size M).
   - *Problem*: 92 LOC, the only uncovered product JS; mermaid and D3 rendering are not exercised by the jsdom tests. Stubbed D3/mermaid unit tests or a Playwright path.
5. [ ] **Clear the Python `conditional-only` smells** (Trin F4; priority P3; size S).
   - *Problem*: 57 flags, mostly table-driven loops in `tests/unit/test_js_smell_corpus.py` (33) and `tests/unit/test_js_test_analyzer.py` (25); add non-empty guards or `pytest.mark.parametrize`, and review the 1 `tautology`.
6. [ ] **Dogfood in CI as a non-gating job** (Trin; priority P3; size S; owner Tank).
   - *Problem*: no per-sprint trend. Publish the 2.4 MiB report and the baseline numbers above as an informational CI artifact; track slow share (72.3%) and flagged count (149). Suite speed (F5: 72% of time in 91 slow tests) stays informational; per ADR-27 do not delete tests on Unique=0 alone.
