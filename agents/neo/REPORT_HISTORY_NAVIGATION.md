# Historical comparison navigation

Author: Neo | Date: 2026-12-20

The report now lets a reader choose an older **Before** summary while **After**
always remains the latest run. The one baseline picker above the duration/coverage
graph also controls its Before points, comparison metrics and the duration trend.
The trend follows the language filter, marks the selected baseline, and includes a
native disclosure table of dates, durations and source scopes. All data is embedded
in the existing HTML.

`coverage_history.json` retains at most 20 lightweight aggregate summaries next
to the existing detailed current/previous pair. The existing fingerprint is
unchanged and still controls rotation/deduplication. New summaries are dated
when first recorded in UTC; migrated legacy summaries keep an unknown date.
Older summaries retain no full test rows, file rows or symbol keys. They may retain
complete compact `[test_id, duration, covered_symbols, flag]` graph point arrays,
up to 10,000 points per run and 2 MiB in total; oldest arrays are omitted first.
Over-budget or malformed arrays are omitted whole, never plotted as a partial run.
Genuine detailed current/previous points seed existing matching summaries. The
writer drops optional point arrays before the existing 16 MiB file cap, preserving
all 20 summaries whenever the existing detailed pair plus metadata fits.
Malformed retained pairs are aligned with authoritative current/previous
aggregates without borrowing another run's date. Writes exceeding the existing
16 MiB read cap are declined so readable history is not replaced by an unreadable
file; a refused write leaves prior disk history intact.

The history payload is additive and omitted with fewer than two runs. Legacy
and history-disabled report shape stays unchanged. Historical language metrics
are unavailable when absent; coverage deltas require the same recorded language
and coverage kind. Test-count changes have neutral styling. Source-scope and
slow-threshold caveats remain visible. Per-file details are available only for
the aligned immediate previous comparison. Audit, KPIs and symbol lookup stay
latest; coverage regression alerts remain latest versus immediate previous.
The scatter graph uses the selected baseline and latest run, while its existing
Before/After buttons only change the displayed view. Selecting a baseline shows
Before immediately and keeps that view during language redraws; an unavailable
baseline explicitly shows latest instead of silently using another run. Valid
legacy immediate-previous points remain available through the authoritative
comparison fallback. Malformed partial detailed points are never exported there.

Agent Instructions now explain SUB as a subset/equal-set hint, distinguish
Python branch arcs from JavaScript covered symbols, and apply Merge Test Method
only after comparing fixture state/inputs, actions and assertions. Core triage,
fix and verification advice is language-neutral; concise pytest and Vitest
examples retain runner-specific detail. The existing Copy Instructions action
copies both sections.

Validation:

- Test-first red: 5 backend history tests and 4 UI history tests failed before
  their implementation.
- Scoped Python history/mixed/unified/HTML/golden checks: 119 passed. After
  validation-helper extraction, history/navigation checks: 45 passed.
  Final timestamp-validator/navigation check: 7 passed.
- JavaScript tests: 225 passed, including older-to-latest navigation and return,
  language/scope changes, missing/different-kind coverage, very large finite
  values, unchanged latest detailed views, legacy/no-history control state and
  copied SUB/runner guidance.
- Lint and Bandit passed with zero findings. JS SAST passed: 19 files, 66 warnings,
  zero errors, 2 existing inline suppressions (earlier baseline: 17 files/56
  warnings). Added report warnings are read-only bounded array/allow-listed
  metric and source-scope lookups; no suppressions were added.
- No browser, full Python suite, or dogfood run was started; user browser
  validation and final sprint gates remain with the conductor.

Shared-baseline fix (2026-12-20): source diagnosis confirmed that `initScatter`
captured `cmp.prev_scatter` once and the picker redrew only comparison summaries.
The modified existing tests failed first (2 JS, 4 backend), then passed after
dynamic point resolution, full-array retention and the shared controller update.
No unrelated tests were added. Current fix checks: scoped history/mixed/HTML/golden
Python 90 passed; final affected history/mixed rerun 45 passed; lint/Bandit passed;
JS SAST passed (19 files, 68 warnings, 0 errors, 2 existing suppressions; two new
warnings are bounded history-index reads, with no suppression added).
JS remains 225 passed, including legacy fallback, missing older graph
data, language filtering, aligned Before state and point-budget summary retention.
