# Playwright coverage requirement evidence

Phase 7 adds one version 12 association for requirement and future element targets. It binds the runner and stable test ID to a typed target key and revision. It records the evidence kind, assertion site and source revision, capture and attempt, and observed outcome. Coverage import replaces a runner's `covered-by` edges and keeps unrelated relations and durable assertion evidence. Reindexing a target may replace its SQLite symbol row without deleting the evidence.

| Requirement | Reviewed source |
| --- | --- |
| Query markup declares the Run control | `tests/unit/test_web_template.py::TestHTMLTemplate::test_has_run_btn` checks `run-btn` in the template. |
| Clicking Run renders a matching query result | `tests/e2e/app.spec.js`, `Query Flow › glob query returns matching result card`, checks the result list after clicking Run. |
| The report language filter works by keyboard | `tests/e2e/report.spec.js`, `language filter in a real browser › is reachable by Tab and operable by Space and Enter, and the hash survives a reload`. |
| The focus ring stays inside the report filter button | The inside-ring CSS test in `tests/unit/test_coverage_report_html.py` and the geometry/contrast browser test in `tests/e2e/report.spec.js` support one requirement. |

The mapping resolves repository-relative test paths and structured titles at collection time. A managed run fingerprints the reviewed test sources and target files before execution. For pytest, the import checks that the plugin's default-scope result carries the current invocation token and the same prelaunch fingerprints. It also checks the files when admitting results. Standalone pytest and Playwright imports provide ordinary outcomes without assertion credit.

Pytest supplies a complete scope only after running its default collection scope without deselection and reaching a completed session. Playwright uses its validated complete capture. A passing expected-failure case, a partial or rejected run, and a passive presence or interaction observation do not verify an assertion. A failed whole test reports an unverified assertion outcome. A passing retry can verify a reviewed assertion and leaves a flaky label visible. The current authored test and target revisions are checked again while building the report.

The report counts each requirement once and links recorded evidence to its test row. It shows **Missing test**, **Not run**, **Failed** and **Verified** independently of the code-coverage metrics. File fingerprints are conservative, so editing a reviewed test file or a mapped target file can require a fresh run even when the assertion line is unchanged.
