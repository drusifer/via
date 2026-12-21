# Pinned report baseline

Author: Neo | Date: 2026-12-20

Normal `via coverage run` / `bobp make test-coverage` automatically reads optional
root `coverage-baseline.json`. Its contract is `{"version":1,"snapshot":{...}}`;
the snapshot uses the same validated summary fields as rolling history. A tiny
valid input is `{"version":1,"snapshot":{"recorded_at":null,"total_dur":1.2}}`.
Counts, per-language metrics, coverage kind/rate, source scopes and complete
compact graph points are optional; missing metrics are not invented.

The checked-in reference is read-only in normal and error paths. Unsupported,
malformed, unsafe or oversized references produce a clear rolling-history
fallback notice. An absent file retains normal behavior. Reference reads use
the existing bounded non-symlink JSON loader; optional points retain the current
whole-array 10,000-point / 2 MiB budget. No-history generation ignores the file
and preserves existing golden payloads.

The existing shared picker defaults to **Checked-in baseline**, including on
the first rolling capture. Its graph, metrics and trend reference use that
snapshot while After stays latest. Rolling runs retain their order and remain
selectable. The pinned duration appears as a separate trend reference line,
not a fabricated rolling run. Missing pinned graph points are explicitly
unavailable. Per-file details and coverage regression alerts remain tied to the
actual immediate previous run, never relabeled as pinned-reference details.

After HTML output succeeds, generation writes version 1 of the same validated
current summary to ignored `.via/coverage_baseline_candidate.json` through the
safe runtime writer at mode 0600. The private builder summary sink does not add
candidate internals to report payloads. Current points remain in the candidate
and rolling capture but are omitted from `coverage.baseline.current` to avoid
duplicating graph data already present in the latest report. No tracked file
is created or advanced automatically; promotion is an explicit copy and commit
by the user. No new Make target or manual report backup is required.

Explicit HTML output targeting the reference or runtime candidate is rejected
before report side effects, including resolved symlink and hardlink aliases.
Runtime history/candidate writers also refuse aliases of the pinned reference.
Failed HTML output leaves any previous candidate and checked-in reference intact.

Validation: test-first red (11 baseline cases), then scoped baseline/history/
unified/report/HTML/golden Python 143 passed. Final baseline-specific checks after
payload trimming: 15 passed. JS 226 passed, including pinned default, rolling
selection/return, graph selection, first-run and invalid-reference notice.
Lint/Bandit passed with zero findings. JS SAST passed: 19 files, 66 warnings,
0 errors, 2 existing inline suppressions; none added. No full suite, dogfood,
browser run or real report regeneration was started.

Root owns the actual checked-in seed and user docs (`30f4d57`); Neo's commit
contains only code, focused tests and persona notes/state.
