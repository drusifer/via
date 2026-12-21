---
name: pack
description: Pack active persona and workspace state before clearing LLM context. Use when approaching context limits or before switching personas (/pack or *pack) to save state.md and post a CHAT.md checkpoint before /clear and /unpack.
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Packs the active agent persona and workspace state before clearing or resetting LLM context (never use `/compact`).

TLDR:
    Invoked via `/pack`, `*pack` (legacy aliases: `*prep-clear`, `*checkpoint`), or before `/clear`.
    Never use `/compact` — compaction degrades loaded skills and breaks active threads. Standard workflow: `/pack` → `/clear` → `/unpack` (or `*unpack`).
    Conductor relay: when the conductor gets a pack signal (the Stop hook or `/pack`), it first relays `/pack` to EVERY warm persona subagent recorded at `bob-init` (resume each via SendMessage), waits for all to report, verifies, then packs itself last. Hooks cannot reach subagents, and warm subagent IDs do not survive `/clear`.
    Hard rule: `state.md` is the ONLY memory that survives context overflow, `/clear`, or session restarts.
    Reconciles in-flight work, writes Context, Current Task, and exact cold-start recovery plan in `## Next Steps` of `agents/[persona]/state.md`.
    Logs checkpoint to `agents/CHAT.md`, confirms memory is saved, and signals user to run `/clear` then `/unpack` (or `*unpack`).

# Bob Protocol — Context Pack Skill (`pack`)

## Triggers

`/pack`, `*pack` (legacy aliases: `*prep-clear`, `*checkpoint`, `*chat prep-clear`)

## Requires

`bob-protocol`, `chat`, `unpack`

## Overview

In LLM-driven development, context windows are ephemeral. Running `/clear`, hitting session timeouts, or restarting a harness wipes conversational memory. **Never use `/compact`** — compaction degrades loaded Bob Protocol skills and breaks active work threads (and is actively blocked by `bobp block-compact` hooks).

The `pack` skill provides a standardized, zero-loss checkpoint routine. It guarantees that all working memory, in-flight decisions, and recovery instructions are safely persisted to disk before context is cleared, enabling fast cold-start recovery via the `unpack` skill (`/unpack` or `*unpack`).

---

## When to Run `pack`

1. **Before Manual Context Clear**: When the user plans to run `/clear`.
2. **Low Context / Approaching Saturation**: Proactively warn the user when context starts running low (e.g., >60–70% token usage) so they can run `/pack` → `/clear` → `/unpack` before hitting limits.
3. **Session Interruption**: When ending a work session or handing off work to another session/machine.
4. **Task Milestones**: After completing a major task or phase to establish a clean restore point.

---

## Checkpoint Lifecycle

```mermaid
flowchart TD
    Trigger["Trigger: /pack, *pack, or Stop-hook pack signal"] --> Roster{"Conductor with warm persona roster?"}
    Roster -- "Yes" --> Relay["R1-R4. Relay /pack to every warm persona, wait, verify (Conductor Relay)"]
    Relay --> Step1
    Roster -- "No / persona subagent" --> Step1["1. Identify Active Persona & Task State"]
    Step1 --> Step2["2. Reconcile Completed vs Pending Subtasks"]
    Step2 --> Step3["3. Update agents/[persona]/state.md"]
    Step3 --> Sub3a["Context: Key findings, decisions, file paths"]
    Step3 --> Sub3b["Current Task: Progress %, checked-off items"]
    Step3 --> Sub3c["Next Steps: Step-by-step cold-start unpack plan"]
    Sub3c --> Step4["4. Check Working Tree Status (git status)"]
    Step4 --> Step5["5. Post Checkpoint to agents/CHAT.md"]
    Step5 --> Step6["6. Signal User: Run /clear then /unpack (or *unpack)"]
```

---

## Step-by-Step Procedure

### 1. Identify Active Persona
Determine which persona is currently executing work:
- If a specialist is active (e.g. **Neo** mid-implementation, **Trin** mid-testing, **Morpheus** mid-architecture): that persona writes their own checkpoint.
- If between tasks or coordinating sprints: **Mouse** (`*sm`) or **Bob** (`*prompt`) handles the checkpoint.

### 2. Flush Working Memory to `agents/[persona]/state.md`
Update the active persona's single state file (`agents/[persona]/state.md`, following `agents/templates/_template_state.md` and its `STATE` check) across all three mandatory sections:

#### A. `## Context`
- Record all critical discoveries, architectural constraints, API contracts, or bug root causes identified during the session.
- Document exact file paths, modified symbols, and non-obvious dependencies so the unpacked agent does not need to re-read the entire codebase.

