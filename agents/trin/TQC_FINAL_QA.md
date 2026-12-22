# TQC-4.1 final report QA

## Final verdict

**TQC-4.1 passes.** The normal `bobp make test-coverage` rerun under default `/tmp` generated the 23:11 UTC report. Native pytest passed 3,070 tests in 205.96 s with the same one skipped test as the archive. Native Vitest passed all 235 tests across seven files in 12.64 s. Python's exact test IDs and statuses matched the final report payload. The report contains all 3,306 tests, zero failures and no new skips. [Final report](../../coverage/via-test-quality-report.html) · [Native log](../../coverage/test-cleanup-2026-12-21/final-normal-run/build.out)

TQC-4.0 uses the existing deferred initialization and spectrum renderer for the 5,000-row test while keeping its Time click, exact 20-bin and `5999.000s` assertions, and the small fixture's full mount. The existing five-second timeout remains in force. The native duration moved from 5,891.771 ms and a timeout in the first normal capture to **471.234 ms** in the final capture. VIA recorded 5.8492 s with `failed` and then 0.4391 s with `slow-overlap`. The intervening test-only check passed all 235 JavaScript tests. [Histogram evidence](../../coverage/test-cleanup-2026-12-21/final-normal-run/histogram-recovery.json)

Every archived ID is accounted for exactly once. The final 281 unclassified rows comprise 279 Python bookkeeping-only IDs, the same Python skip and the same raw-text JavaScript check. Six historical Python bookkeeping-only snapshot IDs now map to classified combined owners. The final report has zero newly unclassified IDs and zero unmapped removals. Both watcher owners retain their exact historical production-symbol sets of 198 and 191. The MCP owner has 257 linked production symbols, up from 130, with nine `via/mcp/server.py` links. Final raw capture has 108 `via/services/watch.py` arcs per watcher and 136 `via/mcp/server.py` arcs for the combined MCP owner. All six watcher shutdown anchors and seven MCP handler anchors are present under their exact `|run` IDs. The independent MCP schema comparator has zero server arcs and links. [287-ID ledger](../../coverage/test-cleanup-2026-12-21/final-normal-run/historical-unclassified-reconciliation.tsv) · [Child-context proof](../../coverage/test-cleanup-2026-12-21/final-normal-run/child-contexts.txt)

| Normal report check | Historical archive | Final clean run |
| --- | ---: | ---: |
| Python tests | 3,046 | 3,071 |
| JavaScript tests | 226 | 235 |
| Flagged rows | 145 | 149 |
| `slow-low` rows | 36 | 32 |
| Recorded `slow-low` time | 94.8 s | 91.0 s |
| Python covered production symbols | 1,019 / 1,118 | 1,031 / 1,127 |
| JavaScript covered production symbols | 108 / 110 | 116 / 118 |
| Python covered branch outcomes | 3,253 / 3,844 | 3,307 / 3,894 |

