# Sprint 30 JS follow-up documentation

Author: Oracle. Date: 2026-12-17. Scope: record existing decisions and current behavior; no production, gate or build changes.

## Recorded

- `docs/DECISIONS.md`: ADR-30-1 (shared bounded module-pattern extraction, identity claims, parser-version refresh) and ADR-30-2 (shared auto exclusions and report roots). Each has status/date, drivers, alternatives from the plan, outcome, costs and source links.
- `docs/specs/test_coverage.md`: supported JS symbols and limitations, agent/harness/output exclusions, explicit-root overrides, include-derived root narrowing, report counts and automatic index refresh.
- `README.md`: concise entry points for JS scope and module patterns; ADR index updated.

## Evidence and boundaries

Facts checked against `via/parsers/_js_scopes.py`, `javascript_parser.py`, `via/commands/js_body_ranges.py`, `source_roots.py`, `coverage_unified.py`, `coverage_report.py`, `test_languages.py`, and `via/services/indexing.py`; relevant regression-test paths exist. Decisions trace to Morpheus's plan, Neo's fix-round-2 report and Switch's re-gate. Latest established dogfood evidence remains Trin's pre-restructuring run with 20 real overlap flags; no claim that the <=2 target passed.

P30-5 is documented as current narrowing, not silently decided: Vitest/tsconfig roots are not explicit report overrides. P30-8 (failed file can stay stale after stamp advances), P30-9 (deeply nested planted metadata can raise), and P30-10 (textual source guard limitations) remain deferred Info follow-ups. Optional no-extractable-symbol note is not implemented. Python behavior and overlap thresholds are unchanged.

## Validation

- `git diff --check`: passed for the documentation changes.
- Source, regression-test path and relative-link review completed; no rubric blocks copied into live docs.
- No tests/builds run: this task changes Markdown only; final implementation checks belong to Trin/Tank.
- `rubric DECISION ADR-30-1: WHY=PASS OPTS=PASS CONS=PASS STATE=PASS`.
- `rubric DECISION ADR-30-2: WHY=PASS OPTS=PASS CONS=PASS STATE=PASS`.
- Scoped Grooming Gate: ACCURACY=PASS USABILITY=PASS CONSISTENCY=PASS SYNC=N/A (no packaged mirrors changed).

Chat archive is deferred until the final follow-up launch. `CHANGELOG.md` and backlog disposition belong to Cypher; `task.md` belongs to Mouse. Do not reopen the rotated-key or rejected wheel-equality work.
