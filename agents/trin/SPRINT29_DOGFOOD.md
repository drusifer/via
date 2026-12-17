# Sprint 29 Task 6.2 (stretch): Dogfood report on this repo

Author: Trin | Date: 2026-12-17 | Commit under test: f3dab68 (main, working tree = docs only)
Command: `bobp make test-coverage` (= `python -m via coverage run --source via -o coverage/via-test-quality-report.html -- -v tests/` in `.venv`)
Result: exit 0 in one run, no retry needed. Full dogfood was feasible on this box (Pi 5 class, 8 GB; load 0.5-1.0, no orphan processes; one small `/tmp/pytest-of-drusifer` dir with 4 entries, left alone).
Generated output (`coverage/`, `.via/`, `build/`) is gitignored; nothing tracked was modified; nothing pushed.

## Baseline numbers (for retro)

| Metric | Value |
|---|---|
| Wall time, whole `test-coverage` pipeline | about 256 s (13:52:28 start, report written 13:56:44) |
| Pytest phase (per-test coverage on) | 200.1 s, 2777 passed, 2 skipped (plain `make test` at 13:51 was 177 s: coverage overhead about 13%) |
| Vitest phase | 4 files, 206 tests passed, report duration 9.0 s |
| Python tests in report | 2779 (collected = imported: 143,521 covered-by edges) |
| JS tests in report | 206 (462 covered-by edges, 205 tests with edges) |
| Total tests in report | 2985 |
| Flagged (report KPI) | 149 (Python 130, JS 19); "flagged_total" 157 incl. 8 non-counted skipped/failed rows |
| Python flagged breakdown | 58 smelly-assert, 37 slow+overlap, 32 slow+low-cov, 3 slow+0-unique, 0 slow+0-cov, 0 mocks-only |
| JS flagged breakdown | 17 slow+0-cov, 2 slow+low-cov |
| Smells (all) | 58: 57 conditional-only, 1 tautology; all in Python tests; JS smells = 0 |
| Failed (report) | 9 (all `error`, see F1: false failures); skipped 2 |
| Python coverage | 88.4% stmt+branch (10361 stmts / 1030 miss; 3520 branches / 581 miss) |
| Python symbol coverage | 944 / 1046 covered (102 uncovered) |
| JS symbol coverage | 38 / 62 covered = 61.3% (24 uncovered); flagged as understated by the report |
| Slow tests (>0.5 s Py, >0.1 s JS) | 91 slow = 142.9 s of 197.6 s total test time (72.3%) |
| Report size | 2,507,990 bytes (2.4 MiB) HTML, self-contained; `.via/` 63 MB (index.db 43.6 MB) |
| Index | 1177 files, 29,719 symbols (Functions 1759, Classes 542, Methods 1962) |
| JS auto-detected source scope | `agents/trin/sprint29_phase5_screenshots, scripts, via/data/js, via/data/report, via/web/static` |
| Parse warnings | 1 (`tests/fixtures/js_smells/extras/broken_syntax.test.ts`, intended fixture) |

Slowest Python files: test_js_test_analyzer_bounds.py 29.7 s, test_javascript_parser_tsx.py 22.1 s, test_coverage_import_js.py 20.4 s, test_js_capture.py 17.6 s, test_coverage_report_html.py 13.6 s.

## JS triage (via/web/static/*.js and JS in scope)

Product JS in `via/web/static` is only `app.js` (666 lines) and `utils.js` (101 lines): 40 symbols, 38 covered (95%), 2 uncovered. The headline 61.3% is dragged down by in-scope non-product files. Breakdown of the 24 uncovered JS symbols:

| Group | Symbols | Verdict |
|---|---|---|
| `via/web/static/app.js`: `renderDiagram` (25 LOC), `renderIcicleD3` (67 LOC) | 2 | REAL gap: mermaid and D3 rendering are not exercised by the jsdom tests (D3 only has a no-D3 fallback test). Candidate for e2e/Playwright or a stubbed-D3 unit test. |
| `via/data/js/via_vitest_setup.mjs` (18) and `vitest.via.config.mjs` (4) | 22 | TOOL HARNESS, loaded in the Vitest worker/config process before per-test capture exists, so it can never show as covered. Auto scope pulls it in only because this repo ships via itself. Noise in this repo; harmless elsewhere. Candidate: omit `via/data/js/**` here, or unit-test the pure helpers (`decodeMappings`, `lineStartsOf`, `parseRoots`, `toPosix`) by importing them. |
| `via/data/report/report.js` (1062 lines) | 0 symbols found | BLIND SPOT: it is an IIFE/object-literal module (`(function (root) {...})`), so the symbol model sees nothing. Consequence: all 77 tests in `tests/js/report.test.js` show 0 covered symbols, and 17 of them (the slow ones, 7.1 s of the 9.0 s JS time) are flagged **slow + 0 cov**. They are not hollow (each has 2-15 assertions and drives the real report.js). False positives caused by a documented limit ("understated": no nested functions, callbacks, object-literal methods, function expressions). |
| `agents/trin/sprint29_phase5_screenshots/shot.mjs`, `scripts/security-scan-js.mjs` | 0 symbols | In auto scope but contribute nothing; they only widen the scope string. `agents/**` scripts should not count as product JS. |

