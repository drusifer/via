# Sprint 29 Phase 3 verification (Task 3.3) - Trin, 2026-12-16

Scope: commits 33ec94f (3.1/3.2) and 53213fe. Verdict: **PASS with defects** (D1 Medium, D2-D5 Low). Task 3.3 ticked.
Scratch work: `/tmp/claude-1000/-home-drusifer-Projects-via/99818e57-e2e6-4c4e-afb4-238cb3c49ebe/scratchpad/`.

## 1. Real run on this repo
- `.venv/bin/via coverage run --no-js` (baseline): 2217p/2 skip, 2219 tests, 109,994 python edges, hash 43b64453...
- `--js-only`: 129 vitest tests -> 129 `test_runs` rows language=javascript (129 pass; vitest said 129 pass); 128 `<test>` symbols (the 129th covers no symbol), 393 edges, only in `via/web/static/app.js` (305) and `utils.js` (88). Ids like `tests/js/dom.test.js::buildQueryBody > defaults pattern to "*" when empty`.
- Full run (both languages): python edge hash identical to baseline (109,994 edges), JS 393 edges identical; python rows 2219 (pass 2216/error 2/skip 1; one pytest test flips skip<->pass between runs, unrelated).
- Idempotency: `import-contexts --language javascript` twice: identical edge sets, counts, no duplicates.
- Hand spot-check (test source read against `app.js`/`utils.js`):
  1. `buildQueryBody > defaults pattern...` -> `buildQueryBody`, `relMode`, `selectedChips`, `$$` linked (correct); `$` NOT linked (called 3x, see D1).
  2. `intensityColor > clips values above 300%` -> `intensityColor`, `_mixColor`, `_lerpChannel` (correct, nothing else).
  3. `selectedChips > returns empty array when no chips selected` -> `selectedChips`, `$$` only (correct).
  4. `updateStatus > silently ignores fetch errors` -> `updateStatus` only; `relTime`/`$` correctly absent (fetch rejects first).
  5. `renderList > escapes HTML in symbol names` -> `renderList`, `h`, `relPath`, `badgeClass` (correct); `$` missing (D1).
  6. `showLoading` tests: `$` linked in 1 of 4 tests only, inconsistent (D1).
- `via -mg '*' -tf --via covered-by -mg '*defaults pattern*' -oJ` returns the 4 symbols; reverse query by `buildQueryBody` returns 10 rows (one per covering test).

## 2. Per-language stale data (fixture `mixed`, JS in `web/`)
- JS test file deleted, `--js-only`: warning `Warning: JavaScript: this import covers 3 tests, 10 were previously tracked...`; JS rows 11 -> 3, edges 12 -> 5 (stale removed); python rows/edges byte-identical.
- Reverse: python test deleted + `--no-js`: python 3 -> 2, JS untouched (identical edges). No shrink warning at 3 -> 2 (threshold is "< half").

## 3. Fixtures (copied to scratch, project-local node_modules)
- js_only: pass 9 / fail 1 / skip 1, 12 edges, failing test linked, skipped test has no edge, `neverCalled` never linked. src/ roots only.
- mixed: python 3 + JS (in `web/`) both imported; `works`/`works#2` duplicate-title disambiguation, `it.each` ids kept.
- js_src_layout: test file inside `src/` is excluded as a source; 1 edge. monorepo: same-titled tests in packages a and b are distinct ids by path; 2 edges.
- Note: `link_vitest_modules` docstring says it handles `web/` for mixed but links the project root; I linked `mixed/web` by hand (test-helper doc nit).

## 4. TS/TSX body ranges (scratch `ts/a.tsx`, real vitest project `tsproj`)
`_js_body_ranges` is exact for: declarations, `export` declarations, block arrows (header and `}` excluded), multi-line expression arrows (expression lines), class methods/getters/constructors/static, overloads (signature lines excluded), JSX bodies, async arrows, all of .js/.jsx/.mjs/.cjs/.ts/.tsx/.mts/.cts; syntax-error, >5 MiB, binary and missing files return `{}` without raising; comments and `'use strict'` excluded.
Docstring limitation list is INACCURATE (D2): `const f = function(){}` is a parser *global*, not a function symbol (range computed, never used, never linked); not mentioned: abstract classes and their methods, generator functions, object-literal methods, namespaces, `export default function(){}`; a directive-only function keeps its whole span (header and `}` count).
End to end on `tsproj`: declared/block-arrow/callback-inside-function/class-method link correctly; `oneLiner`, `multiExpr` (expression-bodied arrows) produce EMPTY line sets and no edges (D1); `fnExpr`, class-field arrow, abstract-class method, generator, object method: no edges (matches the by-design list).

