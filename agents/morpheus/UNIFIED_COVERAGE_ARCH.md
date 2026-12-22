# Unified coverage architecture

**Status** — Proposed implementation contract for the Playwright and DOM coverage correction  
**Author** — Morpheus

## 1. Decision and scope

VIA will show one Coverage section in its existing HTML report. The default measurement is execution coverage over indexed production symbols. The same section measures asserted DOM elements and verified requirements when the reader selects that target kind. Each view derives its denominator from its eligible source inventory, including targets with no observations. Test outcomes and durations remain in the existing shared test table.

The report currently computes Python statement and branch totals, JavaScript symbol totals, language-specific overlap and separate assertion panels. Indexed `covered-by` links already give pytest, Vitest and managed Chromium a common execution unit. Adopt that unit for default code metrics and retain Python-native statement, branch and arc diagnostics as labeled detail. Preserve the different meanings of running code, asserting an element and verifying a requirement.

## 2. Components and data flow

| Component | Responsibility |
|---|---|
| Runner importers and source index | Preserve native test identities, outcomes, runner ownership, capture scope, indexed occurrences and source revision checks. |
| Evidence readers | Read eligible indexed production symbols and ordinary `covered-by` links, indexed DOM documents and element assertions, and reviewed requirements and their typed evidence. Keep the existing proof, revision and matching rules at this boundary. |
| Coverage projection | Resolve selection, join targets to qualifying observations by identity, deduplicate targets and associations, and derive counts, per-test coverage sets and evidence details. |
| Report and history | Serialize the projection, render the shared filters and drill-down, and compare compatible measurements over time. |

Reuse the existing index, `test_runs`, `symbol_references`, `test_evidence`, DOM inventory and reviewed requirement definitions. No storage rewrite is needed. `coverage_unified.py` assembles the new projection. Existing analyzers supply native diagnostics and static test information. Consolidate the shared symbol inventory and per-test link reads currently split across `coverage_report.py`, `coverage_unified.py`, `test_languages.py` and `coverage_breadth.py`. Move coverage arithmetic into the shared backend projection. Frontend rendering may apply filters to the same projected identities and associations using one shared aggregation path for any interactive slice.

## 3. Projection contract

| Record | Contract |
|---|---|
| Target | Kind, typed identity, source scope, path and location where applicable, and display label. Use existing indexed symbol IDs within a snapshot. For history use a stable key that includes path, kind and qualified identity, with a source occurrence disambiguator where needed. Use the existing document occurrence key for DOM and reviewed key for requirements. |
| Test observation | Runner and stable test ID, native outcome and duration, capture status and applicable scope, target identity and evidence type. An association carries its existing provenance and freshness constraints. |
| Selection | Target kind and normalized source scope, plus runner and applicable source language, document or controls-only filter. Runner selects observations and attributable source scope. Source language groups targets. |
| Measurement | Covered and eligible counts, optional percentage, coverage availability, and links to the covered targets and contributing tests. Keep missing, stale, partial, measured zero and empty inventory distinguishable. |

For Symbols, a current admitted execution link covers a target. Failing tests can still record execution. Only eligible passing measured tests enter the overlap peer pool and breadth ranking. For Elements, credit a current passing assertion tied to an exact eligible occurrence. An interaction, presence, stale result or ambiguous mapping can remain visible as evidence. For Requirements, preserve the reviewed verification policy, including the current failure precedence. Use requirement verification for this numerator.

Apply source scope before counting targets or computing quality metrics. The default Symbols scope combines eligible Python and JS source scopes and counts distinct indexed targets once across runner links. Selecting Playwright for Symbols restricts the measurement to the verified pilot asset. If a selected scope is broader than its current measurements, expose the measured portion and mark the rest unavailable. Show which scopes contribute to the rate. For DOM and Requirements, keep the selected authored inventory when a runner is selected and use current evidence from that runner for credit. A complete applicable capture with zero credit yields zero. A missing or unavailable capture, or a missing inventory, yields unavailable. An available inventory with no eligible rows yields empty. Keep partial and stale observations inspectable with their status.

## 4. Shared symbol metrics

