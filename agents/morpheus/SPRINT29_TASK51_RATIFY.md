# Sprint 29 Task 5.1 ratification (Morpheus, 2026-12-17)

Verdict: **RATIFIED**, all five open decisions as Trin recommended. Authoritative spec: `tests/fixtures/js_smells/README.md` (sections 1-7) + `manifest.json`. Decisions recorded in README section 8.

| # | Decision | Rationale |
|---|---|---|
| 1 | keep `mock-only-asserts` | Python parity, already in `SMELL_META`, AC4 same presentation; ~2 triage entries |
| 2 | new codes `no-matcher`, `not-throw-only` | AC2 names them; more actionable than `no-asserts`; closed allow-list extended by 5.2 (C11) |
| 3 | `broad-raises` only for `toThrow(Error)`/`toThrowError(Error)` | bare `toThrow()` idiomatic; AC5 zero-FP |
| 4 | `shared_helpers` = `beforeAll`/`afterAll` only | once-per-scope = shared; `beforeEach` is the test's own setup; hook asserts still added to `asserts` |
| 5 | `conditional-only` for non-literal loops/callbacks (Python parity) | same smell, same presentation; repo has no offending site (its loops are over non-empty literals); fallback = narrow 3.5, one clause; no const-table heuristics in 5.2 |

Architecture checks: ADR-29-3 (report-time, tree-sitter only, no regex, new module `via/parsers/js_test_analyzer.py` peer of `_js_body.py`, no `ParseResult` churn) and ADR-29-9 (extension-only routing via `JavaScriptParser.get_tree_sitter_parser(path)`, which ALREADY EXISTS from Task 1.0 at `via/parsers/javascript_parser.py:80`; 5.2 consumes and tests it, does not add it) are satisfied. Analyzer is a pure function of (path, source); no DB, no globals beyond the parser singletons. Adapter wiring stays inside `JavaScriptAdapter.test_ast_info` (`via/commands/test_languages.py:104`); `coverage_report` must not import the analyzer.

## For @Cypher (story wording, non-blocking, no behaviour change)
- STORY-VIA-290 AC2 lists a subset; ratified list also has `mock-only-asserts`, narrowed `broad-raises`, `conditional-only` for non-literal loops/if/catch/switch, and new codes `no-matcher`, `not-throw-only`. Suggest "(list ratified in tests/fixtures/js_smells/README.md)".
- AC5 says "109 Vitest tests"; live count is ~188 `it(` sites. Use the live count.
- ADR-29-3 bullet used `no-assert`; shipped code is `no-asserts` (pointer line added to the plan).

## Task 5.2 acceptance list (Neo, `*swe impl 5.2`)
Order: tests first (corpus already green), then analyzer.
1. New `via/parsers/js_test_analyzer.py`; entry point `analyze_test_file(path, source=None) -> dict[(suite_path tuple, title_template str, occurrence int)] -> TestAstInfo(asserts:int, smells:list[str], detail:str, shared_helpers:set[str])` plus a runtime-id resolver implementing README 3.6 (exact, template regex with most-literal-chars wins, tie = no entry, `#n` suffix). Parser only via `JavaScriptParser().get_tree_sitter_parser(path)`; routing by extension only.
2. Behaviour exactly per README sections 2-3 and `manifest.json`: for every `iter_cases()` row, `(asserts, smells in exact order, shared)` equal the oracle; `lookups` table (22 ids incl. `None` and `"ambiguous"`) passes.
3. Grammar sweep: each base name checked as `js`, `sweep_copy(.ts)`, `sweep_copy(.tsx)`, committed `ts/`, committed `tsx/` (all identical expectations). Node-type parity test: every node type the analyzer queries is a valid type in the JS, TS and TSX grammars.
4. Extras: `empty` -> no entries; `broken_syntax.test.ts` -> no entries, no exception; `hostile_detail` -> detail passed through `safe_display` (<= 80 chars, no Cc/Cf/Zl/Zp), titles returned raw.
5. C26: no recursion anywhere (explicit stack for tree walks, `structurally_equal`, suite-path building). Deep test: `build_deep` for all six kinds at 10,000 depth under `sys.setrecursionlimit(300)` completes, matches `deep.kinds`. Source-review test/assert: no function calls itself or a peer in a cycle (e.g. AST scan of the module).
6. `JavaScriptAdapter.test_ast_info(test_id, index_root, cache)` returns `(asserts, smells, detail, shared_helpers)` from the analyzer when an entry is found (cache per file in the passed `cache`; resolve test file from the test id path under `index_root`; missing/unreadable file -> `(None, [], '', set())`); no entry -> `(None, [], '', set())` so the existing `assertion analysis: not available for JS` text shows only then. Do not touch the Python adapter.
7. `SMELL_META` in `via/data/report/report.js` gains exactly `'no-matcher': { label: 'NO MATCHER', cls: 'b-low', rank: 3 }` and `'not-throw-only': { label: 'NOT-THROW ONLY', cls: 'b-low', rank: 5 }`. Add cases in `tests/js/report.test.js` and `tests/unit/test_coverage_report_html.py` (both render with their label). Re-run the Task 4.3 template lint with hostile detail (C11): detail only enters via escaped sinks.
8. Shared-helper provenance: `shared_helpers` strings (`beforeAll@(file)`, `afterAll@A > B`, `#2` suffix) flow through the existing `_resolve_shared_fixture_attribution` for JS `cov == 0` tests without Python-side changes; add one adapter-level test.
9. Do NOT add: a missing-`await` smell, const-bound table heuristics, any regex over source text, a Python dependency on the analyzer, an analyzer call at index time.
10. Verification (via `bobp make`, venv active): `test FILE=tests/unit/test_js_test_analyzer.py`, `test FILE=tests/unit/test_js_smell_corpus.py`, `test FILE=tests/unit/test_coverage_report_html.py`, `test-js` (report.test.js), then `lint-fast`/`lint`, and full `test` + `security-scan-js` at the checkpoint. Do not run the analyzer over `tests/js` in 5.2 (that is Task 5.3). Do not commit.