## 5. Hostile artefacts (scratch copies; DB compared before/after)
All rejected whole-bundle cases leave the DB byte-identical, rc=1, clear `Error: JavaScript import rejected, the index is unchanged: <reason>`: all worker files truncated, no worker files, all zero tests, `cov` dir symlinked to /etc.
Per-file rejections (rc=0, other files imported, footer `1 worker files ignored: <reason>`): truncated, 10,000-deep and 300-deep nesting, 17 MiB, NaN, Infinity, negative duration, 1e9 line, bool line, string line, duplicate id in file and across files, bad status, ESC/NUL in id, 2000-char id, BOM, top-level list, symlinked worker file; `*.tmp` and `evil.json` names are ignored.
Paths (each yields `1 coverage path(s) ignored`, zero edges): `../../../etc/passwd`, `/etc/passwd`, backslash, `C:/x`, `src//math.ts`, `src/./math.ts`, NUL, `node_modules/`, `.git/`, test file, symlink-to-file outside, symlinked directory, ESC and U+202E in path.
roots.json (`../x`, absolute, depth 20, 65 entries, NaN, garbage, 2 MB, symlink) and `VIA_JS_ROOTS` (`../x`, not JSON, depth 50) never widen the import and print escaped reasons. Python `test_runs.json` tamper (NaN, truncated, depth 5000, bad status, symlink) warns and ignores the file (python run history is cleared, as before 33ec94f).
Gaps: D3, D4.

## 6. `--language`
default python; `javascript`/`python` ok; `ruby` and `JavaScript` rejected by argparse (rc 2); path argument ignored for javascript (`/etc/passwd`, `../x` harmless); missing capture / missing DB / empty cov -> clear Error, rc 1.

## 7. Suites
make test x2: 2218 passed 1 skipped both runs; targeted golden + new files 194 passed; npm test 129; make test-e2e 28 passed, `git status` unchanged (only agents/ files); make security: bandit 0; make security-scan-js: 0 errors, 20 warnings, 2 inline suppressions. Python-only output on `py_only` fixture has no JavaScript lines; Phase 1 golden payload test passes.
Smell check (`coverage run` report): of 187 new tests, 183 ok; `test_a_100k_test_file_imports` and `test_real_mixed_run_keeps_python_data_intact` slow-overlap (5.7 s, 3.0 s), `test_real_js_only_run_imports...` slow-0uniq (1.0 s); one `conditional-only` smell (D5).

## Defects
- **D1 (Medium, Neo; capture rule from Phase 2, visible in Phase 3 results)**: expression-bodied arrow functions (`const f = x => expr`, one line or several) never receive per-test edges, because the worker line set is empty for tests that only call them. Repro: scratch project `tsproj` (`src/lib.ts` `export const oneLiner = (a: number) => a * 2;` and a test calling it) -> `via coverage run --js-only` -> `.via/js/cov/*.json` has `"lines": {}` for that test, no edge. On this repo `$` in `via/web/static/app.js:37` (`const $ = id => document.getElementById(id)`, used by nearly every DOM test) is linked to only 2 tests, apparently the module-import/first-call ones (false positive for those, false negative for the rest). Task 3.1's `test_arrow_expression_body_uses_the_expression_lines` is unit-only and does not catch it; an E2E case on a fixture is needed. Understates the safety net for the most common JS helper style.
- D2 (Low, Neo/docs): `_js_body_ranges` docstring limitation list inaccurate/incomplete (see section 4). Task 4.3's honest line should use the corrected list.
- D3 (Low, Neo): a read-only or locked `index.db` makes `import-contexts --language javascript` print a raw `sqlite3.OperationalError` traceback (DB unchanged). Repro: `chmod 444 .via/index.db` then run it.
- D4 (Low, Morpheus/Switch decision): a bad explicit `VIA_JS_ROOTS` (e.g. `["../x"]`, or a file path such as `["src/math.ts"]`) fails closed but exits 0 with `Imported ... 0 across 0 tests`, replacing previously good JS edges with none; also `roots.json` failures are double-reported (`1 source root(s) ignored: invalid` plus the reason).
- D5 (Low, Neo): `test_header_directive_and_closing_brace_lines_are_outside_every_range` asserts inside a loop over `ranges.values()` (conditional-only smell, vacuous if the fixture yields no ranges).
- Pre-existing, not Phase 3: 47 `covered-by` rows in this repo's `.via/index.db` point at a non-existent `to_symbol_id` (present in the pre-run backup too); the cascade on test-symbol deletion was not reliable on an older index.