For each measured case derive one set of admitted production symbol IDs inside the selected eligible inventory. Keep the current bookkeeping exclusions at the shared source policy boundary. Derive all default code metrics from those sets:

- **Coverage** is the size of the union divided by the eligible measured inventory size. Drill-down and uncovered targets use the same IDs.
- **Efficiency** is distinct covered symbols per recorded second. An unavailable or nonpositive duration yields unavailable. Unique contributions use distinct associations within the selected comparable cohort.
- **Breadth** is the geometric mean of the covered-symbol share and the covered-file share. Retain the existing 20 bands and duration accounting. Rank passing measured cases with coverage; keep a measured-zero case visible in the test table.
- **Overlap** is the fraction of the candidate's covered symbols also covered by an eligible faster passing peer. Preserve full containment, the existing faster-peer tie-break, and the chosen slow threshold policy. Compare only cases evaluated over an equivalent eligible symbol inventory. A shared, explicitly selected source scope can make different runners comparable. Preserve the current flag vocabulary and document changes caused by moving Python's default overlap from arcs to symbols.

Compute metrics from the eligible scope and runner capabilities. In particular, a result-only Chromium case cannot become a zero-coverage case or a peer, and comparing the app-only Chromium pilot to full-suite Vitest requires a common source slice. Use the stored runner threshold policy for slow flags and disclose it where the report labels a result slow.

## 5. Report and compatibility

Render one Coverage section with a target selector (**Symbols**, **DOM elements**, **Requirements**), the report's shared Runner filter and relevant source controls. Default to Symbols and all available runners. Keep one summary, one target list and a drill-down to the same test rows. DOM controls-only applies to the selected inventory. Display covered and eligible counts and the scope together. Store and restore filter selections using the existing report conventions. Keep the existing report command, query routes, saved HTML and test table functional.

Add a versioned projection to the current payload and retain legacy fields as a compatibility projection during the transition. The new browser view consumes one canonical measurement per selected target kind. Older payloads and pinned histories stay readable through compatibility paths. Record new history under metric kind, definition version, normalized source scope and runner/capture selection. Compare like-for-like points only. Different scopes or policies show a comparison-unavailable reason. Ordinary source edits can still be compared within a compatible scope and policy, with added and removed targets distinguished from coverage changes. Historical mixed percentages remain labeled with their original units.

### Shared filters across report sections

Build one selection from the active kind, runner, source language, path or document, and controls-only choice. Derive the current view once per selection. Use its target inventory, evidence and test cohort throughout the report. Sorting, test search, flag chips and drill-down selection narrow displayed rows. They leave coverage denominators and baseline scope intact. Runner outcome totals and suite duration use the selected native outcome cohort, including result-only cases. Coverage-dependent statistics use its eligible measured subset. Show those cohort boundaries when the counts differ.

| Report section | From the shared selection |
|---|---|
| **Coverage and risky gaps** | Covered and eligible targets, qualifying evidence and uncovered list use the selected kind. Native module diagnostics stay labeled and honor applicable source filters. |
| **Pyramid / coverage breadth histogram** | Use the same symbol and file inventories, eligible passing tests and fixed five-point bands for Tests and Time. Tests and Time also share the selected historical scope and compatible baseline. Keep missing duration counts explicit. |
| **Duration vs. Symbols Covered** | Use the same measured symbol sets, efficiency counts, durations, flags and comparison cohort as the audit. Result-only cases have no point. A click locates that test in the latest shared audit table. |
| **Ranked Test Quality Audit and per-file rollup** | Derive flags, peer, unique contribution, efficiency, covered-symbol count and flag chips from the same sets and threshold policy. Sum native test durations for selected file rows, with coverage columns restricted to applicable measurements. Show missing coverage as unavailable. |
| **KPIs, runner summary, freshness and footer** | Use selected cohort outcomes, current measurement availability and threshold policy. Identify when a statistic uses the smaller measured subset. |
| **Before vs. After, trends and regression alerts** | Use one compatible baseline for the comparison table and both charts. Preserve the immediate previous comparison for regression alerts and retained file deltas, with its selection and label. A trend uses the same metric and scope key throughout. |
| **Target and test lookup** | Both directions use the shared target-to-test links. DOM and requirements reuse navigation to the same audit rows. |

