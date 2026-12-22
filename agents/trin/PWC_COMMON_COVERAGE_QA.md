# PWC-CM.3 common coverage QA

**PWC-CM.3 PASS.** All three runners appear in the same canonical HTML. The first capture and the correction history remain available below.

## Final managed capture and published report

The same full managed command ran against the corrected source. Native totals were 3,128 pytest passes with one known skip, 241 Vitest passes, and 35 expected single-attempt Chromium passes. No native failures. The 3,405 cases and their raw collector data are archived in `coverage/playwright-coverage/common-coverage/trin-final-native/`. The published output is `coverage/playwright-coverage/common-coverage/integrated.html`.

The default view covers 1,308 of 1,405 production symbols. It shows 3,371 timed measured cases, 3,091 cases in the passing-coverage Pyramid, 116 flagged cases, and 150 test-file rollups. Vitest covers 145/147. Chromium covers 20/33, has 33 result-only outcomes, and shows a partial measurement when the indexed project is selected. The shared app.js selection covers 31/33 and admits the faster cross-runner comparisons. The SQL check reconciles 168,458 covered-by links across 1,468 production identities. The shared `runQuery` counts once with three Vitest links and the Query Flow link. Both measured browser cases agree with the indexed app digest. Four reviewed requirements have five current evidence sites. The Query document has 2/110 asserted elements and 1/22 asserted controls. The report document has 0/196 and 0/28. Same-source Vitest evidence is unavailable.

The first modern retained snapshot was generated at 03:19:23 UTC on December 22. The clean snapshot was generated at 03:29:01 UTC with the same default scope and policy. The former 450,000-byte snapshot bundle bound omitted their default scatter/file detail. The focused retention fix prioritizes default detail for the two newest runs. Reconstructed points, rollups, and default target identities from the two immutable reports passed the production cleaner and bounds. Before now shows 3,369 points and 150 file rollups at 287.6577 recorded seconds and 1,306 covered targets. After has 3,371 points and 150 file rollups at 294.0401 seconds and 1,308 covered targets. The canonical report and live history agree. The live current capture fingerprint, original recording times, 16-entry count, checked-in legacy pin and native data are preserved. The December 20 legacy pin still shows its original labeled metrics with no common delta. Exact recovery proof and final interactive checks are in `coverage/playwright-coverage/common-coverage/trin-final-history/`.

Actual local-file Chromium verified the default all-runner table, runner reload state, app.js selection and both directions of `runQuery` lookup. The same checks passed with forced history API failure and no page errors. The bounded canonical comparison retains optional Vitest and app.js Before headline, breadth and file values. Their Before scatter explains that the series is unavailable. Chromium-only Before retains both points.

## First native capture

Executed `bobp make via ARGS='coverage run --playwright-js --source via -o coverage/playwright-coverage/common-coverage/integrated.html -- -v tests/'` with the project virtual environment and ordinary system temporary directory. The wrapper returned 0 and wrote one 3,404-row report. The native pytest log and the indexed results both record two failures.

| Runner | Passed | Failed | Skipped |
|---|---:|---:|---:|
| pytest | 3,124 | 2 | 2 |
| Vitest | 241 | 0 | 0 |
| Playwright Chromium | 35 | 0 | 0 |

The two skips match the previous managed full capture. All 35 browser outcomes were native expected passes on their sole attempt. The exact generated HTML, wrapper output, SQLite backup, Python and JavaScript collector data, and test metadata are in `coverage/playwright-coverage/common-coverage/trin-native/`. The manifest is `SHA256.json`. Existing report and index evidence were saved separately under `trin-before/` before the command.

The line-only Python collector negative changed from return code 1 to an empty successful report in `test_coverage_report_rejects_line_only_and_missing_coverage_file`. `test_every_element_the_script_looks_up_exists_in_the_template` also failed on the new dynamic `coverage-test-lookup` and `coverage-target-status` IDs.

## Shared metrics from the first captured HTML

The independent ledger recalculates set union, per-case coverage, efficiency, timestamps, eligible passing breadth, count/time bands, faster-peer scope equivalence, and per-file totals from the active report inventory and test links. The paired SQLite snapshot independently matches all 168,294 eligible published links across 1,466 report target identities after excluding skipped outcomes.

| Selection | Covered / measured | Outcomes | Timed measured | Pyramid tests | Flagged | Measured zero |
|---|---:|---:|---:|---:|---:|---:|
| All runners and source languages | 1306/1403 | 3,404 | 3,369 | 3,088 | 117 | 280 |
| Vitest | 143/145 | 241 | 241 | 239 | 8 | 2 |
| Playwright Chromium | 20/33 | 35 | 2 | 2 | 2 | 0 |
| All runners, JavaScript source | 143/145 | 276 | 243 | 241 | 10 | 2 |
| All runners, shared app.js source | 31/33 | 276 | 243 | 80 | 11 | 163 |

The single default audit table contains all three runner cohorts. Search, flagged filtering and lookup keep coverage denominators stable. Chromium displays 33 result-only outcomes separately from the two timed measured cases. Selecting the broader indexed production scope with Chromium retained 20/33 measured coverage and explicitly marked the additional eligible targets unavailable.

The shared `runQuery` target contributes one to the union and links to Query Flow and three Vitest rows. The ordinary root `via -mg '*' --via covers -mg 'runQuery' -tf -n 0 -oJ` query returns those same four. On the shared app.js scope, Query Flow matches 70% of its targets against a quicker Vitest peer and Status Bar has a faster contained Vitest peer. The captured full scope admits neither comparison between runners. The report follows target links to the corresponding audit row and uses Find targets to traverse back.

The Query page supports 2/110 asserted elements and 1/22 asserted controls. The report document is measured at 0/196 and 0/28 controls. Under Vitest, the same report controls are unavailable. All four reviewed requirements are verified, with five displayed evidence sites. Selecting Elements or Requirements hides the code charts.

## Historical and presentation evidence

The actual report includes the checked-in December 20 legacy pin and a new current common snapshot. The legacy snapshot carries 89.0 stored coverage, 1,118 stored covered symbols, and its recorded source scope. Its mixed coverage units are incompatible with the common projection; the comparison keeps After visible and withholds legacy deltas. The deterministic history exercise uses known compatible, incompatible-key, and incomplete comparison snapshots together with the real After data. It verifies selected-history aggregate rows, two Before scatter points, 20 independent breadth bins, immediate-previous coverage regression, and explicit missing-series fallback.

Findings from the first capture that were addressed before publication:

- A saved `file://` report under jsdom throws `SecurityError` when a Runner change calls modern `history.replaceState`. The same artifact passes the filter exercise from an HTTP URL. The legacy renderer already handles the exception by setting the hash directly.
- The Pyramid stores missing duration counts per band but discards them when rendering. The scatter draws one red for every flagged category while the visible legend displays a distinct color for each and advertises a fixed range and animation absent in the implementation.
- The modern Before pane declares the legacy snapshot incompatible but omits its original labeled readings. The modern footer is empty.
- The modern instructions still use parts of the legacy vocabulary and specify a checkpoint covering pytest and Vitest only. An active-scoped null sort value falls back to the legacy metric and may change audit order.

Reproduce the independent checks using `coverage/playwright-coverage/common-coverage/verify-index.py` and `verify-common-ui.mjs`. Pass the native archive directory to the Python checker and the HTML path to the JavaScript checker. The JavaScript checker accepts `--history-fixture` for deterministic modern history and `VIA_QA_FILE_URL=1` for local-file behavior. These checks do not run native suites or modify the report.
