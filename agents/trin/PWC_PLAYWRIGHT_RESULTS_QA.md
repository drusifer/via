# PWC-4.1 Playwright result import QA

**PASS.** The genuine Chromium capture produced 35 passing logical cases, and the initialized scratch index accepted all 35 from the original JSON. Switch has the next gate, PWC-4.2.

## Genuine capture and import

Ran `bobp make test-e2e E2E_ARGS=--reporter=json` in the existing project virtual environment with `VIA_PYTHON` set to its Python and `PLAYWRIGHT_JSON_OUTPUT_FILE` set to the ignored artifact path. Playwright exited zero with 35 passed in 32.0 s. The native JSON contained 35 expected outcomes, zero unexpected, skipped or flaky cases, and zero runner errors. The suite split was 22 app, six coverage view and seven standalone report cases. [Native log](../../coverage/playwright-coverage/trin-results/chromium-native.log) · [Original reporter JSON](../../coverage/playwright-coverage/trin-results/chromium-native.json)

Opened a SQLite backup in a temporary directory with `DatabaseStore.index_root` pointing at the actual captured checkout. After initializing the backup to schema v11, imported the unmodified report using `scope='complete'`. Independently joined each normalized row to its native project, repository-relative path, full title and repeat identity. All 35 exact hashed IDs, outcomes, attempts, timestamps and durations matched. Every case reported one passed attempt. Their durations sum to 45.398 s. The elapsed time of 31.953 s reflects parallel workers. The stored event records a complete published capture, 35 cases and digest `33e2d1d11077e28a520a1b2ab723b9f435a0851791ba1aada2033da141440ce4`. [Verification data](../../coverage/playwright-coverage/trin-results/verification.json) · [Normalized rows](../../coverage/playwright-coverage/trin-results/normalized-results.json)

## Preservation and negative cases

- Before and after imports, compared all original non-Playwright result rows, symbols and relationships by identity and value. All 3,306 original results, 32,378 original symbols and 242,466 original relationships matched. The live index was opened read-only and remained v9.
- Reimporting the same native file retained all Playwright result and symbol IDs and the same normalized digest. In the scratch copy it retained a seeded `asserted-by` link with identical endpoints and row ID, while clearing a seeded Playwright `covered-by` link. The final `foreign_key_check` returned no violations.
- Reviewed the final 113-test run, including all 11 `test_playwright_results.py` tests. These cover admission of complete failed outcomes, expected failures, flaky retries and duration aggregation, repeat ambiguity and authoritative repeat IDs, unsafe/rejected artifacts and unavailable browsers, partial observation and publication isolation, typed edge retention, and rollback after writes. The legacy report golden also passed. The unchanged focused selection was reused. [Focused log](../../coverage/playwright-coverage/neo-results/final-prune.log)
