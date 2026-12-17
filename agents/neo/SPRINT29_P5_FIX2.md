# Sprint 29 Phase 5 re-gate fixes: SEC-P5-5 (Medium), SEC-P5-4 (Low)

Source: `agents/switch/SPRINT29_SECURITY_REVIEW.md` section 21. Finished the test-first edits left by an interrupted run (kept, then reviewed); source changes below.

## P5-5: depth-scaled cost
- `MAX_SCOPE_DEPTH = MAX_SUITE_DEPTH` (256). `discover` does not enter a suite deeper than the cap, so a test below it has no entry (no exception). Bounds everything that scales with the scope chain. The 10,000-deep single-leaf fixture now expects no entry (`manifest.json` `nested_describe: {entries: 0}`, README section 5, `test_js_test_analyzer.py` reads `entries`); C26 (no RecursionError, iterative walks) still holds since the walk never recurses and the deep file still parses.
- `MAX_LABEL_ELEMENTS` (100,000): file-wide budget for retained `beforeAll`/`afterAll` label sets. A scope's new set is built only if it fits; otherwise it keeps its parent's set (fixture-sharing is undercounted on hostile files only). Labels over `_LABEL_CHARS` (256) use `(suite #N)` so label text cannot copy huge titles per sibling scope.
- `MAX_HELPER_HOPS` (64) ancestors per helper lookup; names no scope defines are never looked up (`_helper_names`); each `(scope, name)` answer is memoised (cap 50,000 entries).

## P5-4: a cap hit is never another entry
- `_best_group`: a template whose own step budget (or the lookup's remaining budget) ran out raises `_OutOfSteps`, so the whole lookup answers None instead of returning an earlier, less specific match.
- `analyze_test_file` returns `_Entries` (dict subclass) with `truncated=True` when `MAX_PATH_ELEMENTS` dropped a test; `RuntimeIdResolver` then disables the single-entry `#n` fallback. Plain dicts and untruncated files keep the `.each` repeat fallback.

## Test review (previous run's edits)
- Fixed: `test_the_more_specific_last_template_wins` compared objects from two separate analyses (never identical) and both bodies had one assertion; bodies now differ (1 vs 2 asserts) and the test checks the count.
- Fixed: the wide-hooks test used 600 siblings at depth 256 (154,200 path elements, over `MAX_PATH_ELEMENTS`, so tests were dropped); now 300 (77,100).
- Slowest new test: 400k helper calls in a cap-depth leaf, 7.7 s (linear body walk, 19 us per call); bound is 60 s.

## Verification
`bobp make test` 2756 passed, 2 skipped; bounds file 58 passed; `test-js` 206; `security` 0 issues; `security-scan-js` 0 errors / 56 warnings (baseline); `lint` clean.