JS smells: none. All 206 JS tests were statically analyzed (every one has asserts >= 1, min 1, max 15); 0 NO MATCHER, 0 NOT-THROW ONLY, 0 conditional-only, 0 tautology. The smell detector itself is covered by 58 corpus tests under `tests/fixtures/js_smells`. Two JS tests are slow+low-cov (`dom.test.js::showLoading > makes #loading visible`, `coverage-view.test.js::flattenHierarchyForFallback > skips the unnamed root node`, 0.14 s each, first-test jsdom warmup; ignore).

## Findings

### F1 (defect, medium): 9 passing tests are recorded as `error` / "Failed" in the report
Pytest passes them, but `.via/test_runs.json` stores status `error`, so the report counts 9 failures and draws dark failed outlines. Cause (code-confirmed in `via/pytest_plugin.py` plus the tests): the tests do `monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {...})`, so the plugin's own `call` report is written into the replacement dict. The real `_TEST_RUNS` keeps only the `setup` entry with `status=None`, which `pytest_sessionfinish` turns into `error`. Affected: `tests/unit/test_pytest_plugin_safety.py` (2), `tests/unit/test_coverage_phase3_invariants.py` (3), `tests/unit/test_coverage_import_js_hardening.py::test_plugin_writes_only_known_statuses[...]` (4 params: rerun, empty, xfailed, weird). Fix options: the tests mutate the dict in place (`monkeypatch.setitem` / `.clear()` + restore) instead of replacing the module attribute, or the plugin keeps a stable reference. Dogfood-only symptom: a clean repo reports 9 false failures.

### F2 (report quality, low): JS slow + 0 cov false positives for module-pattern JS (see report.js row above)
Known limitation, but on this repo it is the single biggest JS signal (17 of 19 JS flags). Options: extract IIFE/object-literal/exported-function-expression symbols, or suppress "slow + 0 cov" for a JS file whose symbols are all unextractable (report a "symbols not extractable" note instead of a flag).

### F3 (scope hygiene, low): JS auto scope includes tool harness and agent scripts
`via/data/js` (22 uncovered symbols, 92% of the uncovered JS symbols) and `agents/trin/sprint29_phase5_screenshots` inflate/deflate the JS headline. With only `via/web/static` in scope the figure would be 38/40 = 95.0%. This echoes the D1 fix (Python safety net scoped to source roots).

### F4 (test smells, low): 57 `conditional-only` flags are mostly corpus-driven loops
Top files: `tests/unit/test_js_smell_corpus.py` (33) and `tests/unit/test_js_test_analyzer.py` (25): assertions inside `for`/`if` over manifest rows. These are intentional table-driven checks; the detector is right in spirit (a loop over an empty corpus asserts nothing) but a non-empty guard would clear them. One `tautology` (1) to review. Convert to `pytest.mark.parametrize` or add `assert rows` guards.

### F5 (suite speed, informational)
72% of test time is in 91 slow tests; 37 are slow+overlap (41 s) and 32 slow+low (95 s). Largest single wins are in the five slowest files above. Per ADR-27 discipline, do not delete on Unique=0 alone.

### Python safety net (for context)
102 uncovered symbols; the biggest are CLI entry points (`via/__main__.py:_run_index_command` 111 LOC, `_run_stats_command`, `_run_index_watch`, `_run_mcp_command`, `_run_install_command`), `FileDiscovery` (125 LOC), `run_mcp_server`, `ask` handler, web handler `_handle_query/_handle_static`. Modules under 85%: `commands/ask.py` 41.2%, `__main__.py` 52.5%, `commands/mcp.py` 55.8%, `api/query_builder.py` 56.6%, `web/handler.py` 58.1%, `mcp/server.py` 58.6%. Most are covered through subprocess/e2e paths that per-test capture cannot attribute; treat as a mix of real gaps and attribution limits.

## Proposed BACKLOG.md entries (@Cypher to write; suggested home: Sprint 30 candidates / Security and Tech Debt)

1. **Plugin-state tests report false failures** (F1, Trin). Make the 9 tests that replace `pytest_plugin._TEST_RUNS` mutate it in place (or give the plugin a stable store), then assert the dogfood report shows 0 failed. Size S. Add a guard test: a passing pytest run never yields `error` in `test_runs.json`.
2. **JS module-pattern symbol extraction** (F2). Extract symbols from IIFE/UMD/object-literal modules (e.g. `via/data/report/report.js`) so "slow + 0 cov" stops flagging 17 correct tests; interim option: a "symbols not extractable" note instead of a flag. Size M.
3. **Exclude tool harness and agent scripts from JS auto scope** (F3). Never auto-detect `agents/**`; offer `via/data/js` omit for this repo (or unit-test its pure helpers). Size S.
4. **Cover `renderDiagram` and `renderIcicleD3` in `via/web/static/app.js`** (92 LOC, the only uncovered product JS). Stubbed D3/mermaid unit tests or a Playwright path. Size M.
5. **Clear the 57 conditional-only smells** in `test_js_smell_corpus.py` and `test_js_test_analyzer.py` (non-empty guards or parametrize) and review the 1 tautology. Size S.
6. **Dogfood in CI as a non-gating job** (informational): publish the 2.4 MiB report and the baseline numbers above; track slow share (72.3%) and flagged count (149) per sprint. Size S, owner Tank.

Targets proposed for Sprint 30 retro compare: failed 9 -> 0, JS flagged 19 -> <=2, JS symbol coverage 61.3% -> >=90% in product scope, Python conditional-only 57 -> 0.

## Reproduce
`source .venv/bin/activate && bobp make test-coverage` then open `coverage/via-test-quality-report.html`. Extracted data used here: the `DATA` object embedded in the report HTML.
