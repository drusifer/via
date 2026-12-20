# Report-driven test quality: bounded helper lookup

Author: Trin | Date: 2026-12-20 | Scope: one test fixture, no production changes

## Evidence used

The existing completed `coverage/via-test-quality-report.html`, generated
**2026-12-17 21:17 UTC**, reports
`tests/unit/test_js_test_analyzer_bounds.py::test_four_hundred_thousand_helper_calls_in_a_leaf_at_the_depth_cap_finish_fast`
at **208.4657 seconds**, with `slow-low`, 43 covered symbols, zero unique symbols,
and 100% subset overlap. The Python run totals 416.3 seconds. Overlap alone is
not grounds to delete this check: it detects a resource-bound regression.

## Change and preserved protection

Renamed the test to
`test_repeated_helper_calls_at_the_depth_cap_share_one_bounded_lookup` and
replaced 400,000 repeated calls with `MAX_HELPER_HOPS + MAX_SCOPE_DEPTH + 1`
calls: **321** at the current constants. Nesting is still exactly the real depth
cap, **256**. The original assertions remain: input is inside the file-size cap,
one entry survives, and scope probes are positive and at most
`MAX_HELPER_HOPS + cap` (**320**).

An uncached lookup must visit at least one scope per call, so even that lower
bound exceeds the allowed probe count. In the current fixture the global helper
is beyond the 64-hop limit, so the normal cached result is an unsuccessful lookup;
this preserves the negative-result memoization check. The separate 400,000-call,
10,000-level over-depth stress test is untouched.

## Verification and sensitivity

Temporarily added a test-only monkeypatch setting `_LOOKUP_MEMO_LIMIT` to zero.
The right-sized test failed at the original probe assertion with
**20,544 probes > 320**. Removed that monkeypatch before final verification and
commit; production code was never edited. Sensitivity log:
`build/right-sized-memo-sensitivity.out` (gitignored).

Normal verification:

```text
source .venv/bin/activate && bobp make test FILE=tests/unit/test_js_test_analyzer_bounds.py 'ARGS=-q -k "repeated_helper_calls_at_the_depth_cap or helper_lookup_walks_at_most_the_hop_cap or a_helper_within_the_hop_cap" --durations=3'
```

**3 passed, 55 deselected in 1.86 seconds**. Pytest measured the changed test's
call phase at **0.03 seconds**; the two related hop-cap/positive-helper cases were
each below 0.005 seconds. The standard project configuration includes
`--cov=via --cov-report=term-missing` and branch coverage. Normal log:
`build/right-sized-memo-normal.out` (gitignored).

This is a targeted current-environment measurement, not a controlled comparison
with the earlier 208.4657-second dogfood row. No full dogfood, browser run,
resource profiling, threshold change, or refreshed report was performed. Older
incomplete full-coverage and browser gates remain open; the user will validate
browser behavior manually. Trace annotation does not cover this Codex run.

Verdict: **PASS for this bounded test-quality slice**. Report evidence selected
the expensive fixture; an exact work invariant plus the sensitivity failure
supports right-sizing it without removing its regression protection.
