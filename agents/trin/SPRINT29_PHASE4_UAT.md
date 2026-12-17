# Sprint 29 Phase 4 UAT (Task 4.7) - Trin

Date: 2026-12-17. HEAD cca90d0 (clean tree apart from agents/ chat/state files). Rules followed: venv active, `bobp make` only, no pushes.

## Verdict: FAIL (1 defect, blocks Task 4.7). Suites green; one accessibility defect found in the real browser.

## Suites
| Check | Result |
|---|---|
| `bobp make test` | 2414 passed, 2 skipped, 127.58 s (build/build.out) |
| `bobp make test-e2e` | 33 passed, 30.9 s, includes all 5 `tests/e2e/report.spec.js` tests (Tab/Space/Enter, hash reload, empty-state focus + live region, banner above fold with no network, Python-only no filter/banner, hostile payload) |
| Repo tree after runs | no tracked-file changes |

Environment note (not a product defect): two earlier `bobp make test` attempts were stopped at 15 and 30 min (14-44 % done, 7 spurious failures in coverage-fixture and SIGINT tests). Cause: `/tmp` tmpfs 92 % full (4 GB, RAM-backed, swap exhausted, load 4+) from stale `/tmp/pytest-of-drusifer/pytest-*` (1.9 GB, produced by earlier runs of this suite) plus another session's 1.7 GB scratchpad. I removed only the stale `pytest-of-drusifer/pytest-*` dirs; the clean rerun took 127 s. Suggest @Tank add a pre-test cleanup or a tmp-size guard.

## Real-browser runs (headless Chromium via Playwright, scratch copies of the named fixtures, real `via coverage run`)
Screenshots and text diff: `agents/trin/sprint29_phase4_screenshots/`.

| Scenario | Command | Observed | Result |
|---|---|---|---|
| mixed, All | `via coverage run` in `mixed` | Filter `All (14) / Python (3) / JS (11)`, aria-pressed All; Python and JS KPI cards each with own threshold (0.5s / 0.1s); `Source scope: Python: calc; JavaScript: web/src` on header and each card; tool versions footer; JS card `1 failed`, `assertion analysis: not available for JS`, `symbol coverage 4/8`, `stmts/branches: n/a (JS)`; no console errors, 0 network requests | PASS |
| mixed, JS filter | click `JS (11)` | hash `#lang=javascript`, live text `Showing 11 tests: JS`, FAILED row with JS badge and status, JS overlap note `JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.` | PASS |
| mixed, Python filter | click `Python (3)` | `Showing 3 tests: Python`; focus moves to `#empty-state` | PASS (see N1) |
| node_missing (mixed project, PATH without node) | `via coverage run` | banner `JavaScript: not run (node was not found on PATH) - no data` above KPI cards, `role=status`; `JS (0)`; JS filter shows `No JavaScript results: JavaScript was not run (node was not found on PATH). Fix: install Node.js (https://nodejs.org), then run: npm install.` and focus lands on it | PASS |
| `--no-js` on a project with prior JS data | `via coverage run --no-js` | banner `JavaScript: not run (disabled by --no-js) - showing results from 2026-12-17T06:28:46`; JS heading and card carry `stale`; `Source scope: not recorded` on stale cards | PASS |
| py_only, normal and `--no-js` | `via coverage run` / `--no-js` | no filter row visible, no banner, no JS card; identical output for both | PASS |
| Keyboard focus ring, 200 % zoom, each filter button | Tab through filter | ring is clipped, see D1 | FAIL |

`node_missing` fixture alone (`via coverage run` in `tests/fixtures/.../node_missing`) has no Python files, so it exits `nothing to run ... Fix: npm install` with no report (designed: matrix test covers it). The banner/empty-state evidence above uses the `mixed` project with node removed from PATH, which is what the Playwright spec's `node_missing` payload models.

## Python-only report vs baseline (16b3c10, before the adapter seam)
Same py_only fixture, baseline code in a scratch worktree (removed afterwards), visible-text diff (`py_only_base.txt` vs `py_only.txt`). Numbers, rows, KPIs, tables and sections identical; the golden payload test is part of the green suite. Visible differences, all enumerated:
- Deliberate/spec'd: `Source scope:` header and on each card (D5); `--slow-threshold` named in the slow-test card; `Tool versions:` footer; `Lang` column and `PY` badges; `Failed (dark outline)` legend entry; `Python:` prefix on the coverage line.
- Not covered by a spec line I could find (non-blocking, for Cypher/Neo):
  - N1: with a healthy Python-only suite the empty audit table now reads `No tests match the current filters. Clear filters to see all 3 tests.` plus a `Clear filters` button, where it used to say `No matching tests.`. No filter is active, so it reads like an error (Smith raised the same point; Cypher decision still open).
  - N2: the Python overlap note lost `high overlap with distinct assertions is a fixture-sharing candidate`; it now ends `different assertions can justify an overlapping test.` Not in the CHANGELOG.
  - N3: fastest/slowest line in the symbol lookup is reformatted (`fastest 0.001s • slowest 0.001s`).
  - N4: header says `13 tests` while the filter says `All (14)` on the mixed report: the skipped JS test is in the filter count and out of the KPI totals. JS card says `1 skipped (not counted)`, so it is explained, but the two numbers sit on the first screen.
Verdict on "Python-only unchanged": no numeric or structural regression; copy and additive changes only (N1, N2 undocumented).