#### B. `## Current Task`
- Set `Status`: `In Progress` or `Completed`.
- Update checklist:
  ```markdown
  ### Progress
  - [x] Subtask completed in this session
  - [x] Another completed item
  - [ ] Next subtask awaiting execution
  ```
- Document any active blockers or pending Oracle consultations.

#### C. `## Next Steps` (CRITICAL)
- **The Cold-Start Unpack Plan**: Write this section under the assumption that the agent reading it will have ZERO memory of previous conversation turns.
- Provide concrete, immediate recovery instructions:
  - Exact file to open
  - Exact command or make target to execute
  - Specific test or verification criterion

### 3. Check Workspace Status
Inspect git status:
- If there are unstaged or uncommitted changes, explicitly list them in `agents/[persona]/state.md` under `## Context` or `## Next Steps` so the next session knows what was left modified.

### 4. Post Checkpoint to `agents/CHAT.md`
Post a concise checkpoint message (under 512 chars) with the reason why:
```bash
bobp chat "Checkpoint saved in agents/<persona>/state.md. Next: <action>. Ready for /clear; restore with /unpack (or *unpack)." --persona <Persona> --cmd checkpoint
```

### 5. Confirm to User
Provide clear, actionable confirmation in the terminal/chat UI:
1. Confirm that `agents/[persona]/state.md` has been flushed and saved.
2. Confirm that `agents/CHAT.md` has recorded the checkpoint.
3. Explicitly inform the user:
   > **State packed.** Run `/clear` now (never `/compact`), then run `/unpack` (or `*unpack`) to pick up immediately from `## Next Steps`.

---

## Conductor Relay (Pack Every Warm Persona)

The Stop hook (`bobp block-compact --on-stop`) and `/pack` reach only the main conversation, never subagents, and warm subagent IDs do not survive `/clear`. A persona that was not packed leaves stale `state.md`, so `/unpack` restores stale context. The conductor therefore relays the signal; subagents never relay to each other (no nesting).

1. **R1. Relay to the roster**: Take the persona subagent IDs recorded at `bob-init` (Mode A, "Record & Reuse Subagent IDs"). Resume **every** one (SendMessage, in parallel) with: "Run /pack now: update `agents/<persona>/state.md` Context, Current Task, and cold-start Next Steps, then post your own `bobp chat ... --cmd checkpoint`." Do not skip personas that look idle.
2. **R2. Wait for all reports**: Each persona replies when packed. A persona that only warm-booted and did no work replies "nothing to pack" and posts no checkpoint.
3. **R3. Verify**: For each persona that did work, confirm `agents/<persona>/state.md` has a fresh mtime and `agents/CHAT.md` holds one `*checkpoint` post from it. Re-ping any that failed; do not clear over a missing checkpoint.
4. **R4. Pack the conductor last**: Run Steps 1-5 below for the conductor's own state (usually Bob or Mouse), so its checkpoint reflects the roster results.
5. **Then signal the user**: `/clear`, then `/unpack`. Stale or missing checkpoints are named in the confirmation.

**No roster** (harness without resumable subagents, quiet start, or a persona subagent receiving `/pack`): skip R1-R3 and pack only the active persona via Steps 1-5.

---

## Examples

### Example: Neo Packing Context Mid-Refactor
```bash
# 1. Neo updates agents/neo/state.md with current progress and cold-start unpack steps
# 2. Neo logs checkpoint:
bobp chat "Refactor phase 1 done; AST parser tests passing. Packed state.md. Next: phase 2 visitor pattern. Ready for /clear; restore with /unpack." --persona Neo --cmd checkpoint
```

### Example: Trin Packing Context Before Full UAT
```bash
# 1. Trin updates agents/trin/state.md with test matrix results
# 2. Trin logs checkpoint:
bobp chat "Unit tests 100% green. Packed state.md. Next: execute integration UAT suite against mock API. Ready for /clear; restore with /unpack." --persona Trin --cmd checkpoint
```

---

## Invariants & Rules

1. **Never Clear Blindly**: Never prompt or tell the user to `/clear` without writing `state.md` first.
2. **Never Use `/compact`**: Compaction degrades loaded skills and breaks active work threads. Always direct the user to `/pack` → `/clear` → `/unpack` (or `*unpack`), and proactively warn them when context gets low.
3. **Explicit Next Steps**: `## Next Steps` must never be left vague (e.g., "continue working"). It must specify the exact next action.
4. **Bounded Testing**: Do NOT run full test suites during `pack` unless validating a fix right before checkpointing. Keep `pack` fast and focused on memory persistence.
