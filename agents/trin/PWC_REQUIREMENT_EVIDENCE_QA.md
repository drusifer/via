# PWC-8.1 requirement assertion evidence QA

**PASS.** Verified the final managed pytest provenance guard, the genuine managed browser assertions and the typed requirement report. PWC-8.2 security review is next.

## Reviewed requirements

The report has four distinct requirements backed by five reviewed assertion sites. A genuine managed Chromium run in an isolated scratch index published all 35 passing outcomes and attested the three mapped browser sites. The report showed three Verified and one Not run. Both focus-ring mappings appeared under one requirement, and the static mapping remained Not run in that browser-only run. [Native requirements report](../../coverage/playwright-coverage/trin-evidence/native-requirements.html) · [Exact site evidence](../../coverage/playwright-coverage/trin-evidence/native-verification.json)

| Requirement | Reviewed source |
| --- | --- |
| Query markup declares the Run control | `tests/unit/test_web_template.py:45` |
| Clicking Run renders a matching query result | `tests/e2e/app.spec.js:72` |
| Report language filter works by keyboard | `tests/e2e/report.spec.js:56` |
| Report filter focus ring stays inside the control | `tests/unit/test_coverage_report_html.py:325` and `tests/e2e/report.spec.js:48` |

The final guard also passed an independent managed pytest scratch check with two focused copies of the reviewed static assertions. The child emitted complete default-scope provenance that matched its launch. The static Query and static focus requirements both verified. The copied assertion fixtures used the actual template files. This scratch check had no measured VIA source coverage and left the original checkout coverage intact.

## Attestation and retention

The final 171-test log includes real managed pytest child coverage, a filtered child, a wrong-invocation control and standalone import of metadata that claims proof. Standalone, filtered and wrong-invocation cases retain ordinary outcomes without attesting an assertion. Positive proof requires the current managed launch, complete scope and matching source and target revisions. The tests also cover raw browser result replay without evidence, replay after target or test revision changes, missing tests, expected failures, failed whole-test outcomes with an unverified assertion result, flaky passing retries, and partial freshness. The refresh and reindex checks preserve the durable test association, unrelated typed edges and stable test identity. Replaying the same durable proof does not duplicate it. [Final guard log](../../coverage/playwright-coverage/neo-evidence/pytest-trust/core-final-python.log)

The existing UI suite passed 237 tests and applies to the unchanged report frontend. The earlier broader Python selection passed 596 calls and reported one plugin-state teardown error. The implementation corrected that guard interaction, and both the focused 71-test run and final 171-test run include the corrected case. No replacement broader run was needed for this focused gate. [UI log](../../coverage/playwright-coverage/neo-evidence/final-js.log) · [Focused report and import log](../../coverage/playwright-coverage/neo-evidence/final-python.log)
