# Architecture Document — Test Cleanup

- **Status** — Draft for Smith Gate 2
- **Author** — Morpheus
- **Last updated** — 2026-12-21
- **Scope** — Tier 2 maintenance for [STORY-VIA-CLEANUP-1 and STORY-VIA-CLEANUP-2](../cypher/TEST_CLEANUP_USER_STORIES.md)

## 1. Executive summary and scope

Reduce avoidable test work and verify actual Python child-process attribution. The historical report from 02:21 UTC records 36 `slow-low` rows totaling 94.8 seconds and predates the merged watcher scenario. Use a fresh, scoped pre-change run for timing comparisons. Keep the historical report as the source of the ranked starting cases and the 287 unclassified rows.

## 2. System context and boundaries

| Component | Responsibility and evidence |
|---|---|
| `tests/subprocess/test_sprint7_uat.py` | Runs one real MCP child over stdio (`python -m via mcp serve … --no-web`). A shared fixture owns initialize, tool listing, two tool calls and stdin closure. The temporary project's earlier indexing executes in process under the root pytest shim. |
| Root `conftest.py` and coverage.py | Set the existing serialized coverage configuration's context to `<nodeid>\|run` on pytest setup. Coverage.py's subprocess patch starts collection in a Python child that receives that value. |
| MCP SDK stdio transport | Builds the child environment from its default allowlist and `StdioServerParameters.env`. The default list omits `COVERAGE_PROCESS_CONFIG`. |
| Coverage importer and report | Import executed source bodies and link the owning test to symbols. Breadth ignores `via/pytest_plugin.py` bookkeeping. The historical unclassified rows comprise 285 Python bookkeeping-only rows, one skipped Python row and the passing JavaScript Mermaid strict-configuration assertion with no symbol links. |

## 3. First phase

### MCP child-process coverage

In `mcp_session_snapshot` only, read `COVERAGE_PROCESS_CONFIG` at fixture execution and pass that one value through `StdioServerParameters.env` when present. Leave the SDK's default environment in effect otherwise. Keep the exact executable, stdio protocol, test requests, fixture lifecycle and test IDs during the first proof. In particular, `test_serve_handles_initialize` is the owning test only when it runs first in that shared fixture's group. Prove this with the fixture's actual collection order and the exact resulting context. Snapshot siblings can legitimately lack links to execution performed earlier by the fixture owner.

During verification of the changed scenario, use the same isolated coverage collection for negative and positive controls. Measure with and without the pass-through, then check the scenario with collection disabled. In `CoverageData`, compare exact branch arcs in `via/mcp/server.py` at `_build_mcp_app` and `_mcp_query_response` under the owner `<nodeid>|run`; pick executable handler lines unique to the child before comparing. Mere import lines or the in-process indexer's arcs do not establish child attribution. For the report proof, verify the owner's links to those functions after normal import. Keep the prior watcher proof intact and confirm the new run does not assign the child's arcs to snapshot-only siblings. If child data is absent after pass-through, inspect the coverage patch's child startup and how the SDK closes the process before changing any further seam.

From an activated `.venv`, use an isolated `COVERAGE_FILE` per capture with `bobp make test FILE=tests/subprocess/test_sprint7_uat.py 'ARGS=-q --cov-branch --cov-context=test --durations=0 -k "TestUAT73 or TestUAT74 or TestUAT75"'`. Preserve and restore existing `.coverage*` and `.via/test_runs.json` around focused runs because the Make target removes root coverage data and the pytest plugin writes metadata even when `COVERAGE_FILE` is isolated. The negative control uses the same selection and collection with the one-key forwarding absent. A no-coverage run uses `--no-cov` to check that the stdio scenario remains usable without coverage configuration. Keep the serialized config value out of logs and evidence files.

### Node-budget regression