---
# Re-verification and Phase 3 UAT (Task 3.5) on c7e3e8b - Trin, 2026-12-16

**Verdict: FAIL (Task 3.5 NOT ticked)**. D1-D5 fixed; two new defects (D6 Medium, D1b Low-Medium).

## D1-D5 re-check (original repros)
- D1: PASS for one-line expression arrows: scratch `tsproj` `oneLiner` tests now link `oneLiner`; `$` in `app.js` is linked to 71 tests (was 2); JS edges 393 -> 462, 128 tests, 129 rows, python rows untouched. **Residual D1b** below.
- D2: PASS. `js_body_ranges.py` docstring now lists `const f = function(){}`, generators, object-literal methods, abstract classes, class-field arrows and namespaces as non-symbols; matches observed edges (`fnExpr`, `gen`, `obj`, `svc field`, `abstract` get none).
- D3: PASS. read-only and locked DB: `Error: JavaScript import failed, the index is unchanged: ...` + `Fix: ...`, rc 1, no traceback, DB unchanged.
- D4: PASS. `VIA_JS_ROOTS` `["../x","/etc"]`, a file path, non-JSON, depth 50, and roots.json with only bad/absolute/65 patterns: `Error: ... no usable source root ...` + `Fix:`, rc 1, DB unchanged. Cosmetic leftover: corrupt roots.json (garbage/deep/NaN/symlink/2 MB) is ignored and prints both `1 source root(s) ignored: invalid` and the reason.
- D5: PASS (assert is now `covered` non-empty plus disjointness, no loop).

## New defects
- **D6 (Medium, Neo)**: `tests/unit/test_coverage_import_js_hardening.py:320` `test_plugin_writes_only_known_statuses` calls `pytest_plugin._TEST_RUNS.clear()` on the real module global (not monkeypatched). Under `via coverage run` (plugin loaded) this wipes the outer session's run history: `.venv/bin/via coverage run --no-js` on this repo now prints `Imported per-test covered-by relationships: ... across 2285 tests` but `Imported test run metadata: 1751 tests` (534 tests lose status/duration; the report says `1751 tests`). Before c7e3e8b it was 2219/2219. Fix: `monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {})` as `test_pytest_plugin_safety.py` does.
- **D1b (Low-Medium, Neo)**: multi-line expression-bodied arrows whose expression starts on a later line than `=>` still get no edge: `export const multiExpr = (a: number) =>\n  a *\n  3;` -> worker lines `[11]` (header only), body range is (12,13), so no edge; the docstring says "an expression body spans the expression". Repro: scratch `tsproj` (`src/lib.ts` lines 11-13, test `multiExpr`). Also `test_a_called_multi_line_expression_arrow_records_its_expression_line` failed once in one loaded full run (vitest `Timeout waiting for worker to respond`, 836 s pytest run while the machine was busy), passes in isolation and in both `make test` runs: timing flake under load.

## Phase 3 UAT evidence
- Python edges: `--no-js` run vs after JS import: identical hash (118,133 edges); JS re-import x2 idempotent (462 edges, identical sets); test code now has 2285 tests so the old 109,994 baseline no longer applies.
- Fixtures on c7e3e8b: js_only (9 pass/1 fail/1 skip, 12 edges), js_src_layout (1), monorepo (2), mixed (python 3 + JS 12) identical to the first pass. Stale per-language: JS shrink 10 -> 3 prints `Warning: JavaScript: this import covers 3 tests, 10 were previously tracked...`, python untouched; python shrink 3 -> 2 leaves JS identical.
- Hostile (all re-run): truncated/deep/17 MiB/NaN/Infinity/1e999/1e9 line/bool/dup ids/bad status/control chars/BOM/symlinks: bad file skipped and reported or whole bundle rejected with rc 1 and DB byte-unchanged; path attacks yield `coverage path(s) ignored` and zero edges.
- Caps: 5001 worker files -> `more than 5000 worker files`; 17 x 16 MiB -> `worker files total more than 268435456 bytes`; 200001 tests (file over 16 MiB), 200001 lines, 5001 files per test: file ignored with reason; all rc handled, no traceback.
- Python `test_runs.json` tamper: bad entries skipped and counted (`2 test_runs.json entries ignored`), `rerun` outcome stored as `error`.
- `--language` flag unchanged and correct (earlier section 6).
- Suites: `make test` x2 2284 passed / 1 skipped (123-130 s); `npm test` 129; `make security` bandit clean; `make security-scan-js` 0 errors, 25 warnings, 2 suppressed. `make test-e2e` (default parallel workers) failed 2-5 of 28 on four consecutive runs with cold-server 30 s timeouts while machine load was 4-5 (k3s etc.); the same flakiness reproduces on 53213fe in a worktree, so it is environmental. `npx playwright test --workers=1`: 28 passed, `git status` clean (non-agents).
- Smell check (113 new/changed-file tests in the 1751-test report, which is itself truncated by D6): 0 smells, 94 ok, 19 slow flags (mostly real vitest subprocess tests, 0.7-1.6 s).
- Note: a stray `via index .` process from another agent's scratch dir was left running; I terminated it (pid 576908) while diagnosing load.

