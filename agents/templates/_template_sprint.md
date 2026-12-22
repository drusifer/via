<!--
Sprint context, saved as agents/tasks/<sprint>/sprint.md (folder name: lowercase letters, digits, hyphens).
Owned by Mouse. Every brief for a task in this sprint includes it, so keep it under about 60 lines.
No checkboxes, status or narrative here. Remove this note and the check block in real files.

Standard tasks, one file each:
  phase-0-sdlc     <S>-0.1  Mouse: docs/SDLC.md exists and is current.
                   <S>-0.2  Tank, only if the build environment changes: bootstrap and update the SDLC.
  phase-<n>-<slug> implementation (Neo), UAT (Trin), security review (Switch), code review (Morpheus).
  phase-<last>-closeout
                   <S>-C.1  Tank: `bobp make distclean && bobp make install && bobp make test`
                   <S>-C.2  Oracle: grooming, lessons, `bobp chat-report --moniker <SPRINT> --summary "..."`
                   <S>-C.3  Smith: end-to-end user test and lesson review
                   <S>-C.4  one named owner: retrospective and backlog grooming
                   <S>-C.5  Cypher: launch decision and announcement
-->
# Sprint TODO[N]: TODO[Short Title]

- **Goal**: TODO[Two sentences summarizing the primary sprint delivery]
- **Tier**: TODO[Tier 1 (Major) | Tier 2 (Minor/Fast-track)]
- **Branch**: TODO[branch per docs/SDLC.md change management]
- **Points** (optional): TODO[sum or omit]

## Rules binding every task

- TODO[Constraint, approval boundary or design link that every recipient needs]

<!-- RUBRIC-START -->
## Check — SPRINT CONTEXT

- [ ] **PASS** — Goal, tier, branch and binding rules are stated; no task list, checkbox or status is present.
- [ ] **FAIL** — Otherwise; name the missing or misplaced content.
<!-- RUBRIC-END -->
