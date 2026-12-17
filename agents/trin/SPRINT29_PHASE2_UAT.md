# Sprint 29 Phase 2 UAT re-run (commit 303defe): PASS (Tasks 2.4, 2.4a, 2.7)

## Task 2.4 overhead vs ADR-29-1 amendment A1 (alternating, nothing else running, medians)
| Project | tests | test files | plain | capture | delta | ms/test | A1 allowance | verdict |
|---|---|---|---|---|---|---|---|---|
| this repo, run 1 (N=7) | 129 | 3 | 2.188 s | 3.172 s | +0.984 s (+45%) | 7.6 | 1.23 s per-test, cap 1.0 s | PASS (thin) |
| this repo, run 2 (N=7) | 129 | 3 | 2.175 s | 3.106 s | +0.930 s (+43%) | 7.2 | same | PASS (thin) |
| js_only fixture (N=9) | 11 | 2 | 0.629 s | 0.705 s | +0.076 s (+12%) | 6.9 | 0.5 s floor | PASS |
Margins: the repo is 16-70 ms under the 1.0 s cap and 0.4-0.8 ms/test under the 8 ms guard; one capture run hit +1.1 s (3.31 s outlier,
within a 3.07-3.31 s spread), so expect occasional red on a noisy machine. V8 script count is not exposed by via; Neo/Morpheus quote ~1000 jsdom scripts (not independently measured).

## Task 2.4a large-suite Note (scratch project of N trivial tests)
Literal: `Note: JS capture adds about 4 s for 501 tests (about 7 ms per test on jsdom suites). Use --no-js to skip JavaScript or --js-arg to narrow the run.`
500 tests: no Note (two runs). 501 tests: Note, exact text, once per run. Absent with `--no-js`, on py_only, on mixed (11 tests); printed with `--js-only`.
Timing deviation for Smith to rule on: first run (no previous results.json) prints the Note AFTER vitest output (just before `Captured per-test coverage`);
runs after that print it BEFORE vitest starts (right under the `[2/4] Running JavaScript tests` header). The count is unknowable before the first run.
Doc inconsistency: ADR text says `<S>` rounded to 1 decimal (3.5), task.md says rounded (501 -> 4); implementation follows task.md.

## Task 2.7 re-run
D2 fixed: js_only, js_src_layout, monorepo print `Detected: JavaScript (vitest 5.1.1)` + `Note: Python skipped: no pytest tests were found`, run vitest, exit 0.
`--python-only` on js_only: pytest code 5 is still an error (exit 1). node_missing / node absent / vitest 2.1.0 with no Python: `Error: nothing to run ... Fix: ...` exit 1.
mixed / py_only / nothing_found unchanged; flags matrix, mutual exclusion, `.` opt-outs, explicit `dist` root, bad roots (exit 2), --js-arg deny-list, bad --js-timeout (exit 2) re-verified.
Suites: make test 2031 pass/1 skip (twice); npm test 129; make test-e2e 28 and git status clean; make security exit 0; make security-scan-js exit 0
(20 warnings, unchanged); make js-pins no diff; node-less `make test-coverage` exit 0; repo `via coverage run` exit 0 (2031 py + 129 vitest captured).
Smell check: 0 assertion smells; flags are slow-* timing only.

## Open minor notes (unchanged)
N1 `--python-only` prints `(disabled by --no-js)`, mutual-exclusion error names only --no-js/--no-python. N3 `--js-timeout` below 1 s is raised to 1 s silently. N4 symlinked node_modules is refused by design.
N5 the 20 security-scan-js warnings in the new .mjs files.

---
# Earlier FAIL record (commit db1669c)

## Task 2.4: overhead budget. FAIL on the repo's own tests
Method: same machine, nothing else running, warm cache (1 warm-up pair), alternating plain `node vitest run` and
the via capture (`prepare_workspace` + wrapper config + via env), stdout discarded, wall-clock, N=7 (repo) / N=9 (js_only).
| Project | plain median (range) | via median (range) | delta | budget max(10%,0.5 s), <=1.0 s | verdict |
|---|---|---|---|---|---|
| this repo (129 tests, 3 files) | 2.177 s (2.131-2.191) | 3.307 s (3.262-3.384) | +1.130 s (+51.9%) | 0.500 s | FAIL (over both the 0.5 s and the 1.0 s cap) |
| js_only fixture (11 tests) | 0.630 s (0.622-0.739) | 0.775 s (0.767-1.029) | +0.145 s (+23%) | 0.500 s | PASS |
Spread is tight (repo +/-0.05 s), so the failure is not noise. Plain `--pool=forks` costs the same as default
(2.14-2.25 s), so the pool/isolate override is not the cause; the cost is in the per-test capture itself
(setup file inspector/V8 work per test; 129 tests x jsdom). Not relaxed; filed as defect D1.

## Task 2.7: UAT
Passing: make test 1996 pass/1 skip (twice, no flake); npm test 129; make test-e2e 28 with git status clean;
make security exit 0; make security-scan-js exit 0 (but 20 warnings, see N2); `make js-pins` leaves no diff;
`make test-coverage` with node/npm absent from PATH exit 0 with the skip notice; repo `via coverage run`
(1996 py + 129 vitest captured, exit 0) and `--js-only` OK; py_only R8 output (one Detected line, one
Auto-detected Python sources line, [1/4]..[4/4], no JS text, no JS markup in HTML); fixtures with
`--js-only`: js_only/mixed/js_src_layout/monorepo capture (11/11/1/2 tests); artefact has per-test ids, `works#2`,
skip/fail statuses, correct .ts/.tsx line numbers; node absent, vitest not installed (R1), vitest 2.1.0 too old:
exact Detected / Fix lines, Python continues, `--js-only` errors exit 1; --js-only/--python-only/--no-js/--no-python matrix; mutual
exclusion error; `--js-source .`, `--source .` opt-outs; explicit `--js-source dist` overrides the exclusion
(auto-detection falls back to whole project with the Note); bad roots exit 2; --js-arg deny-list and `--js-arg=--bail`;
bad --js-timeout values exit 2, a 2 s timeout kills a sleeping test group in 3 s; 'capture produced no data' path
reproduced (test deletes .via/js/cov); parse warnings still shown; hostile project path (quotes, $(), backtick, ${x}, unicode)
creates no side-effect file. No assertion smells among the new tests (only slow-* timing flags).

## Defects
- D1 (2.4): capture overhead on the repo is +1.13 s (+52%), over budget.
- D2 (STORY-VIA-291 AC1 / Detected line): a JS-only project run WITHOUT --js-only (`fx/js_only`, `js_src_layout`,
  `monorepo`, `node_missing`) prints `Detected: Python (pytest), JavaScript (vitest ...)`, runs pytest, which collects 0 tests,
  and fails with `Error: pytest exited with code 5` (exit 1); JS is never run. Repro: copy tests/fixtures/coverage_projects/js_only,
  link a real node_modules, `via coverage run`. Expect: Python not detected / pytest "no tests" (code 5) treated as Python-absent
  when JS is runnable.
## Minor notes
- N1: `--python-only` prints `JavaScript: not run (disabled by --no-js)` and the mutual-exclusion error names only `--no-js`/`--no-python` (exit 1).
- N2: security-scan-js now reports 20 warnings (0 errors) in the new `.mjs` files (was 0); exit 0.
- N3: `--js-timeout` below 1 s is silently raised to 1 s.
- N4: symlinked `node_modules` (as `tests/coverage_projects.py` creates for the fixtures) is refused by `via coverage run`; manual UAT needed a real copy (by design, the message says so).
