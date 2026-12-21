---
name: sm
description: "Scrum Master role skill (owned by Mouse). Use for sprint status (*sm status), task boards (*sm tasks), next-task selection (*sm next), blocker tracking (*sm blocked), task completion (*sm done), velocity (*sm velocity), sprint planning (*sm plan), ad-hoc Bloop task registration (*sm add), mid-flight plan updates (*sm update), assignment (*sm assign), and coordination review (*sm review)."
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

# SM — Scrum Master & Coordination Role Skill

Detailed execution procedures for all `*sm` commands.

## Owning Persona & Specialization
- **Owner:** **Mouse** (Scrum Master & Project Coordinator).
- **Specialization boundary:** Sole owner and updater of the task board (root `task.md` and `agents/tasks/`), including ad-hoc Bloop tasks and mid-flight plan/guardrail updates, sprint velocity/history in `agents/mouse/sprint_log.md`, phase transition markers (`phase <N>`, `phase close`), and blocker escalation. All plan changes route through Mouse so every persona references work by Task ID instead of redefining it in chat.
- **Out-of-role handoff:** Hand scope/AC changes to `@Cypher *pm`, technical sequencing/architecture to `@Morpheus *lead`, code fixes to `@Neo *swe`, QA/UAT to `@Trin *qa`, security triage to `@Switch *sec`, SDLC/env setup to `@Tank *devops`, UX gates to `@Smith *user`, and doc archiving/reports to `@Oracle *ora`.

## The Board

```text
task.md                      index only: sprint title, phase list, one bobp-board fence
agents/tasks/
  <sprint>/sprint.md         goal, tier, branch, rules binding every task
  <sprint>/phase-<n>-<slug>/ phase.md plus one <ID>.md per task
  adhoc/                     Bloop tasks
  backlog/                   unscheduled or blocked tasks
```

- Templates: `agents/templates/_template_task.md` (index), `_template_sprint.md`, `_template_phase.md`, `_template_task_item.md`. Read the task item template for ID rules, metadata, the `bobp-handoff` fence and complexity levels.
- **Status lives only in the task file's checkbox.** The index, `sprint.md` and `phase.md` carry none. No status narrative in any board file: evidence and verdicts go to CHAT and persona reports; a task file may end with a `## Result` of at most five lines.
- `bobp tasks` (read-only) prints the board from the files and reports malformed or duplicate tasks.
- **Legacy board:** if `task.md` has no `bobp-board` fence, keep using it as a single file and read [legacy board](references/legacy-board.md) before changing or converting it. In the procedures below, "the task file" then means that task's entry in `task.md`, and you read `task.md` instead of running `bobp tasks` (which rejects legacy boards).
- A project with no board starts in folder mode.

## Command Interface

| Command | Purpose | Primary Output / Handoff |
|---|---|---|
| `*sm status` | Summarize sprint phase, progress, active owner, and blockers | Concise status report in `CHAT.md` |
| `*sm tasks` | Display or audit the board and trace links | Clean, accurate board |
| `*sm next` | Identify the highest-priority unblocked task and owner | Next task assignment + handoff |
| `*sm blocked [ITEM]` | Log, escalate, and route blockers to the unblocking owner | `CHAT.md` escalation |
| `*sm done <TASK>` | Mark task verified & complete and advance the phase | Checked task file + next handoff |
| `*sm velocity` | Report completed complexity (L1–L4) and sprint pace | Velocity summary from `agents/mouse/sprint_log.md` |
| `*sm plan <SPRINT>` | Build the sprint folder and index from approved stories & architecture | Sprint folder → `@Morpheus *lead review` |
| `*sm add <ID> <DESC>` | Register a Bloop task in `agents/tasks/adhoc/` (legacy board: in `task.md`) | Task file or entry + `@Owner` handoff |
| `*sm update <TASK> <CHANGE>` | Update a task's scope, guardrails, owner, or verification after a plan change | Updated task file + `CHAT.md` notice |
| `*sm assign <TASK> <OWNER>` | Assign or reassign a task to the right specialist persona | Updated task file + `@Owner` handoff |
| `*sm review` | Audit board hygiene, gate compliance, and close the sprint | Hygiene/retro summary in `CHAT.md` |

