# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions:** Sprint 30 re-check after fix round 2 (ecc2d3b): D1 fixed (verified from a truly stale index, report.js 2 -> 62, no --force), test 3025p/1s, test-js 206p, dogfood failed 0, JS flagged 20 (all slow+overlap in report.test.js, 0 slow+0cov); D2 decision left to user. Earlier:  Sprint 30 JS false-positives UAT (commits 48532e2, de0fe8b): CONDITIONAL PASS. Full test 2978p/1s, test-js 206p, lint 0, dogfood x2.
- **Key findings:** D1 stale index (mtime-only index never re-parses after parser change; needs `via index --force`), D2 JS slow+0cov became 20 slow+overlap (JS flagged 19->22, target <=2 not met; not tuned), nested LOC double-count in web heatmap, Python failed 1 = wall-clock bound test under memory starvation (passes 20 s isolated).
- **Important notes:** agents/trin/JS_FALSE_POSITIVES_UAT.md. Do not add .mjs scripts to the repo. tmpfs /tmp is nearly full (pytest-N dirs ~540 MB each; another session scratchpad 1.7 GB).

## Current Task
- **Status:** Sprint 30 re-check posted (D1 fixed; D2 open for user decision)
- **Assigned to:** Trin
- **Description:** Verify + dogfood rerun for JS false positives change.
- **Progress:** done; defects routed to Neo/Morpheus
- **Blockers:** none

## Next Steps
- **Immediate next action:** none; await user decision on D2 (report.test.js restructure or accept).
- **Waiting on:** user/@Morpheus D2 decision

---
*Last updated: 2026-12-17*
