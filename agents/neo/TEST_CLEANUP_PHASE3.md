# Test Cleanup Phase 3 engineering evidence

All focused runs used the repository `.venv` and `bobp make test`. Branch controls used `--cov-branch --cov-context=test --durations=0` and an isolated `COVERAGE_FILE` for each capture. Logs, raw databases and newly captured metadata are in `coverage/test-cleanup-2026-12-21/neo-followup/`. The positive Phase 1 MCP baseline is `coverage/test-cleanup-2026-12-21/neo-controls/mcp-after.coverage`. The original root coverage and test metadata were restored and compared byte for byte before releasing the shared runner.

## TQC-3.1 Watcher SIGINT shutdown

The existing `_WatchSession` still starts one real watcher, waits for readiness and sends SIGINT. The combined test asserts exit status `0` and that output contains `stopped`, case-insensitively. Other live watcher actions retain their existing tests.

In `tests/subprocess/test_sprint6_uat.py::TestUAT65_GracefulShutdown`, both `test_sigint_exits_zero` and `test_sigint_prints_stopped_message` map to `test_sigint_prints_stopped_message_and_exits_zero`. The old exit-code test owned the process arcs. The old sibling recorded zero arcs in `via/services/watch.py`.

All 5,951 owner arc entries across 84 production files matched exactly between the old and new `|run` contexts. The full capture's 5,968 arc entries were also identical as sets across the 84 files. All 108 owner arcs in `via/services/watch.py` matched, including `(-160, 161)` and `(161, -160)` from the signal handler, `(121, 124)` from leaving the wait loop, `(171, 172)` and `(172, 173)` from stopping and joining the observer, and `(126, 127)` from the stopped log.

The focused run passed two tests before and one after. The old process setup took 0.52 seconds and the merged call took 0.48 seconds, with another 0.04 seconds in setup. Total pytest time was 2.05 seconds before and 2.36 seconds after. One process was already shared by the old cases.

## TQC-3.2 MCP stdio session

The module-scoped SDK fixture still starts one real child and performs initialize, tool listing, a matching query, an empty query and stdin shutdown. The combined test retains all four assertions.

The following IDs in `tests/subprocess/test_sprint7_uat.py` map to `TestUAT73_McpServeStarts::test_serve_initializes_answers_queries_and_exits_on_eof`:

- `TestUAT73_McpServeStarts::test_serve_handles_initialize`
- `TestUAT73_McpServeStarts::test_serve_exits_cleanly_on_stdin_eof`
- `TestUAT74_McpToolsCall::test_tools_call_returns_json_array`
- `TestUAT74_McpToolsCall::test_tools_call_empty_query_returns_empty_array`

All 6,176 owner arc entries across 87 production files matched exactly between the old initialize owner and new combined `|run` context. The full capture's 6,917 entries across those 87 files were identical as sets. The 136 arcs in `via/mcp/server.py` include the same child-only markers for `_build_mcp_app` and `_mcp_query_response`. The unchanged schema comparator's run-context map also matched exactly, with 437 entries across 11 files and zero server arcs in the paired selections. A separate schema-only invocation passed, exercising the fixture under independent selection. Normal report symbol-link verification belongs to TQC-4.1.

The covered selection passed five tests before and two after, with pytest times of 5.30 and 5.44 seconds. Both selected tests passed without coverage, and the schema comparator passed when selected alone. The existing fixture already shared one SDK child across the original assertions, so these measurements support consolidation and attribution without demonstrating a process-launch saving.
