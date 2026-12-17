# Sprint 29 Tasks 5.2/5.3 lead review (Morpheus, 2026-12-17)

Commits: 68de669, 04b1aea (5.2), c572eca, ccc0405 (5.3). Security gate is Switch's (5.4), not duplicated here.

rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=S DOCS=N HANDOFF=S  -> APPROVE with one required small fix (R1, @Neo) and doc follow-ups.

## Confirmed
- Boundaries: analyzer `via/parsers/js_test_analyzer.py` + `js_test_ids.py` are pure functions of (path, source); imports only `core.safe_display`, the JS parser accessor (extension routing, `get_tree_sitter_parser` reused, not re-added) and each other; no `re`, no DB, no Python dependency on it. `coverage_report` does not import the analyzer. Wiring is only in `JavaScriptAdapter.test_ast_info`, lazily imported (same lazy style as `PythonAdapter`); per-adapter cache, one resolver per file, `_resolve_under_root` traversal guard reused. Returned list/set are copies (tested).
- C26: single explicit-stack `_BodyWalker`, iterative discovery/suite paths/structural compare/runtime-id DP; call-graph source-review test, 10k-deep for all six kinds under recursionlimit 300. Matching is a token DP (no regex, bounded; id > 4096 never matches).
- Not-available honesty: unresolved/ambiguous/todo/syntax-error/missing/outside-root all give `(None, [], '', set())`; no false "0 assertions". `SMELL_META` +2 exactly per ratification; Python adapter untouched; shared_helpers provenance flows through the existing attribution with an adapter-level test.
- Tests honesty: oracle-driven (127 rows x js/ts/tsx x sweep), lookups 22, behavioural unit cases, no mocks of the analyzer. 5.3 is a real pyramid test (TRIAGE must equal live hits, stale rows fail); the three true hits were fixed with value assertions. Nit (no action): `typeof JSON.parse(body) === 'object'` in dom.test.js is weak but sits next to two real value assertions; the 5 s perf bound is loose but only guards against backtracking.

## `%s` numeric-only rule: CONFIRMED
Required by the oracle lookups (README regex wording alone lets `it.each([3])('%s')` swallow `nonexistent`) and exact, not heuristic: a number always prints as numeric text under `%s`. Wider cases (negative numbers are `unary_expression`, nested rows, const tables) fall to "any text", which can only yield no-entry/ambiguous, never a wrong attribution (the safe direction). README s3.6 amended and s8 item 6 added (tests/fixtures/js_smells/README.md).

## Required (small, @Neo)
R1. `via/data/report/report.js:353` pushes `entry.assertion_note` ("assertion analysis: not available for JS") onto the JS "Flagged Tests" KPI card unconditionally. After 5.2 that statement is false for analyzed tests (the row-level hint at :476 is correctly conditioned on `asserts == null`). Make the KPI-card note conditional, e.g. only when no test in that language has a non-null `asserts` (or reword to a true statement such as "N tests without static analysis"); update `tests/js/report.test.js:341` and `report_payload.js:34` accordingly, add one case with analyzed JS tests asserting the note is absent from the card. Smith to eyeball wording at 5.5 UAT.

## Docs follow-ups (not blocking; owners)
- @Cypher: CHANGELOG.md:13 and task.md Task 4.1 text still say JS assertion analysis is "not available"; reword at release notes (Phase 6) to "analyzed at report time; `not available` only for tests that cannot be resolved". Already asked: AC2 wording, "109 tests" -> live count.
- @Oracle: ADR-29-3 `no-assert` -> `no-asserts` pointer already in plan; add the new codes and the `%s` rule to docs/ARCH.md JS-analysis paragraph when Phase 5 closes.

## Carry-forward for later phases
- `JavaScriptAdapter` imports `via.web.api.coverage._resolve_under_root` (commands -> web, private function). Same inversion as the existing Python adapter and `coverage_report`; do not widen it. Candidate for the optional architecture-debt sprint: move `_resolve_under_root` into `via/core`.
- `js_test_analyzer.py` is 928 lines; acceptable (cohesive, one walker class), but split rule helpers (`_is_tautology` family) into a sibling if Phase 6 adds smells.

## R1 diff re-check (commit 4622678, 2026-12-17)
- `report.js` `langCards`: card note now pushed only when `entry.assertion_note && !rows.some(t => t.asserts != null)`; `rows` is the per-language slice (`tests.filter(t => t.lang === lang)`), so Python (null note) is unaffected and the per-row hint (:477, `t.asserts == null`) still covers unresolved tests. Comment states the invariant. One-line change, no new state.
- Tests: new case in `tests/js/report.test.js` asserts card note absent, analyzed row shows its count (value assertion), unresolved row shows `—` plus the hint; `analyzedJs()` helper keeps one test unresolved so both branches are proven. Existing all-null case still guards the note being shown. Red-before-fix reported by Neo.
- Not reviewed here (per scope): analyzer modules under Switch's SEC-P5-1..3.
rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=S DOCS=S HANDOFF=S -> R1 CLOSED. DOCS now S for R1; Cypher/Oracle follow-ups above remain tracked. 5.4 review half done; tick waits for Switch gate.
