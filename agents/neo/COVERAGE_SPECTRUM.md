# Continuous coverage breadth spectrum

Author: Neo | Date: 2026-12-20

The delivered scope follows the user's continuous-ranking clarification. The
uncommitted three-tier prototype was replaced; no bucket classification or
pyramid/hourglass/inverted quality grades are shipped.

`ViaReport.buildCoverageSpectrum(DATA)` is a reusable pure helper. It derives
unique same-language production-symbol/file links from the already embedded
symbol index, includes uncovered symbols in the full language denominator, and
excludes the exact known VIA instrumentation path `via/pytest_plugin.py`.
Duplicate rows/indices, fractional/out-of-range/cross-language indices and invalid
test identifiers do not create ranked evidence. Input payloads are not mutated.

For each measured language, eligible passing tests with production evidence are
sorted by `100 * sqrt(symbolFraction * fileFraction)`, then lexicographically by
test ID. This is local coverage breadth, not test type, quality, or a cross-scope
comparison. The helper is computed once per page; interaction reuses its cached
rank. Edge processing is linear, followed by deterministic sorting.

Coverage and Time retain the exact same narrow-to-broad x order. Native range
inspection reaches every ranked test and shows its full ID, score, actual
symbol/file counts and recorded per-test duration. The graph uses at most 800
vertices, retaining bucket endpoints and minima/maxima (including Time spikes),
plus one selected marker. Missing durations are gaps, not zeros; isolated valid
durations remain visible through short round-capped strokes. SVG clicks account
for aspect-ratio letterboxing; non-finite ranks are rejected. No giant test-row
DOM or chart dependency is introduced.

Unclassified tests are not assigned zero breadth. Each language shows a bounded
sample of up to five IDs with factual reasons: bookkeeping-only links, no links,
skipped/failed/non-passing outcome, invalid ID or no current language measurement.
Samples cover reasons first, then diverse heavily represented test files; files
are used only for sampling, never inferred test types. The UI explicitly notes
that app/subprocess tests can lack captured coverage and unclassified does not
mean unit-level. Stale/unmeasured panels retain their sample but no ranking.
When capture scope is absent, stored-result scope/freshness is labeled unverified.
Playwright/browser E2E is explicitly outside this measurement.

Only `report.js` and its HTML/CSS plus focused JS tests changed; Python payload,
schema, capture, checked-in baseline and report-generation behavior are untouched.
Root owns specs, task board, changelog and the saved-data preview.

Validation: final JS232 passed, focused report HTML/golden45 passed, lint-fast
passed. JS SAST: 20 files, 77 warnings, 0 errors, 2 existing inline suppressions;
Root's final rerun matched that result. Tests cover stable score/rank/denominator,
dedup and malformed indices/IDs, unknown reasons and stale state, language/mode
controls, full inspection with bounded sampled plot/time spikes, isolated Time
points and unverified provenance. No full suite, dogfood or browser run by Neo.
Trin and Morpheus completed read-only review; manual browser acceptance remains
with the user/conductor.
