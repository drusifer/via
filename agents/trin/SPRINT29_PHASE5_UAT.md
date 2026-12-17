# Sprint 29 Phase 5 UAT (Task 5.5) - Trin

Date: 2026-12-17. HEAD d906955 (tracked tree clean of my runs; pre-existing uncommitted edits to task.md/agents/mouse are Mouse's 5.4 tick). venv active, `bobp make` only, nothing pushed, `.continue/` untouched.
Pre-run hygiene: no orphan bobp/pytest/node/chromium processes (only k8s `metrics-server`, `t3` launcher); removed 3 stale `/tmp/pytest-of-drusifer/pytest-*` dirs (21, 26, 27; none in use).

## Verdict: PASS (AC1-5 met, no defects). `rubric UAT: PASS 5.5`

## Suites
| Check | Result |
|---|---|
| `bobp make test` | 2756 passed, 2 skipped, 172.6 s, exit 0 (includes `test_js_test_analyzer.py` 139, `test_js_test_analyzer_bounds.py` 58, `test_js_smells_repo.py` 3, coverage report golden/adapter/html suites) |
| `bobp make test-e2e` | 35 passed, 32.1 s, exit 0 |

## Real-browser runs (headless Chromium via Playwright, real `via coverage run`, scratch copies only)
Scratch project = `tests/fixtures/coverage_projects/mixed` plus an added `web/tests/smells.test.ts` (copy kept as `sprint29_phase5_screenshots/smells.test.ts.txt`) holding 7 smells, a good 2-assert test, and a `beforeEach`-only test. Node modules via `tests.coverage_projects.link_vitest_modules`. Script `shot.mjs`; screenshots and text dumps in `agents/trin/sprint29_phase5_screenshots/`.

Observed (`mixed_js_full.png`, `mixed_jsrows` text in `mixed.txt`): console errors 0, network requests 0.
| Test (JS) | Asserts shown | Badge / detail shown |
|---|---|---|
| mock only | 1 | MOCK ASSERTS: `1 mock assert(s) only (no value checks)` |
| only not-throw | 1 | NOT-THROW ONLY: `1 .not.toThrow() assert(s) only (nothing is checked)` |
| has no assertions | 0 | NO ASSERTS: `0 assertions, expects or assert helpers` |
| tautology | 1 | TAUTOLOGY: `expect(true).toBe(true)` |
| swallowed | 1 | SWALLOWED: `expect(add(1, 1)).toBe(2)` |
| conditional only | 1 | LOOP/IF ONLY: `all 1 assertion(s) inside if/loop/catch/uninvoked callback` |
| dangling expect | 0 | NO MATCHER: `expect(add(1, 2))` |
| good test with two assertions | 2 | OK |
| hooked > relies on the hook (only a `beforeEach` assertion) | 1 | OK, not NO ASSERTS (hook attribution) |
| math.test.ts (existing fixture) tests | 1 each | OK; `deliberately fails` is FAILED with 1 assert |

- KPI card (JS): `FLAGGED TESTS 8 ... 7 smelly`, `1 failed`; the note `assertion analysis: not available for JS` is absent when tests were analyzed (`mixed_kpi.txt`).
- Same scenario with `web/tests` moved away and `via coverage report` re-run (`mixed_na_*`): analysis unavailable for every JS row, so the KPI card shows `assertion analysis: not available for JS`, the rows show `—` for Asserts and carry the per-row hint (`mixed_na_js_full.png`). The note is conditional both ways.
- Language filter: `All (23) / Python (3) / JS (20)`, click JS gives hash `#lang=javascript`, live text `Showing 20 tests: JS`, Python card/rows unaffected (`mixed_py_full.png`). Python rows keep their own smell vocabulary.

## Python-only report vs saved baseline `sprint29_phase4_screenshots/py_only.txt`
Fresh `via coverage run` on the py_only fixture, whitespace/case-normalised token diff (innerText vs the earlier extraction differ in layout only). Remaining differences are exactly the Cypher-approved Phase 4 N1/N2/N4 fixes that landed after that baseline (118a23c): empty-table copy `No tests flagged. Select All Tests to see all 3 tests.` (was `No tests match the current filters... Clear filters` with button) and the overlap note sentence restored to the pre-adapter wording (`high overlap with distinct assertions is a fixture-sharing candidate`). The Phase 5 commits (04b1aea, 4622678) change only the JS adapter path and JS card note: no other Python text, number or structure change. Golden payload test is green in the suite. Screenshot `py_only_now_full.png`, text `py_only_now.txt`.

## AC check (STORY-VIA-290)
| AC | Evidence | Result |
|---|---|---|
| AC1 tree-sitter assertion count and smell flags per JS test | analyzer uses `get_tree_sitter_parser(path)` (extension routed); counts and smell flags per test in the browser table above; 139 analyzer tests incl. js/ts/tsx sweep | PASS |
| AC2 smells at parity | Browser: no-asserts, tautology, swallowed, conditional-only, mock-only, not-throw-only, no-matcher. Corpus (oracle `manifest.json`, 5 grammar passes) covers broad-raises, empty-literal loops, never-invoked callbacks; green in suite. Parity list ratified 5.1 | PASS |
| AC3 helper/hook attribution | `relies on the hook` counted 1 assertion, not flagged; corpus `good_helpers_hooks` and `beforeAll` -> `shared_helpers` green | PASS |
| AC4 same presentation in the combined report | same badges/labels/classes, detail line, Asserts column, KPI smelly count, filter; new codes `NO MATCHER`, `NOT-THROW ONLY` live in the closed `SMELL_META` allow-list; hostile-text template lint in the suite (e2e hostile payload test green) | PASS |
| AC5 corpus plus zero-false-positive on this repo's own tests | `tests/fixtures/js_smells/` corpus; `test_js_smells_repo.py` 3 passed: 3 true-positive hits were fixed in tests, TRIAGE.md table empty, 0 false positives (Task 5.3) | PASS |

Security/bounds (Switch gate, not re-run by me beyond the suite): `test_js_test_analyzer_bounds.py` 58 passed within the green run.

## Non-blocking observations (for @Cypher / @Neo, no gate impact)
- O1: the report's static legend and "Agent Instructions" step 1.5 describe only the Python smells (TAUTOLOGY, BROAD RAISES, SWALLOWED ASSERT, CONDITIONAL ONLY, NO ASSERTS, MOCK ASSERTS); `NO MATCHER` and `NOT-THROW ONLY` are not explained there. A docs/legend line can ride on Phase 6 (Task 6.x docs).
- O2: story AC5 and task.md 5.3 still say "109 tests" (live: about 188 `it(` sites); already noted to Cypher in Task 5.3.
- O3: swallowed-assert detail shows the assertion source, not a reason text (parity with Python's detail style; fine).
- N4 (earlier, closed by 118a23c): header says `22 tests (1 skipped)` and filter `All (23)` is explained.

## Hand-off
PASS: tick 5.5 in root task.md (done by me); @Mouse post `Phase 5 complete; Phase 6 GO`. I did not commit `task.md` because it also holds Mouse's uncommitted 5.4 tick.
