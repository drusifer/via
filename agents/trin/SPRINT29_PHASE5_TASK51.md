# Sprint 29 Phase 5, Task 5.1 (Trin): smell parity list and fixture corpus

Deliverable: `tests/fixtures/js_smells/README.md` (parity table, counting and detection rules, exact fixture list, C26 plan, 5.2 test list, 5.3 notes, open decisions) + `manifest.json` oracle.
Also created (fixtures first, no analyzer code): 33 fixtures (11 bases x js/ts/tsx), 3 extras, `tests/js_smell_corpus.py` (loader, `sweep_copy`, `build_deep`), `tests/unit/test_js_smell_corpus.py`.

Evidence: `bobp make test FILE=tests/unit/test_js_smell_corpus.py` -> 133 passed (every variant parses clean with its own grammar; plain-JS fixtures valid under .ts/.tsx; all six 10,000-deep shapes parse without error; manifest well formed; every smell code flagged at least once). `bobp make lint-fast` green. Nothing committed.

Open decisions for Morpheus (README section 8): (1) mock-only included; (2) two new codes no-matcher, not-throw-only (need SMELL_META entries); (3) broad-raises narrowed to toThrow(Error); (4) shared_helpers = beforeAll/afterAll only; (5) conditional-only over non-literal loops (parity) vs narrower AC2 reading.
Predicted 5.3 true hits: 2 mock-only (coverage-view "fetches both endpoints...", dom runQuery POST), 1 not-throw-only (coverage-view efficiency table). The story's "109 tests" is stale: ~188 `it(` sites.
