# JS assertion-smell triage (Sprint 29, Task 5.3)

Every smell the analyzer reports on this repo's own `tests/js/*.test.js` must be listed here
(`tests/unit/test_js_smells_repo.py` enforces it, and also fails on stale rows). Disposition is
`accepted` (real weak assertion kept, reason given) or `fixed` (test strengthened; row removed).

| file | test id | smell | disposition | rationale |
|---|---|---|---|---|

No hits are currently accepted: the table above is empty on purpose.

## Resolved in Task 5.3 (history, not enforced)

First run over `tests/js/*.test.js` reported exactly three hits, all true positives (zero analyzer false
positives), each fixed by adding value assertions to the test:

- `coverage-view.test.js` "fetches both endpoints and renders both views" (`mock-only-asserts`): now also asserts the empty-state is shown and no rows render.
- `coverage-view.test.js` "efficiency table does not throw on non-numeric numeric fields" (`not-throw-only`): now asserts the id cell and that both non-numeric cells render as an em dash.
- `dom.test.js` "runQuery > calls /api/query with POST and JSON body" (`mock-only-asserts`): now asserts the body parses to an object, the result count text and the empty state.

Note for Cypher: story/task wording "109 tests" is stale; `tests/js/*.test.js` has about 188 `it(` sites (the live count is what the test uses).
