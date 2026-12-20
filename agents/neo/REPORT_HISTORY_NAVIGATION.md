# Historical comparison navigation

Author: Neo | Date: 2026-12-20

The report now lets a reader choose an older **Before** summary while **After**
always remains the latest run. A duration trend follows the existing language
filter, marks the selected baseline, and includes a native disclosure table of
dates, durations and source scopes. All data is embedded in the existing HTML.

`coverage_history.json` retains at most 20 lightweight aggregate summaries next
to the existing detailed current/previous pair. The existing fingerprint is
unchanged and still controls rotation/deduplication. New summaries are dated
when first recorded in UTC; migrated legacy summaries keep an unknown date.
Older summaries retain no test rows, scatter points, file rows or symbol keys.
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
latest; scatter and coverage regression alerts remain latest versus immediate
previous and are labeled accordingly.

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