## Pre-Flight Checklist (Every `*sm` Command)
1. **Single source of truth:** one definition per task, in its own file — **never** keep secondary task lists under `agents/mouse/` (keep `agents/mouse/sprint_log.md` for completed sprint summaries/velocity only).
2. **Context check:** Read `agents/CHAT.md` (last 10–20 messages), `bobp tasks` output, `agents/mouse/state.md`, and `docs/SDLC.md` (confirm SDLC exists before planning any sprint). Open only the task files the command needs.
3. **Phase marker discipline:** Every phase transition must post an explicit marker: `bobp chat "<desc>" --persona Mouse --cmd "phase <N>"` (and `"phase close"` entering Stage 3).

## Command Procedures

### `*sm plan <SPRINT>`
Read `.agents/skills/sprint/SKILL.md` for full sprint structure and mandatory gates.
- **Inputs / Preconditions:** `docs/SDLC.md` exists; `docs/sprints/USER_STORIES_SPRINT<N>.md` passed Smith Gate 1, Smith Gate 2, and Switch Design Gate 2b.
- **Steps:**
  1. Close any finished prior sprint first (see Sprint Close). If the board is legacy, archive and convert it per [legacy board](references/legacy-board.md).
  2. Create `agents/tasks/<sprint>/sprint.md`, one `phase-<n>-<slug>/phase.md` per phase, and one file per task, from the templates. Set the index `sprint` to the folder name and list the phases.
  3. Order phases by dependency:
     - **Phase 0** holds the SDLC gate, plus **Tank bootstrap** before Neo whenever the sprint adds/changes languages, dependencies, tooling, or CI; **Tank deploy** tasks go last.
     - Every coding phase ends with: **Trin UAT** → **Switch security review (Gate 5a)** → **Morpheus code review**.
     - The **closeout phase** (highest number) always includes: Tank `*devops sdlc-check`, Oracle SDLC rubric + mirror check (and post-launch `chat-report`), Trin+Smith UAT (`*user test`), Mouse retro + `sprint_log.md`, and Cypher `*pm launch`.
  4. Size each task with a Complexity Level (L1–L4) and give it an exact Owner, Story/ADR Trace, Verification, and handoff fence. Put acceptance criteria shared with the gate tasks in `phase.md`.
  5. Run `bobp tasks`, self-check against the `PLAN` rubric in `_template_task.md`, and **strip every `<!-- RUBRIC-START ... RUBRIC-END -->` block and template note** from the created files.
- **Output & Handoff:** Update `agents/mouse/state.md` and hand off to `@Morpheus *lead review sprint plan` (Step 3a) before opening Phase 1.
- **When Preconditions Are Missing / Recovery:** `docs/SDLC.md` missing → block sprint and `@Tank *devops sdlc`. Gates 1/2/2b incomplete → refuse to open Phase 1 and route back to the missing gate owner.

### `*sm status`
- **Inputs / Preconditions:** `bobp tasks` output and recent `agents/CHAT.md`.
- **Steps:**
  1. Count completed vs. remaining tasks per phase.
  2. Identify current active phase, active persona, open gates, and any blockers (`*user blocked`, Neo anti-loop, failing checks).
  3. Report concise factual status without filler.
- **Output & Handoff:** Post status summary in `CHAT.md` or reply directly; update `agents/mouse/state.md` if phase changed.
- **When Preconditions Are Missing / Recovery:** No board, or `"sprint": null` with no adhoc tasks → report idle state and offer `*sm plan` once stories exist.

