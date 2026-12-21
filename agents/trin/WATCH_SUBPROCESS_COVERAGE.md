# Watcher subprocess coverage attribution

The saved report generated **2026-12-21 02:21 UTC** passed all three original
`TestWatchCLI` methods. Its underlying coverage data, read before later focused
validations replaced that data, attributed 6,021 branch-arc entries across 83
files to `test_watch_flag_no_longer_says_not_implemented|run`. Excluding
`via/pytest_plugin.py`, that was 6,014 entries across 82 production files. The
two sibling methods each had only seven plugin entries: they inspected the
completed class fixture's result, rather than launching another process.

## Change

Merge those three methods into the existing scenario's single
`test_watch_starts_prints_ready_and_exits_cleanly_on_sigint`. It calls
`_run_watch_once(tmp_path)` directly and retains every check: no "not
implemented" output, the "Watching" readiness message, and exit code zero.
Each assertion includes the captured output for diagnosis. The real subprocess,
event-driven readiness wait, SIGINT, timeout cleanup and reader thread are
unchanged. No production or coverage configuration changed; no additional CLI
run was added.

## Focused proof

After Neo released the serial build slot, ran once under normal `/tmp`:

```sh
source .venv/bin/activate
COVERAGE_FILE="$PWD/coverage/watch-subprocess-merge-proof-2026-12-21/watch.coverage" \
  bobp make test FILE=tests/subprocess/test_cli_watch.py \
  'ARGS=--cov-branch --cov-context=test --durations=0'
```

Result: **1 passed in 2.03s**, with 0.56s call and 0.05s setup. The plugin's
recorded setup/call/teardown total is 0.6131s. This is an attribution fix, with no
speedup claim.

Read-only `CoverageData` inspection confirms branch data in the exact merged
`...test_watch_starts_prints_ready_and_exits_cleanly_on_sigint|run` context:

- 6,021 arc entries / 83 files; 6,014 production entries / 82 files excluding
  the plugin, matching the original first sibling's counts.
- `via/__main__.py`: 179 entries; `via/services/watch.py`: 108 entries.
- Project coverage configuration: `branch=true`, `parallel=true`,
  `patch=["subprocess"]`.

Matching counts are not an exact arc-set comparison against the earlier capture.
The test is a genuine child process, not the in-process `subprocess.run` shim.

Raw evidence is under ignored
`coverage/watch-subprocess-merge-proof-2026-12-21/`: `watch.coverage`,
`context-proof.json`, `focused-test-runs.json`, `build.out`, preservation manifests
and backups. SHA256 checks confirm the pre-run `.coverage` and
`.via/test_runs.json` were restored byte for byte; the saved full HTML and
`.via/index.db` were untouched. The pre-run raw coverage already contained Neo's
focused validation, rather than the earlier full capture. No full report was
regenerated.

## Sprint 6 read-only audit

`test_sprint6_uat.py` has the same first-sibling attribution for its long-lived
module watcher: startup owns the child's production context, while later
snapshot-only assertions often cover only the plugin. Some database assertions
also execute real store code in their own contexts. Startup, modification,
creation, deletion, exclusions and error resilience exercise distinct stimuli;
they were retained without edits. The dedicated shutdown snapshot is a possible
future same-action merge, but is outside this watcher-only change. Moving child
attribution between live scenarios would require a separately scoped solution;
merging different stimuli solely to change coverage appearance is not justified.
