# Sprint 29 F1 fix: false `error` rows in test_runs.json

Cause (Trin, confirmed): `monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {...})` is undone in fixture teardown, after pytest logs the test's `call` report. The plugin wrote that report into the replacement dict; the real dict kept only `setup` (status None) -> `pytest_sessionfinish` wrote `error` for 9 passing tests.

Fix (test-only, plugin untouched):
- `tests/plugin_state.py::swapped_test_runs(initial)`: body-scoped swap, restored in `finally` before the body returns.
- 3 files converted: test_pytest_plugin_safety (2), test_coverage_phase3_invariants (3), test_coverage_import_js_hardening (4 params). `_record(root, outcomes)` no longer takes monkeypatch.
- D6 guard kept and extended (`tests/conftest.py`): after yield, still checks identity + non-shrink; now also fails if this test's own entry in the real store has status None ("call report went to a replaced _TEST_RUNS"). Inert when the plugin is not loaded.
- New unit tests: guard fires on stranded None status (and passes on a recorded one); phase replay shows helper -> `pass`, monkeypatch pattern -> `error` (documents the false-row reproduction).

Evidence: `-p via.pytest_plugin` on the 3 files: 83 rows, all pass. `bobp make test`: 2780 passed, 1 skipped. lint/security clean. Real `bobp make test-coverage`: `.via/test_runs.json` 2781 rows = 2780 pass + 1 skip, 0 error; report 2987 tests (was 9 false failed).