---
# Re-run on d118216 (rules: make targets only, no probes) - Trin

**Status: PARTIAL, Task 3.5 NOT ticked (two checks need a `via coverage run` on this repo, held back as ad-hoc probes pending the owner's answer).**
- `make test` (once, machine idle, load 1.3): 2298 passed, 1 skipped, 123.70 s (2:03). `npm test`: 129 passed, 1.99 s.
- D6 guard: `tests/conftest.py:19-22` autouse check fails any test that clears or replaces `pytest_plugin._TEST_RUNS`; `test_plugin_writes_only_known_statuses[*]` pass under it (whole suite green).
- D1b: `test_a_called_multi_line_expression_arrow_records_its_expression_line` passes (real vitest); targeted run of the hardening, js_capture, js_body_ranges and plugin-safety files: 130 passed in 24.70 s. One-off scratch repro (`const multiExpr = (a) =>\n a * 3;`) NOT re-run (needs a probe).
- D1-D5 and hostile/caps/fixtures/`--language`/locked DB: covered by the passing suites (test_coverage_import_js*, test_coverage_import_language); my earlier manual results on c7e3e8b stand but were NOT repeated on d118216.
- NOT verified on d118216: (a) real-repo `via coverage run --no-js` gives `test_runs` rows == tests collected (2299 expected), (b) Python edge hash identical to the Python-only baseline. Both need one `via coverage run --no-js` (about 2.5 min, same load as `make test`); the owner has not yet approved it. e2e/security/scan-js not re-run in this pass (last results on c7e3e8b: e2e 28 with --workers=1, security clean, scan-js 0 errors).

---
# Closeout on 86b07ad (review only, no runs) - Trin

**Verdict: PASS, Task 3.5 ticked.** Read `tests/unit/test_coverage_phase3_invariants.py` (6 tests). Neo's full run: 2304 passed / 1 skipped, 123.97 s; mine on d118216: 2298 passed / 1 skipped, 123.70 s, npm 129 in 1.99 s.
- Row count (D6 invariant): drives the real plugin hooks (`pytest_runtest_logreport`, `pytest_sessionfinish`) with pass/fail/skip/setup-error outcomes, imports for real, and asserts `test_runs` rows == tests with exact statuses and language, for Python, JavaScript (incl. `todo`) and mixed (JS rows survive the Python import). The cause of D6 itself (another test clearing the global) is pinned by the autouse guard in `tests/conftest.py:19-22`. Sound.
- Python edge identity: the literal baseline is correct by hand-derivation (alpha body line 2, beta body line 5; `test_ab` covers both; header lines 1 and 4 unused), is compared with the default and explicit `language="python"` imports, and after a JavaScript import. Sound for what it covers.
- Non-blocking gaps for Neo (unit tests, not blockers): (1) the baseline fixture has no class/method, no header-line-only hit (must create no edge) and no multi-file case, so the class-deferral and body-range-tightening paths of the Python linker are only covered by older tests and my earlier real-repo hash comparison (identical at 33ec94f vs the Python-only baseline, and unchanged by a JS import at c7e3e8b); (2) nothing tests that the conftest guard actually fires when a test clears `_TEST_RUNS`.
- Not re-run on d118216 by me (per instruction): e2e, `make security`, `make security-scan-js`; last results (c7e3e8b): e2e 28 with `--workers=1`, security clean, scan-js 0 errors.
