# Sprint 29 Task 5.2 (Neo): JS/TS assertion-smell analyzer

Spec: `agents/morpheus/SPRINT29_TASK51_RATIFY.md` + `tests/fixtures/js_smells/README.md` / `manifest.json` (oracle). All 10 acceptance items done; nothing pushed, no analyzer call on `tests/js` (that is 5.3).

## What shipped
- `via/parsers/js_test_analyzer.py`: `analyze_test_file(path, source=None) -> {(suite_path, title_template, occurrence): TestAstInfo(asserts, smells, detail, shared_helpers, numeric_title)}`. Grammar only via `JavaScriptParser().get_tree_sitter_parser(path)` (extension routing, accessor not re-added). Syntax error / empty / >10 MB -> `{}`; unreadable file -> `OSError` (adapter catches). `QUERIED_NODE_TYPES` is the node-type allow-list used by the parity test.
- `via/parsers/js_test_ids.py`: `RuntimeIdResolver` / `resolve_runtime_id` (README 3.6): exact title, else the template with most literal chars, tie = no entry, `#n` handled (falls back to the single source entry for `.each` expansions that collide). Matching is an iterative token DP, not a regex (bounded work on hostile titles; id > 4096 chars never matches).
- `JavaScriptAdapter.test_ast_info` (`via/commands/test_languages.py`): resolves the file strictly under `index_root` (`_resolve_under_root`), one resolver per file in the passed `cache`, fresh `(None, [], '', set())` when unresolved so the `assertion analysis: not available for JS` text shows only then. Python adapter and `coverage_report` untouched (no analyzer import there).
- `SMELL_META` (`via/data/report/report.js`): `no-matcher` (NO MATCHER, b-low, 3) and `not-throw-only` (NOT-THROW ONLY, b-low, 5).

## Design notes worth a reviewer's eye
- C26: one explicit-stack walker (`_BodyWalker`, frames `(node, cond, swallow, stmt)`), iterative discovery, scan-locals, structural compare, purity check, suite paths and runtime-id matching. 10,000-deep fixtures (all six kinds) pass under `sys.setrecursionlimit(300)`; a source-review test proves no recursive/cyclic call graph in either module; the analyzer module does not import `re`.
- Non-quadratic on deep member chains: `_expect_chain` keeps a `dead` node-id set; catch-rethrow is answered by a sorted list of `throw` offsets (`bisect`), not a rescan.
- `no-matcher` fires only for a statement-position chain (expression statement, `await`, expression-bodied arrow), so `const e = expect(x); e.toBe(1)` is not flagged.
- Local functions bound inside a test are never counted at the call site by the `assert|expect|verify|check` prefix rule (their body is already counted statically); scope helpers resolve nearest scope first, then the prefix rule for unresolved names.
- Hook smells are not attributed to tests (only hook assertion counts); `shared_helpers` = `beforeAll`/`afterAll` per README.

## One oracle clarification (for Trin/Morpheus)
`manifest.json` lookups require `titles > nonexistent` and `titles > not written yet` -> no entry, but the fixture also holds `it.each([3])('%s')`, whose pure-placeholder template would match any text under the README regex rule. Implemented rule that satisfies all 22 lookups: a `%s` slot is numeric-only when the `.each`/`.for` table is a flat array of number literals (`numeric_title`); `%d %i %f %#` are always numeric. Everything else matches any text. A wider table inference was deliberately not added.

## Evidence
- `bobp make test FILE=tests/unit/test_js_test_analyzer.py` 139 passed (oracle rows x js/ts/tsx x sweep copies, lookups 22, extras, deep, call-graph, node-type parity).
- `tests/unit/test_coverage_report_adapter.py` 14, `tests/unit/test_coverage_report_html.py` 35, `bobp make test-js` 205, `bobp make test-e2e` 35, `bobp make test` 2681 passed/2 skipped, `bobp make security`, `bobp make security-scan-js` (56 warnings, identical to the pre-change baseline), `bobp make lint` green.
- Lint complexity limit (10) forced the walker into a dispatching class and several helper splits; behaviour unchanged (oracle still green).

## Not done / for 5.3
- Zero-false-positive run on `tests/js` (Trin 5.3); expected true hits per README s7. If conditional-only is noisy, the ratified fallback is a one-clause narrowing of README 3.5.
