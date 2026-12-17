# Task 6.1 legend copy (Neo)

- `via/data/report/template.html`: Copy A (step 1.5 Smelly Asserts) and Copy B (step 2.2 Harden smelly assertions) used verbatim from agents/cypher/SPRINT29_TASK61_LEGEND_COPY.md. `report.js` unchanged (labels already match).
- Tests added in `tests/unit/test_coverage_report_html.py`: new labels in both list items; every SMELL_META label appears as `<code>LABEL</code>` in the Agent Instructions card; block has no unsafe sink.
- Pre-change the 1.5 text used SWALLOWED ASSERT / CONDITIONAL ONLY; now SWALLOWED / LOOP/IF ONLY (badge labels).
- Checks: test-js 206 pass, report html tests 38 pass, e2e 35 pass, lint clean, scan-js 0 errors (59 warnings, no JS changed).
