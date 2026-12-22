# Saved VIA report unclassified rows

Read-only audit of the report generated 2026-12-21 02:21 UTC and preserved at `coverage/test-cleanup-2026-12-21/before-02-21-utc.html`. The run-histogram preview has identical test, symbol and language payloads. The report measured 3,046 Python tests under `via` and 226 JavaScript tests under `scripts`, `via/data/report` and `via/web/static`. The histogram accepts function, class and method links, excludes `via/pytest_plugin.py` from production breadth and checks the test outcome before assigning breadth.

| Saved report cohort | Rows | Interpretation |
| --- | ---: | --- |
| Passing Python with only plugin links under `tests/subprocess/` | 16 | Two completed watcher snapshots since merged, 11 Sprint 6 watcher rows and three Sprint 7 MCP snapshot consumers |
| Passing Python with only plugin links in `test_coverage_fixtures.py` | 18 | Three plain pytest children for independent scratch projects, four Vitest fixture runs, 11 filesystem or environment checks |
| Other passing Python with only plugin links | 251 | 250 unit rows and one UAT schema check. Largest unit groups are 70 JS corpus manifest checks, 29 report HTML checks, 24 web template checks, 21 match record checks, 16 JS capture package checks and 14 core type checks |
| Skipped Python | 1 | `tests/uat/test_sprint5_uat.py::TestUATReferences::test_uat_4_3_find_what_function_references_inverted` has 63 eligible production links but is excluded by outcome |
| Passing JavaScript with no symbol links | 1 | `tests/js/utils.test.js::mermaid configuration > sets securityLevel strict explicitly` imports `app.js?raw` and asserts on the source text |
| **Total** | **287** | **285 passing Python plugin-only, one skipped Python and one passing JavaScript without links** |

The 16-row count describes the directory. Other rows also launch children. Seven fixture rows exercise independent projects outside the measured source and language scopes. The separate `test_py_only_passes_through_via_coverage_run` invokes the real VIA pipeline from such a project and has 205 production symbol links in the same saved report. The seven fixture rows account for roughly 4.52 seconds of recorded test time. A lower unclassified total would not by itself justify removing these checks or expanding their source scope.

## Exact test ID inventory

Run this read-only command from the repository root. It prints a reason and the full test ID for each unclassified row in the archived report, followed by counts of 285 bookkeeping-only, one no-links and one skipped. It reads neither `.coverage` nor the archived pre-watcher copy, which are both unpaired with this report.

```bash
python - <<'PY'
from collections import Counter
import json
from pathlib import Path

html = Path('coverage/test-cleanup-2026-12-21/before-02-21-utc.html').read_text(encoding='utf-8')
data, _ = json.JSONDecoder().raw_decode(html.split('const DATA = ', 1)[1])
tests = data['tests']
production, bookkeeping = set(), set()
for key, kind, indexes, *language in data['symbols']:
    file, separator, name = key.partition(':')
    if not (file and separator and name) or kind not in {'function', 'class', 'method'}:
        continue
    lang = language[0] if language else 'python'
    links = bookkeeping if lang == 'python' and file == 'via/pytest_plugin.py' else production
    links.update(i for i in indexes if tests[i].get('lang', 'python') == lang)

inventory = []
for index, test in enumerate(tests):
    if test['status'] == 'skip' or test.get('skipped') or test['flag'] == 'skipped':
        reason = 'skipped'
    elif test['status'] != 'pass' or test.get('failed') or test['flag'] == 'failed':
        reason = test['status']
    elif index not in production:
        reason = 'bookkeeping-only' if index in bookkeeping else 'no-links'
    else:
        continue
    inventory.append((test['test_id'], reason))

for test_id, reason in sorted(inventory):
    print(f'{reason}\t{test_id}')
counts = Counter(reason for _, reason in inventory)
print(dict(sorted(counts.items())))
assert counts == {'bookkeeping-only': 285, 'no-links': 1, 'skipped': 1}
PY
```

## Child context evidence

- **Short watcher, two rows.** The first sibling in the saved report has 198 production links. Its two siblings asserted on the same completed class fixture. The current single test preserves all three assertions and has 6,014 raw production branch-arc entries across 82 files in its exact `|run` context. See [WATCH_SUBPROCESS_COVERAGE.md](WATCH_SUBPROCESS_COVERAGE.md) for the focused proof and limitations.
- **Sprint 6 watcher, 11 rows.** One startup output assertion, three modification assertions, one creation assertion, one deletion assertion, three ignored/excluded assertions, one active error-resilience scenario and one completed shutdown assertion. The shared live watcher's launch row has 227 production links. The first assertion on the separate shutdown fixture has 191. A later test can stimulate the shared process, but its coverage config is fixed at process launch. Database checks can acquire their own parent-process production links independently of the watcher.
- **Sprint 7 MCP, three rows.** The first assertion on a completed module-scoped session has 130 production links across 20 files, consistent with the in-process indexing fixture. It has no `via/mcp/*` links. Its only MCP-named links are `McpCommandHandler.add_arguments` and `McpCommandHandler.get_help`, neither of which establishes server execution. The other three unclassified cases inspect the same session's tools-call results or shutdown outcome. MCP's installed `stdio_client` builds a child environment from its default whitelist plus `server.env`. The whitelist omits `COVERAGE_PROCESS_CONFIG`, and the Sprint 7 fixture supplies no override. Coverage.py 7.13.4 uses this variable to start child capture. This is a concrete environment propagation gap, separate from which test owns the shared snapshot.

## Raw data limits and acceptance

The current `.coverage` and the archived pre-watcher copy are byte-identical (SHA-256 `120c260c1d39403b7669d38d7596df68eaaa33729aff6c39ccf2b815cbf2dbe9`). They postdate the saved report and contain 96 files with one empty context. No full-run raw capture paired with this report was located. The saved report establishes which links were imported. It cannot establish that each test lacked raw child coverage, or whether a given raw line failed source/index or executable-body eligibility. `via/commands/coverage.py` checks the parsed symbol's executable body against measured lines and requires an indexed symbol; weakening those checks would credit declarations and other import-time lines as runtime coverage.

Preserve the saved report and the current raw data before a focused run. The lowest-cost watcher candidate is the completed Sprint 6 shutdown snapshot. For Sprint 7, forward only `COVERAGE_PROCESS_CONFIG` through the test fixture's explicit stdio environment when present. First prove arcs in `via/mcp/server.py` for `run_mcp_server` and the query-tool body under the intended `|run` context, corresponding covered-by links after import, and no server links for an unrelated neighbor. Then consider putting the completed session checks in one test, preserving initialization, tools calls, EOF handling and one real process launch. For distinct live watcher stimuli, prove attribution for at least two different triggering contexts before considering a wider change. Check that child arcs reach the intended `|run` label before import and that an unaffected sibling receives no fabricated links. Keep negative, syntax-error and database assertions intact. No tests were run during this audit.