Start in `tests/unit/test_javascript_parser_module_patterns.py`. Make the budget transition explicit in the sibling-IIFE check with a test-local `MAX_SCOPE_NODES` value of 12 and five sibling IIFEs. Each sibling statement plus body discovery consumes two units, leaving two body statements to emit. Verify exactly `f0` and `f1` and no parse error with the normal parser. The prior 40,000-IIFE assertion can also pass when the independent symbol cap is reached. A small budget lets the test distinguish which limit stopped discovery.

Preserve a production-scale workload for each existing scale shape unless the review verifies another check catches the same performance regression. Keep the 100,500-statement program test, which checks retention of ordinary declarations on both sides of the cap, and keep the dedicated width, declaration-body and large-argument checks in `tests/unit/test_js_scopes_cost.py`. If the old wide sibling workload still needs its own performance oracle, retain it as a scale check rather than claiming its cost as a routine-suite saving. The existing pinned-cap test continues to verify the production value of 100,000. With the small fixture, demonstrate that allowing more nodes admits the expected next siblings and that exhausting the budget at its normal boundary excludes them.

Use `bobp make test FILE=tests/unit/test_javascript_parser_module_patterns.py 'ARGS=-q --durations=0 -k "caps_are_pinned_constants or stop_at_the_node_budget_with_a_result or stops_adding_module_symbols_but_keeps_top_level_ones"'` for like-for-like timing. Record IDs before renaming any cases. Run the complete module-pattern and cost suites for the surviving scale oracles.

## 4. Ranked slow-and-low triage

Times are from the saved 02:21 UTC report. The first parser change above addresses the semantic budget boundary. The table includes the initial ten report cases and the next savings candidates.

| Recorded time | Test or group | Disposition and surviving oracle |
|---:|---|---|
| 12.6061s | `test_sprint27_phase2_cycle1_uat.py::TestCycle1RealIndexCrossCheck::test_intensity_pct_matches_real_covering_test_count` | Retain the real HTTP hierarchy fetch, real index and independent SQL count. Earlier phase timing placed about 12.79s in shared setup and 0.06s in this call. Its siblings reuse the same response. |
| 8.6433s | `test_coverage_import_js.py::test_a_100k_test_file_imports` | Retain 100k real records, successful import and committed SQL cardinality. The prior cleanup already changed the readback to `COUNT(*)`. |
| 7.1797s | `test_js_scopes_cost.py::test_iife_statements_with_a_thousand_arguments_each_are_linear` | Retain width, repetitions and independent bare-grammar timing bound for both parser and body-range paths. |
| 6.7906s | `test_javascript_parser_tsx.py::test_deep_nesting_does_not_raise_recursion_error[.jsx-50000]` | Retain deep JSX grammar case. |
| 6.7859s | `test_javascript_parser_tsx.py::test_deep_nesting_does_not_raise_recursion_error[.tsx-50000]` | Retain deep TSX grammar case. Each grammar may recover differently. Prior cleanup already confined deep source to stress cases. |
| 6.7649s | `test_javascript_parser_module_patterns.py::test_a_100k_statement_file_stops_adding_module_symbols_but_keeps_top_level_ones` | Retain production-scale program traversal, late module symbol exclusion and ordinary head/tail extraction. |
| 5.3978s | `test_js_scopes_cost.py::test_thousand_member_object_literals_repeated_are_linear` | Retain repeated wide objects and the bare-grammar cost bound. |
| 4.0418s | `test_js_scopes_cost.py::test_iife_statements_with_a_thousand_function_arguments_each_are_linear` | Retain function-argument shape. It uses a different traversal from bare identifier arguments. |
| 3.8112s | `test_js_scopes_cost.py::test_a_100k_statement_function_body_of_declarations_is_linear` | Retain concrete declaration work at 100k scale and the two real entry points. |
| 3.2676s | `test_javascript_parser_module_patterns.py::test_many_sibling_iifes_stop_at_the_node_budget_with_a_result` | Apply first-phase budget isolation with the scale disposition above. |
| 3.1579s + 1.8881s | `test_js_source_roots.py` and `test_coverage_run_pipeline.py`, each `test_index_query_is_bounded_and_flags_truncation` | Test-local small row limits can preserve real SQLite and count exactly how many paths were consumed. Neither current test proves the query stopped at exactly the limit. Preserve the production-scale performance oracle until an equivalent check is established. |
| 1.5214s + 1.3782s + 1.3282s | `test_js_capture.py::test_explicit_root_overrides_the_excluded_directory_rule[coverage,dist,build]` | Candidate for a second slice. One real Vitest fixture can load all three modules through relative imports, then run once in auto mode and once with all three explicit roots. Assert the exact empty auto set and exact three explicit captured files. Retain the separate hard `node_modules` rule. |

