# Test Cleanup Phase 1 engineering evidence

The paired controls used the repository `.venv` and `bobp make test`. Raw coverage databases and individual pytest logs are under `coverage/test-cleanup-2026-12-21/neo-controls/`. Timings below are pytest measurements from a single contemporary pair of runs.

## TQC-1.1 Parser budget and scale

The original `test_many_sibling_iifes_stop_at_the_node_budget_with_a_result` ID now verifies the exact node boundary. Five IIFEs with empty named function bodies emit `f0` and `f1` with a budget of 12, and add exactly `f2` at 13. Both parses succeed. Empty named bodies isolate the budget for visiting sibling statements because walking a `return` inside a named function would consume an additional node.

The original 40,000-sibling source and timing bound survive in `test_wide_sibling_iife_traversal_stays_bounded`. Neither the 100,500-statement test nor the repeated wide-argument cases puts tens of thousands of sibling IIFE bodies on the queue. The production cap pin, the 100,500-statement head/tail assertions and the dedicated parser cost cases remain in place.

The same three-case focused selection passed before and after. The replaced semantic check took 3.25 seconds before and under 0.005 seconds after. The separate 100,500-statement case took 6.90 and 7.00 seconds. The complete module-pattern and parser cost suites passed all 103 tests in 36.46 seconds, including 3.28 seconds for the retained 40,000-sibling case. Retaining that case means the smaller boundary check does not represent a routine-suite time saving.

## TQC-1.2 Real MCP child attribution

All five selected tests passed in the negative, positive and coverage-disabled controls. The positive control forwards `COVERAGE_PROCESS_CONFIG` from the module fixture to the existing SDK transport.

The owner context was `tests/subprocess/test_sprint7_uat.py::TestUAT73_McpServeStarts::test_serve_handles_initialize|run`. It recorded 0 arcs in `via/mcp/server.py` before, and 136 after. The snapshot-only sibling `tests/subprocess/test_sprint7_uat.py::TestUAT73_McpServeStarts::test_serve_exits_cleanly_on_stdin_eof|run` recorded zero before and after. Queries used anchored, regex-escaped exact context IDs in `CoverageData`.

The owner's positive capture included the following executable markers. All seven were absent from the negative and sibling captures.

| Code | Coverage.py arcs |
|---|---|
| `_build_mcp_app` and its registered `via_query` handler | `(156, 157)`, `(159, 160)`, `(161, -159)`, `(169, 186)` |
| `_mcp_query_response` | `(128, 129)`, `(129, 130)`, `(130, -125)` |

Normal importer link verification is part of the independent QA gate.

## TQC-1.3 Grouped real Vitest capture

The three `tests/unit/test_js_capture.py::test_explicit_root_overrides_the_excluded_directory_rule[build]`, `[dist]` and `[coverage]` cases map to `tests/unit/test_js_capture.py::test_explicit_roots_override_the_excluded_directory_rule`. One test in one fixture project calls all three independently imported modules. Automatic capture returns an empty file set. Explicit capture returns exactly `src/build/z.js`, `src/dist/z.js` and `src/coverage/z.js`. The hard `node_modules` check has the same ID and runs independently.

The focused selection passed 4 tests before and 2 after. The three explicit-root calls totaled 4.75 seconds before and the grouped call took 1.53 seconds after, saving 3.22 seconds in this measurement. The hard-exclusion call took 0.85 and 0.81 seconds respectively. Pytest session times were 7.16 and 4.00 seconds.
