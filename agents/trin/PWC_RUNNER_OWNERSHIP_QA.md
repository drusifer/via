# PWC-2.1 runner ownership QA

**PASS.** Independently verified migration and importer behavior in scratch databases and audited the saved 422-test implementation run. PWC-2.2 security review is next.

## Actual v9 migration

SQLite backup copied the live v9 index to a temporary project. Compared full ordered projections of every preexisting column, including `rowid`, before migration, after initialization and after a fresh connection repeated initialization. All 3,306 test run rows, 32,378 symbol rows and 242,466 relationship rows were identical. The relationship set includes 174,658 `covered-by` edges. Both initializations returned schema v10 with one migration record and both runner indexes. Foreign-key checks were clean before and after.

The migration backfilled 3,071 pytest results and 3,071 pytest test symbols, plus 235 Vitest results and 234 Vitest test symbols. Production symbols retained null runner ownership. The live index was opened read-only and still reported schema v9 after the scratch checks. The focused v9 fixture adds TypeScript and unspecified-language backfill cases and checks the original symbol and edge IDs explicitly.

## Coexistence and rollback

In a separate scratch project, seeded a failing Playwright case and stale Vitest case in JavaScript, both linked to the same indexed function. The normal Vitest importer replaced the stale result, retained the exact Playwright symbol and relationship IDs and kept the failed Playwright outcome out of the Vitest report, efficiency and overlap. The two test-to-symbol associations were visible through the language reader, and source coverage counted the shared production function once. A follow-up Vitest import tried to claim the Playwright ID and returned an error. Complete persisted run, symbol and relationship rows matched the successful import's snapshot after rollback.

The final focused run passed **422 tests** in 29.68 s. The selection included same-language coexistence, legacy language readers and filters, schema and identity checks, and Python and JavaScript rollback after an injected write-step failure. The existing report golden passed under ordinary mode and remained byte-identical (SHA-256 `68b2a22882f210e3d076718ef9c22fc1550ca2c372958aef2912a10cdb7dd1b2`). QA reused the focused pytest evidence and executed only the independent scratch checks. [Saved focused log](../../coverage/playwright-coverage/neo-ownership/final.log)