## 5. Watcher follow-up

The retained focused proof for `tests/subprocess/test_cli_watch.py` shows 6,014 production arc entries across 82 files after its same-action merge. The next candidate in `tests/subprocess/test_sprint6_uat.py` is the dedicated `TestUAT65_GracefulShutdown` snapshot pair. One real launch, readiness wait and SIGINT can own its exit-code and stopped-message assertions. Establish the old fixture owner's context and the expected shutdown arcs before merging. Keep separate startup, modify, create, delete, ignore/exclude, and syntax-error scenarios. They probe distinct behavior even if a long-lived shared process reports their arcs under its launch context.

### MCP completed-snapshot follow-up

After TQC-2 passes, consolidate only the four `TestUAT73_McpServeStarts` and `TestUAT74_McpToolsCall` checks in `tests/subprocess/test_sprint7_uat.py` into one named scenario. [Trin's archived-report audit](../trin/REPORT_UNCLASSIFIED_287.md#child-context-evidence) identified three bookkeeping-only snapshot readers. The fixture owner already had 130 production links from setup. In the matched [negative control](../../coverage/test-cleanup-2026-12-21/neo-controls/mcp-before.coverage), `via/mcp/server.py` had zero arcs. The [positive control](../../coverage/test-cleanup-2026-12-21/neo-controls/mcp-after.coverage) has 136 raw arcs for that file, all under `tests/subprocess/test_sprint7_uat.py::TestUAT73_McpServeStarts::test_serve_handles_initialize|run`, with none under the snapshot readers.

Keep one module-scoped SDK session for the combined scenario and the separate `TestUAT75_SchemaMatchesToolsList` comparator. Keep the existing executable, environment rule, initialization, tool list, matching query, empty query and stdin-close lifecycle. The combined scenario must still assert server name `via`, context exit after stdin closure, a response containing `MyClass`, and an empty decoded `result` list. The existing SDK exit check observes successful context exit. Preserve that guarantee and describe it accurately in the evidence. Verify the schema comparator still runs independently when selected on its own.

Run the §3 focused MCP selection before and after with the same coverage settings. Map the four original IDs to the combined scenario and record the unchanged schema comparator ID. Confirm the same child handler arcs and imported symbols belong to the combined owner when the normal collection orders it first, with one SDK session for the group. Verify no-coverage execution also passes. Reconcile the three disappearing unclassified rows as removed snapshot checks whose assertions survive in the combined scenario. Attribute no additional execution or speedup to consolidation without measurement.

## 6. Resilience, interfaces and build impact

The test-only change forwards one key to a known local child using the existing SDK option. Avoid inheriting the entire environment and avoid changing coverage process settings globally. Compare raw arcs and focused timings under the same configuration before using a full `bobp make test-coverage` run to report changed rows, flags, skipped states and production links. Record unexplained attribution separately from verified causes. No runtime, dependency, Make target, schema or report setting changes are needed. Tank Phase 0 is unnecessary.

## 7. Design decisions

Use the current child transport and coverage collector. Replacing subprocesses with in-process calls would change the MCP and watcher contracts. Assigning links to all shared-fixture tests would duplicate evidence. Keep configuration forwarding local to the child fixture and preserve test production-scale checks where input scale is part of their guarantee. Record these maintenance decisions here because there is no production architecture change requiring a standalone ADR.