The pyramid, Duration vs. Symbols and code-quality columns are symbol-specific. When Elements or Requirements is active, hide those graphs and identify code-dependent audit metrics as available under Symbols. Keep outcomes and matching assertion evidence navigable. Before vs. After can compare historical coverage for the active kind when compatible evidence exists. The report supplies an explicit history state otherwise.

### History compatibility and availability

Extend the existing bounded snapshot and baseline candidate format with an optional versioned measurement payload. Persist the canonical aggregate, source scope and runner selection for the default and supported named sections, plus the scatter points, breadth bins and per-file data needed by supported historical views under the existing retention limits. A snapshot may serve an interactive filter only if it stored that exact key or stores enough scoped data to reproduce the calculation. A missing rollup, chart series or drill-down is unavailable for that view even when a compatible headline count still exists. Preserve date, scope and pin behavior on load. The key includes target kind, normalized source scope, runner selection, coverage and threshold policy versions and the filters that change membership. Capture identity detects the next run independently of the comparison key. Reopening the same capture does not append a point. Ordinary file revisions within the same scope do not by themselves start a new metric series.

Accept older snapshots and pins unchanged and keep them selectable. Display their stored values under the recorded legacy units. Allow native result or duration comparisons only when legacy metadata proves the same unit and cohort. Legacy coverage, flags, pyramid and scatter cannot be assumed comparable to the new projection. Show an explicit reason next to Before and keep After visible; do not synthesize missing points, interpolate mixed-unit trend lines or silently replace a pin. Provide a compatible prior run when one was retained and make that choice visible. The first current snapshot under a new projection key starts that series. Preserve existing write and size guards and keep user-owned pin replacement explicit.

## 6. Trust, failure behavior and build impact

Keep bounded input validation, atomic runner publication and source freshness checks. Rejected or partial imports preserve the last complete publication and do not claim new current credit. An edited source or replaced symbol index retires the applicable Chromium measurement. The report keeps the native outcome and identifies unavailable evidence. Preserve text-safe rendering and the report's existing JSON escaping. The design uses the current Python, Vitest and Playwright tooling, with no new dependency or runtime.

## 7. Acceptance

1. Generate one HTML report from genuine pytest, Vitest and managed Chromium results. Confirm the default Symbols view, all three runners in the shared table, and one `runQuery` target with the Query case and three Vitest tests. Status Bar has no `runQuery` link. Existing ordinary queries agree with the report.
2. Independently derive covered symbols, eligible symbols, file breadth, efficiency, and overlap for a common fixture directly from indexed identities and edges. Verify deduplication across runners, comparable cross-runner peers, full containment and installed Python branch diagnostics. Check project scope and the Playwright-only app scope, with stale, partial, missing, empty and genuine zero controls.
3. Switch target kinds and filters in the rendered report. Verify the live Query DOM proof, controls-only counts and reviewed requirement drill-down. Compare DOM totals against the current indexed inventory after report-template changes. Confirm passive, stale and runtime-only evidence earns no credit and uncovered source targets remain visible.
4. Open a legacy report or pinned history and a newly generated history comparison. Verify older units retain their meaning, comparable new snapshots produce deltas, incompatible selections explain the lack of a comparison, and filtering preserves navigation to the same test rows.
5. On the same generated report select All runners, Vitest, Playwright, and a narrowed source. For each, reconcile Coverage counts, Pyramid Tests and Time bins, Duration vs. Symbols points, audit rows and flags, per-file rollups, lookup and KPIs against one independently counted fixture ledger. Select DOM and Requirements and confirm the code graphs do not present their values under the selected assertion scope. Exercise result-only, measured-zero and unavailable rows through these filters.
6. Save and reopen a new compatible baseline, then compare a changed capture. Use the same Before and After scope in both charts and the comparison table, with matching aggregate values and immediate-previous regression reporting. Exercise a differently scoped new baseline, an existing legacy pin, and a retained snapshot lacking scatter or per-file data. Each missing component explains its own availability, and After remains current. Verify a second rendering of the same capture does not create a duplicate history entry.
