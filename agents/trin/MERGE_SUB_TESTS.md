# Merge Test Method audit of VIA SUB candidates

Author: Trin | Date: 2026-12-20 | Scope: tests only

## Input and freshness

Read the existing `coverage/via-test-quality-report.html`, generated
**2026-12-17 21:17 UTC**. Selected user-facing flagged rows with `subsumed=true`,
excluding skipped rows: **61 candidates**, **44 Python / 17 JavaScript**;
**35 slow-overlap / 26 slow-low**. Compared their named faster peers and current
test setup/actions/observations before choosing any merge.

All 17 JS rows predate the focused renderer refactor `865cc82`; they are stale
coverage evidence, not proof that current focused tests overlap. Python AST
lookup maps every named peer and 43/44 candidate methods to current source.
The missing method is the 208.5-second helper-call case already renamed and
right-sized by `80566d2`; its separate depth/hop checks remain intact.

Disposition: **8 distinct old report rows identify the 8 participating current
test methods**, folded into 4 methods in three merge groups (3 arrow + 2 JS-only
fixture + 3 JS overlap/N2 methods). These three JS method titles still mapped
exactly before merging, although their bodies/coverage had changed in `865cc82`.
Of the other report rows, **1 is already addressed and 52 are retained**.
Parameterized grammar, depth, layout and
root cases remain separate. No production, report, flagging or threshold edits.

## Verified merge groups

1. `test_js_capture.py`: the single-line arrow, multi-line arrow and unrelated/
   uncalled-arrow methods each invoked exactly `_arrow_project(tmp_path)`.
   Merge into `test_arrow_capture_records_each_called_body_without_unrelated_lines`:
   construct the same isolated project, run capture once, then retain all seven
   line-set checks (single-line, dollar-named, multi-line, block-bodied, empty
   test, uncalled arrow and cross-test leakage). Added diagnostic assertion
   messages. The report's named peer was the different out-of-root scenario;
   that peer remains separate. Three identical captures become one.
2. `test_coverage_fixtures.py`: the JS-only outcome and title-disambiguation
   methods each copied the same `js_only` project and ran `_vitest_results`.
   Merge into `test_js_only_reports_designed_outcomes_and_disambiguatable_titles`:
   retain exit 1, counts, time ceiling, duplicate titles, parameterized math/TSX
   titles and failed/skipped title-status checks. Both observed the same
   immutable result, so one run serves all observations. The unrelated watcher
   peer remains separate. Other project-layout/parameter cases are untouched.
3. `report.test.js`: the focused JS-overlap-warning and N2-guidance checks
   constructed identical `mixed()` payloads and called only `renderOverlapNotes`;
   the Python-only N2 check duplicated the Python-only no-warning mount.
   Merge their observations into two focused methods. Preserve All/JS guidance,
   exact warning copy/export, Python-view hiding, Python-only branch-prefix
   copy/guidance, and the distinct no-JS-data payload. Keep each distinct payload
   in its own fresh mount. Five report mounts become three. No full-page
   rendering was reintroduced; all nine integration tests are untouched.

Merges follow source-equivalent sibling setup/actions where the report's named
peer is unsuitable; no candidate was merged into a different scenario merely
because VIA marked it SUB.

## Complete candidate triage by source group

