# Sprint 29 F1 fix check (Trin, commit 5f2a901)

Verdict: PASS. No defects for Neo. Two non-blocking observations.

## 1. Skipped count 2 -> 1 (2777p/2s -> 2780p/1s)
Arithmetic: 2777+2 = 2779 tests before; 2780+1 = 2781 now = +2 new tests (Neo's two guard/replay tests) and one former skip now passing.

Skip markers in tests/ (everything else is `needs_node`, which is satisfied here, or a `parse_error` skip, deterministic):
- `tests/uat/test_sprint5_uat.py:572` (test_uat_4_3 inverted references): SKIPS TODAY (`bobp make test FILE=... ARGS="-rs --no-cov"`: 24 passed, 1 skipped, reason "CLI rendering returns empty but database has: ['MY_CONSTANT']"). This is the surviving skip.
- `tests/uat/test_sprint27_phase2_cycle1_uat.py` lines 72 and 96: runtime `pytest.skip` when the REAL `.via/index.db` lacks `covered-by` edges (or `line_end`) for `get_symbol_coverage_counts`. Today: 4 passed, 0 skipped; index has 11 covering tests and method line_end 2160. This is the skip that went away.

Evidence it is the sprint27 UAT: the file passes 4/4 now; in a scratch copy of index.db with the 11 `covered-by` edges for that symbol deleted, the same test skips with "get_symbol_coverage_counts not found or uncovered in the real index right now". History agrees: the count has flipped 1 <-> 2 across sprints (Sprint 27 notes: 1 vs 2 skipped) with no test change. I cannot prove the 13:51 index state after the fact (index.db is rewritten by every coverage run, 14:07 and 14:13 today), so this is the only candidate consistent with all evidence, not a recorded observation.

Classification: environment/state-dependent, not node/vitest/chromium/FIFO. Cause is the gitignored real index being stale or not yet coverage-imported when the suite runs. By design (the test says "run make via_index && make test-coverage first"), but fragile: the suite's skip count depends on whether a coverage run preceded it. Not accidental in the sense of a bug; a weak spot in test hygiene.

The surviving skip (sprint5 UAT 4.3) is the accidental kind: a deterministic fallback `pytest.skip` on `returncode != 0 or empty stdout` that hides a CLI rendering gap (the DB assertions passed). Same pattern at lines 510 and 537 (currently not firing). Suggest backlog: replace skips with asserts or xfail(strict) with a reason. Non-blocking, pre-existing.

## 2. swapped_test_runs and the strengthened D6 guard
Read the diff: `swapped_test_runs` restores in `finally` before the body returns, so the `call` report lands in the real store. Correct. No `monkeypatch.setattr(... "_TEST_RUNS" ...)` remains in tests/.

Does the guard genuinely fail the old pattern? Yes, in a real pytest run (not only the synthetic test). Probe in scratch dir with a copy of tests/conftest.py, run with `-p via.pytest_plugin`:
- test using `monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {})`: ERROR at teardown, "this test's call report went to a replaced via.pytest_plugin._TEST_RUNS", and test_runs.json says `error` (the F1 symptom reproduced);
- test using `swapped_test_runs()`: passes, row `pass`.
Why it works: autouse guard is set up first, so monkeypatch tears down before it; identity check passes, but the real store holds only the setup entry (status None), which the new check catches.

Caveats (non-blocking):
- The guard is inert unless the plugin is loaded (plain `bobp make test`, no `-p via.pytest_plugin`: both probe tests passed). It only enforces under `via coverage run` / `make test-coverage`. The plain suite relies on the two unit tests (hand-driven guard + phase replay), which are honest but synthetic. Suggest Neo/Tank keep the 0-error-rows check in the coverage gate.
- The phase-replay test hard-codes the monkeypatch body as a stand-in; it documents the mechanism rather than running a real fixture. Acceptable; the real-pytest probe above closes that gap.
- Re-ran the two touched files with the plugin loaded (`ARGS="-p via.pytest_plugin --no-cov"`): 15 passed. Full suite not re-run (Tank's C.1 was green).

Note: my targeted runs rewrote the untracked `.via/test_runs.json` (5 KB, partial); re-run `make test-coverage` before any further dogfood numbers.
