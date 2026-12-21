# Isolate deep parser fixtures to the intended body traversal

Author: Trin | Date: 2026-12-20 | Baseline code: `3da5f0e`

Used the saved **2026-12-20 21:34 UTC** report. Its six flagged parser SUB rows
include all four 50,000-depth grammar cases plus direct and CLI `.jsx` cases at
5,000 depth. Equal captured coverage is not proof that grammar/depth variants
are redundant; no parameter case or assertion was removed.

## Source/design justification

The old `_deep_source` built both an extreme-depth exported function body and
an extreme-depth exported array initializer. It also built an unused deep JSX
string for JS/TS cases. The relevant production paths are different:

- `_collect_export_bodies` analyzes exported function/class bodies. The call,
  HTTP and string collectors traverse the `deep` function's return expression
  through the iterative `_BodyAnalyzer.collect` stack.
- `_extract_var_declaration` records the exported `top` array as a GlobalEntity
  without traversing its array contents. The second deep array adds native
  grammar parsing work but no distinct initializer body walk.
- C26/S8 requires extension routing, iterative deep-tree handling and visible
  parse failures. `_tree_has_error` reads the native whole-tree `has_error`
  flag; the retained deep function body still guards the earlier recursion
  failure. The recorded acceptance does not require two deep constructs in
  each valid file or a separate valid top-level-array traversal.

Changed only `_deep_source`: construct the required primary body at exactly the
requested depth (arrays for `.js`/`.ts`, JSX for `.jsx`/`.tsx`), and retain
`export const top = [1]` so the exported array initializer shape remains.
All four grammars and both 5,000/50,000 depth values are unchanged. The three
5,000-depth valid CLI cases and the independent **50,000-deep malformed
top-level-array CLI case** remain unchanged, including their existing assertions.
No production edits, mocks, new tests, threshold changes or grammar merges.

## Targeted before/after result

Same existing cases, normal `/tmp`, same coverage instrumentation:

```text
source .venv/bin/activate && env -u TMPDIR -u TEMP -u TMP bobp make test 'FILE=tests/unit/test_javascript_parser_tsx.py' 'ARGS=-q -k "deep_nesting_does_not_raise_recursion_error or deep_valid_file_is_parsed_and_not_failed or unparseable_deep_file_is_reported_not_dropped" --durations=0'
```

Both runs: **12 passed, 31 deselected**. Elapsed **22.16s before / 22.14s after**:
**no meaningful elapsed speedup established**.

| Existing call phase | Before | After |
|---|---:|---:|
| `.jsx-50000` | 6.19s | 6.09s |
| `.tsx-50000` | 6.15s | 6.07s |
| `.js-50000` | 2.15s | 2.06s |
| `.ts-50000` | 2.15s | 2.14s |
| Invalid top-level array CLI | 0.87s | 0.85s |
| Valid `.js` / `.jsx` / `.tsx` CLI | 0.23 / 0.60 / 0.63s | 0.23 / 0.63 / 0.59s |

The approved simplification isolates the intended fixture contract, but the
deep body traversals remain expensive. No claim that the slow condition or SUB
flags disappeared; no full report was regenerated. The saved report is unchanged.
Logs: `build/parser-deep-baseline-2026-12-20.out` and
`build/parser-deep-after-2026-12-20.out` (ignored, retained locally).
No further profiling, tests or browser run were started. Owned-path whitespace
checks pass. Trace annotation does not cover this Codex run.