| Current source group | Old flagged SUB rows | Disposition and reason |
|---|---:|---|
| `tests/js/report.test.js` | 17 | Three methods folded as above; retain 14 other focused/integration behaviors. All old rows are stale after `865cc82`. |
| `test_js_capture.py` | 12 | Three arrow methods folded. Retain nine root-pruning, excluded-directory parameters, hostile path, config preservation, inspector-fallback and roots-hint cases: inputs/actions differ from their peers. Module-scoped `js_only` already shares its capture. |
| `test_coverage_fixtures.py` | 8 | Two identical JS-only runs folded. Retain six Python/mixed/layout cases with different project roots, runtimes or parameter inputs. |
| `test_javascript_parser_tsx.py` | 6 | Retain extension/depth parameter cases and deep-valid-file parser observations. Identical symbol coverage does not equate grammar routing or input size. |
| `tests/subprocess/test_sprint6_uat.py` | 5 | Retain separate create/modify/delete/ignored-file/error-resilience events and their isolated watcher fixtures. Startup/log peers do not perform those events. |
| `test_js_test_analyzer_bounds.py` | 3 | One old row already addressed by `80566d2`. Retain 5,000-hooks-by-tests and 10,000-deep nested-expect stress shapes; their adapter/file-reading peers do not enforce those resource bounds. |
| `test_coverage_report_html.py` | 2 | Retain clipping and pressed-colour constraints. They read different CSS selectors; merging removes no repeated expensive action. Their watcher peer is semantically unrelated. |
| `test_js_test_analyzer.py` | 2 | Retain nested-callback/member-chain deep-input parameters with reduced recursion limit. Their grammar-oracle peers use different inputs and do not enforce the same bound. |
| `test_coverage_import_js.py` | 1 | Retain the 100,000-record import cap case; its small status-metadata peer lacks the volume invariant. |
| `test_js_runner.py` | 1 | Retain attached-process-group timeout separately from the detached-child timeout peer; process topology is the tested condition. |
| `test_no_process_spawn.py` | 1 | Retain static source spawner-allowlist enforcement; a runtime watcher message is a different observation/action. |
| `test_coverage_import_js_hardening.py` | 1 | Retain near-cap compact-line memory assertions; a roots-validation rejection peer does not test retention/peak memory. |
| `tests/subprocess/test_sprint7_uat.py` | 1 | Retain MCP initialize protocol assertion. Its CLI-index peer does not initialize an MCP session; the MCP snapshot fixture already shares session setup. |
| `test_coverage_run_matrix.py` | 1 | Retain default-output JS-only pipeline behavior separately from the explicit-output importer peer; CLI defaults and persisted edge/status checks are different contracts. |
| **Total** | **61** | **8 folded, 1 previously addressed, 52 retained.** |

## Verification

Before Python edits, selected the five affected methods through the normal
coverage-instrumented `bobp make test` target: **5 passed, 50 deselected in
5.72 seconds**. After merging, selected their two replacements:
**2 passed, 50 deselected in 3.25 seconds**; call phases **0.90s** (arrow capture)
and **0.69s** (JS fixture). The aggregate covered statement/branch counts in
these two logs match; preservation of explicit assertions and cases is the
primary parity evidence. Logs: `build/merge-sub-baseline.out` and
`build/merge-sub-python.out` (gitignored).

Commands:

```text
bobp make test 'FILE=tests/unit/test_js_capture.py tests/unit/test_coverage_fixtures.py' 'ARGS=-q -k "called_single_line_expression_arrow or called_multi_line_expression_arrow or uncalled_arrows or js_only_runs_with_designed_outcomes or js_only_covers_titles" --durations=5'
bobp make test 'FILE=tests/unit/test_js_capture.py tests/unit/test_coverage_fixtures.py' 'ARGS=-q -k "arrow_capture_records_each_called_body or js_only_reports_designed_outcomes" --durations=2'
bobp make test-js
```

JS verification: **217 passed** (previously 218; one method collapsed).
`report.test.js` now has **85 tests** (previously 86), including the unchanged
nine integration cases. Log: `build/merge-sub-js.out` (gitignored).
`git diff --check` passes for the owned test/note/state paths.
No full dogfood, profiling or browser test was run;
the user handles browser validation. The old report was not regenerated, so no
claim is made about refreshed flags, coverage attribution, or full-suite timing.
Trace annotation does not cover this Codex run.

Verdict: **PASS for the bounded Merge Test Method slice**. Every distinct
observation in the merged methods remains, with isolated fixture state and
diagnostic assertions. Broader unfinished sprint gates remain open.