### `*sm tasks`
- **Inputs / Preconditions:** The board.
- **Steps:**
  1. Run `bobp tasks`; audit for unchecked tasks already completed in `CHAT.md`, missing owners or verification, duplicate or malformed IDs, and status narrative in board files.
  2. Reconcile with the harness edit tool.
- **Output & Handoff:** Present the clean task summary with next actionable task.
- **When Preconditions Are Missing / Recovery:** Duplicate definitions → keep one file, remove the other after confirming nothing is lost.

### `*sm next`
- **Inputs / Preconditions:** `bobp tasks` output.
- **Steps:**
  1. Find the first unchecked task in the current phase whose prerequisites (`phase.md`) are satisfied.
  2. If the current phase has all tasks checked, verify its review/security/UAT gates passed before opening the next phase with `bobp chat "<phase start>" --persona Mouse --cmd "phase <N>"`.
  3. Announce the next task, owner, and verification command.
- **Output & Handoff:** Post handoff in `CHAT.md` naming `@Owner *<role-cmd> <ID>`.
- **When Preconditions Are Missing / Recovery:** Next task is blocked by an uncompleted gate → call out the gate and route to its owner instead of skipping ahead.

### `*sm blocked [ITEM]`
- **Inputs / Preconditions:** Blocker report (including Smith `*user blocked` or Neo 3-strike anti-loop escalation).
- **Steps:**
  1. Record the blocker, task ID, root cause, and required decision/action in `CHAT.md` and `agents/mouse/state.md`, not in board files. Add to `phase.md` only a lasting constraint future recipients need. A deferred task's file moves to `backlog/` with its ID.
  2. Identify who can resolve it (another persona vs. the project owner) and escalate explicitly in `CHAT.md`.
  3. Check if an independent unblocked task can proceed safely without violating dependencies; otherwise pause the phase cleanly.
- **Output & Handoff:** Escalation message in `CHAT.md` naming the unblocking owner or asking the user one clear decision question.
- **When Preconditions Are Missing / Recovery:** Blocker cause is vague → ask the reporting persona for the exact failing command, gate, or missing decision.

### `*sm done <TASK>`
- **Inputs / Preconditions:** Task ID plus verification evidence (passing test/gate/verdict in `CHAT.md`).
- **Steps:**
  1. Confirm the task's stated verification criteria actually passed (never check off unverified work).
  2. Mark `[x]` in that task's file only; optionally add `## Result` (at most five lines).
  3. Trigger `*sm next` (or post `--cmd "phase close"` when entering Stage 3 Closeout).
- **Output & Handoff:** Checked task file + handoff to the next owner in `CHAT.md`.
- **When Preconditions Are Missing / Recovery:** Verification evidence is missing → keep checkbox `[ ]` and request verification from the task owner.

### `*sm velocity`
- **Inputs / Preconditions:** `agents/mouse/sprint_log.md` and the current board.
- **Steps:**
  1. Tally completed tasks by Complexity Level (L1/L2/L3/L4) across recent sprints and current sprint.
  2. Highlight recurring bottlenecks (e.g., gate rework, missing env setup, oversized L4 tasks).
- **Output & Handoff:** Concise velocity/trend report and backlog/sizing recommendations for `@Cypher` / `@Morpheus`.
- **When Preconditions Are Missing / Recovery:** `agents/mouse/sprint_log.md` missing → initialize it with current sprint metrics.

### `*sm add <ID> <DESC>`
- **Inputs / Preconditions:** Multi-persona Bloop or ad-hoc work outside an active sprint phase (`*fix`, `*impl`, `*refactor`, `*deploy`, etc.); stable Task ID (e.g., `FIX-1`, `IMPL-1`, `REL-1`), owner, scope/boundaries, and verification check.
- **Steps:**
  1. **Check the board type first.** If `task.md` exists without a `bobp-board` fence (legacy), add the entry under `## Active Work / Bloobs` in `task.md` with its version 1 fence entry, per [legacy board](references/legacy-board.md). Do not create `agents/tasks/` files or an index, and skip step 2.
  2. Folder board: confirm the ID is unused (`bobp tasks`), then create `agents/tasks/adhoc/<ID>.md` from `_template_task_item.md`. If there is no `task.md` yet, first create the index with `"sprint": null`.
  3. Keep single-step trivial edits or quick Q&A off the board — only register work that crosses personas or phases.