## Defect D1 (Medium, blocks 4.7): language filter focus ring is clipped
- Repro: open any mixed report, zoom 200 % (or any zoom), press Tab to each of `All`, `Python`, `JS`. Screenshots `mixed_focus_All_200pct.png`, `mixed_focus_Python_200pct.png`, `mixed_focus_JS_200pct.png`.
- Observed: only a 2 px sliver of the ring is visible (a vertical bar on a neighbouring button's edge); on the pressed `All` button there is no visible ring at all (blue on blue).
- Cause: `via/data/report/template.html` lines 57-62 `.seg-toggle { overflow: hidden }` clips the `outline: 2px solid; outline-offset: 2px` set at line 300-301 for `.seg-btn:focus-visible`, which draws outside the button box.
- Expectation: Smith Gate 4 asks for a visible keyboard focus ring on each filter button at 200 % zoom (WCAG 2.4.7). Playwright spec passes today because it asserts focus and key behaviour, not rendering.
- Fix hint (Neo decides): inset ring, e.g. `.seg-btn:focus-visible { outline-offset: -2px }` (white or contrasting ring on the active button), or drop `overflow: hidden` from `.seg-toggle` and round the buttons instead.
- Deterministic guard (unit/e2e, test pyramid): jsdom cannot see clipping, so add a template CSS test that a `.seg-btn:focus-visible` rule inside an `overflow: hidden` container has `outline-offset` <= 0, and one Playwright check that screenshots the focused `All` button and asserts the ring pixels differ from the pressed background.

## Hand-off
FAIL: `@Neo *swe fix` D1 (and decide N1/N2 with @Cypher). Re-check is a diff-only look plus `bobp make test FILE=tests/unit/test_coverage_report_html.py` and `bobp make test-e2e`; Smith should re-look at the focus screenshots. Do not post `Phase 4 complete; Phase 5 GO` yet.

---

# Re-check after D1 fix (HEAD 791ce7c) - Trin, 2026-12-17

## Verdict: PASS (D1 closed). Task 4.7 may be ticked. N1/N2/N4 stay open for @Cypher (non-blocking).

## Diff-only review (791ce7c, `via/data/report/template.html` +4 lines)
- `.seg-toggle .seg-btn:focus-visible { outline-offset: -3px }` draws the ring inside the button, so `overflow: hidden` on `.seg-toggle` no longer clips it. Scoped to the toggle; the other `:focus-visible` users (chips, copy button, pills, empty state) keep the outside ring.
- `.seg-toggle .seg-btn[aria-pressed="true"]:focus-visible { outline-color: var(--primary-foreground, #fff) }` gives the pressed (primary-filled) button a contrasting ring. Specificity beats the base rule at line 300; it is after it in source order.
- Guards added: unit CSS test (offset < 0 in an overflow:hidden container; pressed ring colour != fill) and a Playwright computed-style test (ring box inside toggle, visible, colour != fill for All/Python/JS). Deterministic, test-pyramid appropriate. Pixel comparison intentionally not added (needs an image decoder); covered by the screenshots below.

## Suites
| Check | Result |
|---|---|
| `bobp make test FILE=tests/unit/test_coverage_report_html.py` | 33 passed, 13.6 s |
| `bobp make test-e2e` | 34 passed, 28.3 s, exit 0 (33 earlier + Neo's new focus-ring test). No timeouts on this run. |

Flake evidence (Neo reported 3-4 random timeouts, 2 min run): environmental. Same suite was 33/33 in 30.9 s on my first run (pre-fix) and 34/34 in 28.3 s now. Neo's failures were in different specs each run (app.spec 86/137, coverage.spec 69/99, report not-run banner), also present with the change stashed. At the time of my run: load avg 2.8 (was 4+), no orphan bobp/pytest/node/chromium processes (only the unrelated k8s `metrics-server`), swap still exhausted (199/199 MB). I removed 3 stale `/tmp/pytest-of-drusifer/pytest-[0-9]*` dirs before running; /tmp still 70 % full from other `via-report-*` / e2e dirs that are not mine (left alone). `tests/e2e/report.spec.js` passed within the full run, so no separate single-file run was needed.

## Real-browser focus check (headless Chromium, mixed fixture via real `via coverage run`, 640x800 viewport at devicePixelRatio 2 = 200 %, keyboard Tab / Shift+Tab focus)
Screenshots `agents/trin/sprint29_phase4_screenshots/focus2_{All,Python,JS}_{pressed,unpressed}_200pct.png`.

| Button | State | Computed outline | Visible in screenshot |
|---|---|---|---|
| All | pressed | 2px white, offset -3px | yes: white inset ring on blue fill |
| All | unpressed | 2px rgb(21,101,192), offset -3px | yes: full blue rectangle on white |
| Python | pressed | white 2px, -3px | yes |
| Python | unpressed | blue 2px, -3px | yes, all four sides |
| JS | pressed | white 2px, -3px | yes (right edge sits next to the rounded border, still intact) |
| JS | unpressed | blue 2px, -3px | yes, all four sides |

All six report `:focus-visible` true and the ring box lies inside the toggle box. Compared with the FAIL screenshots (`mixed_focus_*_200pct.png`: a 2 px sliver, nothing on the pressed button) the ring is now complete on every side.

## Hand-off
PASS: @Mouse post `Phase 4 complete; Phase 5 GO` and tick 4.7 in task.md. @Smith quick look at the six `focus2_*` screenshots (non-blocking confirmation). N1 (empty-state copy with no active filter), N2 (Python overlap note wording, not in CHANGELOG), N4 (`13 tests` vs `All (14)`) remain open for @Cypher. Scratch copy of the mixed fixture and the screenshot script live only in the session scratchpad (nothing added to the repo).