The final report retained the top nine archived `slow-low` checks for their existing scale and behavior guarantees. The parser boundary row moved from 3.2676 s and `slow-low` to 0.0066 s and `ok`, and the retained 40,000-IIFE companion moved into the top ten at 3.3926 s. The three archived explicit-root cases totaled 4.2278 s and map to the single 1.4275 s `slow-low` row. Separate matched controls measured 4.75 s before and 1.53 s after and retained the exact 4,868 production arc set for the focused selection. The historical report already identifies independent scale checks whose workloads remain warranted. Aggregate branch and symbol growth spans source additions between the archive and the final tree. [Ranked retention rationale](../morpheus/TEST_CLEANUP_ARCH.md#4-ranked-slow-and-low-triage) · [Slow-low ledger](../../coverage/test-cleanup-2026-12-21/final-normal-run/archived-slow-low-reconciliation.tsv) · [Changed IDs, flags and durations](../../coverage/test-cleanup-2026-12-21/final-normal-run/changed-test-mappings.tsv)

The successful run bundle contains paired HTML, raw coverage, native logs and result metadata, reconciliation scripts and ledgers. The first attempt and baseline archive remain intact. TQC-4.2 can use this evidence for its security review. [Final bundle](../../coverage/test-cleanup-2026-12-21/final-normal-run) · [First attempt](../../coverage/test-cleanup-2026-12-21/final-attempt-1)

## First normal capture

The initial normal `bobp make test-coverage` command ran from the project virtual environment with default `/tmp`. The native Python suite reported **3,070 passed, one skipped, and zero failures** in 210.78 s. The skipped ID is unchanged from the archive. Native Vitest reported **234 passed, one failed, and zero skips** across seven files in 16.37 s. `tests/js/report_spectrum.test.js::keeps twenty bins for large reports and distinguishes missing duration from known zero` took 5.892 s during capture and exceeded Vitest's default 5,000 ms timeout. The wrapper generated a 3,306-row report and returned zero because it preserves and analyzes failed test rows. That attempt did not satisfy the QA gate.

The native log, HTML, Python coverage and test metadata, Vitest JSON, and reproducible reconciliation and child-context checks are preserved under `coverage/test-cleanup-2026-12-21/final-attempt-1/`. The baseline archive retained SHA-256 `76e5a279484fcc2ac3f33c5d0a4a2f74262cbc3434817f30d58663199d88e7a2`. The exact 287-ID inventory in [REPORT_UNCLASSIFIED_287.md](REPORT_UNCLASSIFIED_287.md) still targets that archive.

### Archive reconciliation from the first attempt

The 287-row ledger is `historical-unclassified-reconciliation.tsv`. It has 279 unchanged bookkeeping-only IDs, the same skip and raw-text JavaScript check, and six old snapshot reader rows mapped to active child owners. Two are from the pre-sprint CLI watcher merge, one is from Sprint 6 watcher shutdown and three are from the MCP snapshot merge. The attempt has one additional unclassified row for the Vitest timeout. There are no unmapped removals. The current suite includes 33 Python and nine JavaScript additions beyond the mapped owners. The Python additions are the retained wide parser workload, 31 coverage-breadth cases and one real-file linking case for the new spectrum module. The nine JavaScript additions are the spectrum suite. These additions explain the total alongside the eight test removals from the grouped fixtures and pre-sprint watcher merge.

| Normal report check | Historical archive | First attempt |
| --- | ---: | ---: |
| Python report rows | 3,046 | 3,071 |
| JavaScript report rows | 226 | 235 |
| Python covered production symbols | 1,019 / 1,118 | 1,031 / 1,127 |
| JavaScript covered production symbols | 108 / 110 | 116 / 118 |
| Python covered branch outcomes | 3,253 / 3,844 | 3,307 / 3,894 |
| Python `slow-low` rows | 34 | 32 |
| JavaScript `slow-low` rows | 2 | 1 |

Report source scopes match. The older report predates changes that added nine Python and eight JavaScript production symbols. Three existing Python symbols moved from uncovered to covered, and none moved from covered to uncovered. The branch numerator rose by 54 while the tracked denominator grew by 50. These are report-wide changes across different revisions. Use paired focused data for attribution to the cleanup edits.

### Independently verified child attribution and affected coverage

- The pre-sprint CLI watcher and the combined Sprint 6 shutdown each have 108 raw `via/services/watch.py` arcs in their exact `|run` contexts. Both contain all six explicit signal, observer shutdown and stopped-output anchors and linked `WatchService.start`, `_handle_sigint` and `_shutdown` in the generated report. Their complete production-link sets equal the archived owning sets at 198 and 191, respectively. The matched Sprint 6 focused before/after owner maps are identical at 5,951 non-plugin production arcs across 84 files.
- The combined MCP scenario has 136 raw `via/mcp/server.py` arcs with all seven handler anchors and nine server symbol links. It has 257 production links in total, up from 130 for the old owning scenario, with no old production links lost. The unchanged schema comparator has zero MCP server arcs or links in this normal run. The matched forwarded MCP before/after owner maps are identical at 6,176 non-plugin production arcs across 87 files. The first-slice unforwarded control lacks server arcs and links.
- The grouped Vitest root capture has the same 31 distinct production symbol links as the union of the old cases. Its paired focus selection, which includes the independent hard-exclusion check, preserves the exact set of 4,868 non-plugin branch-arc entries. The first attempt records durations of 1.3770 s, 1.3318 s and 1.3287 s for the three archived `slow-low` cases and 1.6347 s for the new `slow-low` case. Matched focused root-group calls took 4.75 s before and 1.53 s after. The real automatic capture on the same fixture returns an empty set and thus rejects the explicit exact-three oracle. Explicit capture preserves all three distinct module assertions.
- The small parser-cap selection no longer executes six nested function-body scanning arcs reached by the old wide case. All six survive in the complete module-pattern and cost suites, which contain all 4,817 old focused production arcs. The original 40,000-IIFE shape now has an independent scale test. The full report timing ledger shows the old boundary row and retained scale cases separately.

The paired focused timings support savings for grouped Vitest capture and a faster isolated parser boundary check. The retained wide parser workload and shared one-launch watcher/MCP scenarios carry no whole-suite speedup claim. The exact archived `slow-low` list and before/after flags and durations are in `archived-slow-low-reconciliation.tsv`, `changed-test-mappings.tsv` and `flags-and-timings.tsv`.
