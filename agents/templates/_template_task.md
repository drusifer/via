<!--
Task board INDEX template. Owned by Mouse — see .agents/skills/sm/SKILL.md and the sprint skill.
Instantiated as root `task.md`. It holds no tasks and no status.
Remove this note and the check block when creating a real artifact; checks belong to templates.
Morpheus reviews the sprint folder at Step 3a using the PLAN rubric.

Layout:
  task.md                            this index
  agents/tasks/<sprint>/sprint.md    _template_sprint.md
  agents/tasks/<sprint>/<phase>/     phase.md (_template_phase.md) and one <ID>.md per task
  agents/tasks/adhoc/                Bloop tasks (_template_task_item.md)
  agents/tasks/backlog/              unscheduled or blocked tasks

The `bobp-board` fence selects folder mode; keep exactly one. Between sprints write "sprint": null.
A `task.md` without this fence is a legacy single-file board and keeps working.
-->
# Task Board: TODO[Sprint title]

Index only. Tasks are files under `agents/tasks/`; each task's checkbox in its own file is the only
completion status. Run `bobp tasks` to print the board. Recipients read their assigned task files,
not this index or other tasks.

```bobp-board
{"version": 2, "sprint": "TODO[sprint-n]"}
```

## Phases

- `phase-0-sdlc`: TODO[SDLC gate and any environment bootstrap]
- `phase-1-TODO[slug]`: TODO[One-line phase goal]
- `phase-TODO[n]-closeout`: Sprint closeout

<!-- RUBRIC-START -->
## Check — PLAN

Grade the index together with the sprint folder it names (`bobp tasks` lists the tasks).

- [ ] **PASS** — `SIZE` (Are tasks partitioned into small, bounded phases?): Every phase contains 1–3 tasks; each task represents a focused, incremental increment.
- [ ] **PASS** — `GATE` (Are environmental bookends and conformance checks scheduled?): Phase 0 is assigned to Tank if Morpheus flagged build-env changes; sprint ends with Tank's `*devops sdlc-check` task.
- [ ] **PASS** — `VERIF` (Does every task specify an observable verification command?): Each task specifies an exact command (e.g. `bobp make test`, `via query ...`) or concrete inspection step.
- [ ] **PASS** — `ALIGN` (Do tasks implement the approved stories and architecture without creep?): Each implementation task names its parent story/decision; enabling and closeout work states why it has no story link.
- [ ] **PASS** — `OWNER` (Is every task assigned to the correct specialist persona?): Every task names one accountable owner, and the owner is responsible for the stated deliverable.
- [ ] **PASS** — `LEVEL` (Does each task have a justified complexity level?): Every executable task states L1–L4; its listed scope/dependencies/uncertainty match the level definition, and separable differently leveled work is split.
- [ ] **FAIL** — Any required PASS condition is unmet or unsupported; cite the missing evidence and smallest correction.
<!-- RUBRIC-END -->