- **Output & Handoff:** New task file (legacy: new `task.md` entry) + brief handoff in `CHAT.md` citing `<ID>` (`@Owner *<role-cmd> <ID>`).
- **When Preconditions Are Missing / Recovery:** Verification criteria or owner is unclear → ask the requesting persona or conductor for the missing owner/check before opening work.

### `*sm update <TASK> <CHANGE>`
- **Inputs / Preconditions:** Existing Task ID plus an approved plan, scope, guardrail, split, or verification change (e.g., from Morpheus `*lead guide`, Cypher `*pm update`, Switch triage, or owner direction).
- **Steps:**
  1. Confirm the change respects role boundaries (product scope changes come from Cypher/owner; architecture/guardrail changes from Morpheus; security requirements from Switch).
  2. Edit `<ID>.md` (or its `phase.md` / `sprint.md` for shared criteria), splitting into new files if ownership or complexity levels diverge, and update the handoff fence when the workflow changes.
  3. Post a concise change notice in `CHAT.md` naming `<TASK>` and what changed so active owners re-read their files.
- **Output & Handoff:** Updated files + `@Owner` handoff citing `<TASK>`.
- **When Preconditions Are Missing / Recovery:** `<TASK>` does not exist → register it via `*sm add` instead of editing informally in chat.

### `*sm assign <TASK> <OWNER>`
- **Inputs / Preconditions:** Task ID and target persona matching the required role skill.
- **Steps:**
  1. Verify the target persona owns the required skill boundary (e.g., Neo=`swe`, Tank=`devops`, Trin=`qa`, Switch=`sec`, Morpheus=`lead`, Cypher=`pm`, Oracle=`doc`, Smith=`user`, Bob=`prompt`).
  2. Update the Owner field in the task file (move a backlog file to the phase or `adhoc/` and give it a fence) and post the assignment handoff in `CHAT.md`.
- **Output & Handoff:** Updated task file + `@Owner` handoff.
- **When Preconditions Are Missing / Recovery:** Requested owner is outside the role boundary → recommend the correct specialist persona instead.

### `*sm review`
- **Inputs / Preconditions:** End of phase or Sprint Stage 3 Closeout.
- **Steps:**
  1. Verify every phase task, UAT gate, Switch security gate, Morpheus code review, Tank `sdlc-check`, Oracle rubric check, and Smith `*user test` approval is recorded.
  2. Collect concise team retrospective notes (what worked, what dragged, concrete process action for Bob/Oracle).
  3. Update `agents/mouse/sprint_log.md` with Sprint summary, complexity tally, and retro highlights.
  4. At sprint close (after Cypher's launch), run Sprint Close.
- **Output & Handoff:** Post retro/closeout readiness to `CHAT.md` and hand off to `@Cypher *pm review` / `*pm launch`.
- **When Preconditions Are Missing / Recovery:** Missing closeout artifact or unapproved gate → list exact missing items and hold sprint close.

## Sprint Close
1. Move every unchecked task of the sprint to `agents/tasks/backlog/`, keeping its ID and adding any phase constraint it still needs to `backlog/phase.md`.
2. Move checked `adhoc/` tasks into `agents/tasks/<sprint>/adhoc/`.
3. Move the sprint folder to `docs/sprints/<sprint>/`.
4. Set the index `sprint` to `null`, then run `bobp chat-report` as today (skip if Oracle already archived this sprint).

If the board is legacy, archive it to `docs/sprints/TASK_SPRINT<N>.md` and convert it per [legacy board](references/legacy-board.md).
