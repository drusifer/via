# Fresh report: independent oracles and non-vacuous corpus checks

Author: Trin | Date: 2026-12-20 | Capture source: local main `c4a7e33`

## Capture and preserved artifacts

Ran exactly one `source .venv/bin/activate && bobp make test-coverage` before
editing tests. Used a unique disk-backed TMPDIR under ignored
`build/via-capture-20261220-zPv9nq` to avoid earlier tmpfs pressure. This placement
was inside the checkout and affected five tests; see the qualification below.

- Prior completed report preserved as
  `coverage/via-test-quality-report.completed-2026-12-17T2117Z.before-2026-12-20.html`.
- New report generated **2026-12-20 18:26 UTC** at
  `coverage/via-test-quality-report.html`; pre-edit copy preserved as
  `coverage/via-test-quality-report.completed-2026-12-20T1826Z.before-oracle-guards.html`.
- Complete capture log: `build/test-quality-capture-2026-12-20.out`.

All these generated artifacts are ignored and remain available locally.

| Fresh capture measure | Actual result |
|---|---|
| Report rows | 3,257: 3,032 Python + 225 JS |
| Python pytest result | 3,026 passed, 5 failed, 1 skipped in 348.26s |
| JavaScript result | 225 passed |
| User-facing flagged totals | Python 152, JS 35 (187 combined) |
| CLI quality-only flagged count | 183 (148 Python + 35 JS); this differs from the failed-inclusive UI count |
| Python coverage | 89.0% statements/branches; 1,011 / 1,110 symbols covered |
| JS symbol coverage | 104 / 106 (98.1%) |
| Python assertion-smell rows | 59: 58 conditional-only, 1 tautology |

The earlier right-sized memoization case now reports 0.0333s and `ok`. Old and
new timing observations are not a controlled same-environment benchmark; source,
test counts and execution conditions changed. The report is a pre-improvement
snapshot; it was not regenerated after the changes below.

## Capture failure qualification

`test-coverage` completed report generation and exited 0; **the Python suite was
not clean**. The five failures were placement-dependent:

1. Two `test_db_discovery` no-database cases returned the real repository's
   `.via/index.db`, as their tracebacks show. The nested temporary directories
   have that database in an ancestor.
2. `test_discovery::test_respects_gitignore` searches for `build` anywhere in
   absolute paths; the parent TMPDIR itself contains `build`.
3. The line-only coverage error case uses the long nested `.coverage` path.
   `generate_coverage_report` applies the 200-character `safe_display` limit to
   the complete error; the path pushes `--cov-branch` past the visible text,
   failing the test's instruction assertion.
4. The isolated integration capture inherited the repository's pytest root
   (recorded in captured stdout), produced an inner report with zero test rows,
   and lacked its own `.via/test_runs.json`. Its expected test ID was absent.
   This differs from an isolated temporary project outside the checkout.

Reran **only these five exact cases** with the default `/tmp`, without source
changes: **5 passed in 2.46s**. Log:
`build/test-quality-temp-placement-rerun-2026-12-20.out`. This supports the
placement diagnosis; it does not retroactively make the captured full run green
or remove those failed rows from the saved report. Future full captures should
keep temporary fixtures outside the checkout. No second full capture was run.

## Report-selected improvements

The fresh report still flags
`test_analyzer_result_is_a_pure_function_of_the_source` as a self-comparison.
Although repeat-call equality can observe some nondeterminism, it also passes
if the analyzer always returns `{}` and does not protect earlier results from
later calls sharing mutable state.

Replaced it with
`test_analyzer_preserves_oracle_results_across_different_sources_at_the_same_path`.
It uses two distinct, explicitly non-empty independent manifest oracles; checks
the first result, analyzes different source at the same filename, verifies both
the second oracle and the unchanged first result, then rechecks the first source
against its oracle. This retains repeatability and adds detection of empty
output, filename-only caching and cross-call result mutation.

The report also flags 33 parameterized corpus title-loop cases as conditional
assertions. Empty `rows` would bypass that loop; the schema check previously
allowed an empty list too. Added an explicit non-empty-row precondition to both
tests. All JS/TS/TSX parameter cases and all existing row/title/schema assertions
remain. These are schema/behavior guarantees, not threshold or flagging changes.

## Targeted verification

Before edits, the affected cases passed in the captured full run. Then temporary
test-only mutations supplied an always-empty analyzer result and empty rows in
the `good_assertions` cases. The new oracle check and six JS/TS/TSX title/schema
checks failed as intended (**7 expected failures**). All temporary mutations
were removed. Log: `build/test-quality-oracle-guard-sensitivity-2026-12-20.out`.

Normal verification:

```text
source .venv/bin/activate && bobp make test 'FILE=tests/unit/test_js_smell_corpus.py tests/unit/test_js_test_analyzer.py' 'ARGS=-q -k "preserves_oracle_results or every_manifest_title_appears or manifest_rows_are_well_formed" --durations=5'
```

**67 passed, 205 deselected in 2.03s**. The stronger oracle test took 0.02s call
time. Log: `build/test-quality-oracle-guards-2026-12-20.out`. Owned-path
`git diff --check` passes. No production changes, E2E/browser run, resource
profiling, second report, or claim of refreshed post-edit flag counts. The user
handles browser validation. Trace annotation does not cover this Codex run.

Verdict: **PASS for the bounded oracle/non-vacuity improvements**. Full-capture
failure rows retain their explicit environmental qualification.
