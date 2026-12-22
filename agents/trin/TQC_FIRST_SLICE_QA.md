# TQC-2.1 first-slice QA

Focused evidence from `coverage/test-cleanup-2026-12-21/neo-controls/`. The historical 02:21 UTC report remains the reference for old report rows. Timings below use the paired current-checkout captures and are single-run measurements.

## MCP attribution

The negative, positive and no-coverage controls each passed the same five tests. The first captured `|run` context was `tests/subprocess/test_sprint7_uat.py::TestUAT73_McpServeStarts::test_serve_handles_initialize|run`. The other four were the EOF check, both tools-call snapshot checks and the schema check.

| Check | Without pass-through | With pass-through |
| --- | ---: | ---: |
| Exact owner `via/mcp/server.py` arcs | 0 | 136 |
| `_build_mcp_app` edge 156→157 and `_mcp_query_response` edge 129→130 | Both absent | Both present |
| Same server file arcs for the four other selected contexts | 0 | 0 |
| Normal importer `covered-by` edges from `via/mcp/server.py` | 0 | 9, all to the owner |
| Normal importer exact function links | Neither | Both to the owner |

I verified the raw branch arcs with direct reads of the coverage SQLite files across every selected context. I used SQLite backup to copy the root index into a separate `/tmp` project per capture, kept the indexed absolute paths and ran unchanged `via.commands.coverage.import_contexts` against each scratch project. The edge check joined `symbol_references` to both `symbols` endpoints using `reference_type = 'covered-by'`, with the exact absolute server path and function names as predicates. This also excluded any stale server links from the copied index. Paired pytest-plugin metadata was unavailable, so the proof stops at normal imported edges. The generated report check belongs to TQC-4.1.

The implementation changes only the existing test fixture's `StdioServerParameters.env`. It forwards the active coverage key when present, leaves SDK defaults in place and preserves real stdio, the same requests, one child session and EOF handling. The no-coverage control confirms the same suite works when collection is disabled.

## Grouped JavaScript capture

The three original `test_explicit_root_overrides_the_excluded_directory_rule` variants `[build]`, `[dist]` and `[coverage]` map to `test_explicit_roots_override_the_excluded_directory_rule`. All three modules are executed in the same real project and return distinct values checked by Vitest. The Python assertions require an exact empty auto-mode file set and exactly `src/build/z.js`, `src/dist/z.js` and `src/coverage/z.js` in explicit mode. The independent `node_modules` hard-exclusion case retained its test ID and assertions. The group now makes two calls to real capture, down from six across the original three variants.

The comparable focused logs show four passed before and two after. The three original root calls totaled 4.75 s compared with 1.53 s for the grouped call. The separate hard-exclusion call was 0.85 s before and 0.81 s after. Focused pytest elapsed time was 7.16 s before and 4.00 s after.

## Parser node budget

`test_many_sibling_iifes_stop_at_the_node_budget_with_a_result` retained its ID. Five empty sibling declarations isolate node spending from nested scanning and the symbol limit. A budget of 12 must yield exactly `f0` and `f1`. Increasing it to 13 must add exactly `f2`. Both parses must remain error-free. Retaining the production 100,000 budget pin, the unchanged 100,500-statement program and the new `test_wide_sibling_iife_traversal_stays_bounded` companion preserves the old scale shapes. The companion runs the original 40,000-IIFE source with the same output bounds and 10-second guard. The existing cost suite remains unchanged.

The comparable focused selection passed all three tests before and after. The focused pytest run went from 11.78 s to 8.82 s. The small boundary check took less than 0.005 s after versus 3.25 s for the previously selected wide case. The combined module-pattern and cost suites independently passed 103 tests in 36.46 s, including a second pass of the small boundary and the original wide workload at 3.28 s. The wide workload still runs in the full module suite, so the focused difference does not imply that saving for the full suite.

## Verdict

TQC-2.1 passes. The recorded test runs and independent scratch importer checks satisfy the focused gate. No fresh test run was needed in QA. Next gate is TQC-2.2 security review. Full-report verification and reconciliation remain part of TQC-4.1.
