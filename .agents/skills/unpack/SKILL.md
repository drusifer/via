---
name: unpack
description: Fast cold-start recovery after /pack and /clear (or a session restart). Use when invoking /unpack or *unpack to reload the last active persona's checkpoint from agents/CHAT.md and state.md and continue immediately without fresh-session greetings or startup overhead.
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Restores the last active persona's checkpoint after `/pack` → `/clear` (or a session restart) and continues in-flight work immediately.

TLDR:
    Invoked via `/unpack` or `*unpack` (legacy alias: `*resume`).
    Step 0 (always first, conductor included): read root `AGENTS.md` in full, since a cleared session has lost it.
    Read `agents/CHAT.md` tail (last 10–20 messages) + `agents/PROJECT.md` + `agents/<persona>/state.md`.
    Post `bobp chat "Unpacking <task> from last session." --persona <Name> --cmd unpack` and continue directly from `## Next Steps`.
    Skip fresh-session greetings, Quick Reference Card, completed items, and full test runs.
    If no checkpoint/handoff is found, say what was checked and ask the user what to pick up (or hand off to `bob-init`) — never guess or run stale work.

# Bob Protocol — Cold-Start Unpack Skill (`unpack`)

## Triggers

`/unpack`, `*unpack` (legacy alias: `*resume`)

## Requires

`bob-protocol`, `chat`, `pack`

## Overview

Bob Protocol disables harness compaction (`/compact`), because compacting degrades loaded skills and breaks active work threads. Instead, low-context sessions reset cleanly via **`/pack` → `/clear` → `/unpack`**.

This skill owns the `/unpack` step: fast, deterministic cold-start recovery straight into `## Next Steps`, with zero fresh-session greeting or Quick Reference Card overhead.

---

## Step-by-Step Procedure

### 0. Load the Operating Rules (ALWAYS BEFORE EVERYTHING)
Read root `AGENTS.md` in full; `/clear` dropped it. This is the **conductor's own rulebook**, not just the personas'. Do not copy its rules here. The ones the conductor most often breaks:
- **Automation First**: run project tasks with `bobp make <target>` only, never bare `make` or uncaptured shell commands.
- **Edit with tools**: change files with Edit/Write, never `sed -i`, `awk`, `perl -pi`, or shell redirects/heredocs.
- **Bounded Testing**: run tests only for code that changed, quiet and targeted (`bobp make test-q`).
- **Delegate persona work**: the conductor routes; warm persona subagents do the persona's work.

### 1. Inspect Recent Team Chat (`agents/CHAT.md`)
Read the tail (last 10–20 messages) of `agents/CHAT.md` to locate the most recent `*checkpoint` (from `/pack`) or pending handoff, and identify:
- The **active persona** (`<persona>`), and
- The **in-flight task** or pending command.

### 2. Load Project Facts & Persona State
1. Read `agents/PROJECT.md` for project stack, commands, working rules, and do-not-touch boundaries.
2. Read `agents/<persona>/state.md` (`## Context`, `## Current Task`, `## Next Steps`).
3. If `agents/<persona>/state.md` notes uncommitted files or a branch check in `## Next Steps`, inspect `git status --short` as directed so concurrent or checkpointed edits are preserved.

### 3. Announce Unpack
Post a concise unpack entry to `agents/CHAT.md`:
```bash
bobp chat "Unpacking <task> from last session." --persona <Name> --cmd unpack
```

### 4. Continue Directly from `## Next Steps`
- Execute directly from `## Next Steps` in `agents/<persona>/state.md`.
- Do **not** re-run steps already marked `[x]` in `## Current Task`.
- Do **not** post fresh-session greetings, display the Quick Reference Card, or run full test suites (`bobp make test`) on startup unless `## Next Steps` explicitly calls for validating a pending change.
- When context starts getting low again, proactively warn the user so they can run `/pack` → `/clear` → `/unpack` (never `/compact`).

---

## Empty or Missing Checkpoint Fallback

If **any** of the following is true:
- `agents/CHAT.md` is missing, unreadable, or contains no recent `*checkpoint` or active handoff; OR
- The referenced `agents/<persona>/state.md` is missing, unreadable, or has no actionable `## Next Steps`;

**Do NOT guess, invent work, or re-run stale completed tasks.** Instead:
1. Explicitly tell the user what you checked (for example, `agents/CHAT.md` and `agents/<persona>/state.md`) and state clearly that no active checkpoint or pending handoff was found.
2. Ask: *"I'm unpacking — what should I pick up?"* — or offer to run fresh-session initialization via `.agents/skills/bob-init/SKILL.md` (`/bob-init` or `*init`).

---

## Example

- **Request:** User runs `/clear` after `/pack`, then types `/unpack`.
- **Action:** Read the last 15 messages of `agents/CHAT.md` (finding Neo's `*checkpoint`), read `agents/PROJECT.md` and `agents/neo/state.md`, and run `bobp chat "Unpacking Phase 2 Task 2.2 from last session." --persona Neo --cmd unpack`.
- **Result:** Neo picks up immediately at step 1 of `## Next Steps` in `agents/neo/state.md` without greetings, Quick Reference Card, or redundant test runs.
- **Completion check:** Unpack entry is recorded in `agents/CHAT.md`, completed subtasks were not repeated, and work continues from the exact checkpointed step.

---

## Hard Rules & Invariants

1. **Fast Cold Start**: Skip fresh-session greetings, Quick Reference Card, and unrequested full test suites.
2. **Never Guess on Missing State**: If no clear checkpoint exists in `agents/CHAT.md` or `state.md`, report what was checked and ask the user (or hand off to `bob-init`).
3. **Never Use `/compact`**: Compaction degrades loaded skills and breaks active threads. Always use `/pack` → `/clear` → `/unpack`, and warn the user proactively when context runs low.
