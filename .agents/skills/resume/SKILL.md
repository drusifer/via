---
name: resume
description: Fast cold-start recovery after /prep-clear and /clear (or a session restart). Use when invoking /resume or *resume to reload the last active persona's checkpoint from agents/CHAT.md and state.md and continue immediately without fresh-session greetings or startup overhead.
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Restores the last active persona's checkpoint after `/prep-clear` → `/clear` (or a session restart) and resumes in-flight work immediately.

TLDR:
    Invoked via `/resume` or `*resume`.
    Read `agents/CHAT.md` tail (last 10–20 messages) + `agents/PROJECT.md` + `agents/<persona>/state.md`.
    Post `bobp chat "Resuming <task> from last session." --persona <Name> --cmd resume` and continue directly from `## Next Steps`.
    Skip fresh-session greetings, Quick Reference Card, completed items, and full test runs.
    If no checkpoint/handoff is found, say what was checked and ask the user what to pick up (or hand off to `init`) — never guess or run stale work.

# Bob Protocol — Cold-Start Resume Skill (`resume`)

## Triggers

`/resume`, `*resume`

## Requires

`bob-protocol`, `chat`, `prep-clear`

## Overview

Bob Protocol disables harness compaction (`/compact`), because compacting degrades loaded skills and breaks active work threads. Instead, low-context sessions reset cleanly via **`/prep-clear` → `/clear` → `/resume`**.

This skill owns the `/resume` step: fast, deterministic cold-start recovery straight into `## Next Steps`, with zero fresh-session greeting or Quick Reference Card overhead.

---

## Step-by-Step Procedure

### 1. Inspect Recent Team Chat (`agents/CHAT.md`)
Read the tail (last 10–20 messages) of `agents/CHAT.md` to locate the most recent `*checkpoint` (from `/prep-clear`) or pending handoff, and identify:
- The **active persona** (`<persona>`), and
- The **in-flight task** or pending command.

### 2. Load Project Facts & Persona State
1. Read `agents/PROJECT.md` for project stack, commands, working rules, and do-not-touch boundaries.
2. Read `agents/<persona>/state.md` (`## Context`, `## Current Task`, `## Next Steps`).
3. If `agents/<persona>/state.md` notes uncommitted files or a branch check in `## Next Steps`, inspect `git status --short` as directed so concurrent or checkpointed edits are preserved.

### 3. Announce Resume
Post a concise resume entry to `agents/CHAT.md`:
```bash
bobp chat "Resuming <task> from last session." --persona <Name> --cmd resume
```

### 4. Continue Directly from `## Next Steps`
- Execute directly from `## Next Steps` in `agents/<persona>/state.md`.
- Do **not** re-run steps already marked `[x]` in `## Current Task`.
- Do **not** post fresh-session greetings, display the Quick Reference Card, or run full test suites (`bobp make test`) on startup unless `## Next Steps` explicitly calls for validating a pending change.
- When context starts getting low again, proactively warn the user so they can run `/prep-clear` → `/clear` → `/resume` (never `/compact`).

---

## Empty or Missing Checkpoint Fallback

If **any** of the following is true:
- `agents/CHAT.md` is missing, unreadable, or contains no recent `*checkpoint` or active handoff; OR
- The referenced `agents/<persona>/state.md` is missing, unreadable, or has no actionable `## Next Steps`;

**Do NOT guess, invent work, or re-run stale completed tasks.** Instead:
1. Explicitly tell the user what you checked (for example, `agents/CHAT.md` and `agents/<persona>/state.md`) and state clearly that no active checkpoint or pending handoff was found.
2. Ask: *"I'm resuming — what should I pick up?"* — or offer to run fresh-session initialization via `.agents/skills/init/SKILL.md` (`*init`).

---

## Example

- **Request:** User runs `/clear` after `/prep-clear`, then types `/resume`.
- **Action:** Read the last 15 messages of `agents/CHAT.md` (finding Neo's `*checkpoint`), read `agents/PROJECT.md` and `agents/neo/state.md`, and run `bobp chat "Resuming Phase 2 Task 2.2 from last session." --persona Neo --cmd resume`.
- **Result:** Neo picks up immediately at step 1 of `## Next Steps` in `agents/neo/state.md` without greetings, Quick Reference Card, or redundant test runs.
- **Completion check:** Resume entry is recorded in `agents/CHAT.md`, completed subtasks were not repeated, and work continues from the exact checkpointed step.

---

## Hard Rules & Invariants

1. **Fast Cold Start**: Skip fresh-session greetings, Quick Reference Card, and unrequested full test suites.
2. **Never Guess on Missing State**: If no clear checkpoint exists in `agents/CHAT.md` or `state.md`, report what was checked and ask the user (or hand off to `init`).
3. **Never Use `/compact`**: Compaction degrades loaded skills and breaks active threads. Always use `/prep-clear` → `/clear` → `/resume`, and warn the user proactively when context runs low.
