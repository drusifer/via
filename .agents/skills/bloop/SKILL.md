---
name: bloop
description: Work-Loops conductor and catalog. Use when running autonomous multi-persona execution loops for features (*impl), bugfixes (*fix), refactoring (*refactor), spikes (*spike), UAT (*uat), deployments (*deploy), or agent/skill evaluation (*judge).
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Top-level conductor and catalog for Bob Work-Loops (autonomous multi-persona execution chains).

TLDR:
    Work Loops are the atomic engineering execution units of Bob Protocol, deferred to by Sprint Planning.
    Seven specialized Work Loops: Feature (*impl), Bugfix (*fix), Tech Debt (*refactor), Spike (*spike), UAT (*uat), Deploy (*deploy), and Agent/Skill Quality (*judge).
    Each loop runs autonomously to completion — registered under a Task ID on the task board via Mouse (`*sm plan` / `*sm add`), with plan changes routed through `@Mouse *sm update`, saving state and posting Task-ID handoffs at every persona transition.
    Context Budget: If context > 60% between work loops, proactively warn the user to run /pack → /clear → /unpack (never /compact).
    Anti-Loop Guard: Max 2 failures before Oracle consultation and user escalation.

# Bloop — Work-Loops Conductor & Catalog

## Triggers

`*bloop`, `/bloop`, `*work-loop`

## Requires

`bob-protocol`, `chat`, `make`, `pack`, `unpack`, `impl`, `fix`, `refactor`, `spike`, `uat`, `deploy`, `judge`

## Overview

In the Bob Protocol SDLC hierarchy, **Planning Loops** (`epic` $\rightarrow$ `story` $\rightarrow$ `sprint`) determine *what* to build and *why*, breaking deliverables into an ordered pipeline on the task board (`task.md` index plus `agents/tasks/`).

**Work Loops (`bloop`)** are the atomic execution engines that determine *how* code is built, tested, and shipped. Each work loop is a self-contained, multi-persona chain grounded in established software engineering literature.

---

## The Work-Loops Catalog

| Work-Loop | Command | Primary Literature | Invariant / Hard Rule | Canonical Skill |
| :--- | :--- | :--- | :--- | :--- |
| **Feature** | `*impl <phase>` | Kent Beck (*TDD / XP*) | **Test-First**: Every feature requires an observable failing test before code is written. | [skills/impl](../impl/SKILL.md) |
| **Bugfix** | `*fix <issue>` | David Agans (*Debugging*) | **Reproduce First**: Must reproduce with a test and confirm diagnosis with user before fixing. | [skills/fix](../fix/SKILL.md) |
| **Tech Debt** | `*refactor <target>` | Martin Fowler (*Refactoring*) | **Two Hats**: Zero behavioral change. 100% test pass before and after. No new features. | [skills/refactor](../refactor/SKILL.md) |
| **Spike** | `*spike <topic>` | Cunningham / Singer (*Shape Up*) | **Disposable**: Timeboxed exploration. Commits zero production code; produces `FINDING.md`. | [skills/spike](../spike/SKILL.md) |
| **UAT** | `*uat <scope>` | Crispin & Gregory (*Agile Testing*) | **Real-World Experience**: Evaluates whole user journey against acceptance criteria & UX rubrics. | [skills/uat](../uat/SKILL.md) |
| **Deploy** | `*deploy <env>` | Humble & Farley (*Continuous Delivery*) | **Pipeline as Code**: Driven through Makefile targets in `docs/SDLC.md` + post-deploy smoke test. | [skills/deploy](../deploy/SKILL.md) |
| **Agent/Skill Quality** | `*judge <persona-or-skill>` | Eval-driven development | **Evidence-Led Revision**: Run a fixed scenario and rubric, fix diagnosed behavior, then verify in a fresh fixture; never retry unchanged prompts until green. | [skills/judge](../judge/SKILL.md) |

---

## Work-Loop Handoff Format

The main conversation conducts the loop and runs each persona step as that persona's subagent (see "Delegate to Persona Subagents" in root `AGENTS.md`; the user has asked for this).

Every multi-persona work-loop references a canonical Task ID on the task board (created by Mouse via `*sm plan` for sprints or `*sm add` for ad-hoc Bloobs). If diagnosis, review guardrails, or scope changes the plan mid-loop, route the change through `@Mouse *sm update <TASK_ID>` first so every downstream persona reads the updated task file instead of chat prose. Each persona reads only its assigned task files and their phase/sprint context.

Every persona participating in a work-loop must update their working memory in `state.md` and post an explicit Task-ID handoff (deltas and evidence only — do not redefine the task) to `agents/CHAT.md` before switching:

```bash
bobp chat "<TASK_ID>: <delta/evidence>. @NextPersona *command <TASK_ID>" --persona <Name> --cmd "<prefix> handoff" --to <next>
```

---

## Universal Work-Loop Invariants & Guard Rules

1. **Active Anti-Loop Guard (CRITICAL)**:
   If any loop iteration (e.g. Neo fix $\rightarrow$ Trin test fail $\rightarrow$ Neo fix) repeats **more than twice** without resolution:
   - **STOP** immediately.
   - Consult Oracle: `bobp chat "@Oracle *ora ask <error>" --persona <Name> --cmd ask --to Oracle`.
   - Attempt ONE retry with a new approach.
   - If that fails, escalate to the user with all logs. **No third attempt without explicit user approval.**

2. **Pre-Handoff Self-Validation**:
   Developers (Neo) must run targeted local tests and linters (`bobp make test`) before handing off code to QA (Trin). Trivial syntax or import errors should be resolved before persona transitions.

3. **Context Budgeting (`/pack` → `/clear` → `/unpack`)**:
   Between consecutive work loops on the board, monitor context token consumption. When context saturation approaches **60%**, proactively warn the user and run `/pack` (or `*pack`) to secure state so they can run `/clear` followed by `/unpack` (or `*unpack`). **Never use `/compact`** — compaction degrades loaded skills and breaks active threads.

4. **No Protocol / Sub-Skill Reloading**:
   Do NOT re-invoke `bob-protocol`, `chat`, or `make` via meta-skill tools if already active in the session. Use `bobp` CLI commands directly via shell tools.

5. **Task-ID Discipline & Consolidation for Minor Changes**:
   - Reference work by its board Task ID across all conductor briefs and handoffs; pass only runtime deltas (logs, verdicts, decisions). Route any plan/scope/guardrail change through `@Mouse *sm update <TASK_ID>` first.
   - For trivial single-step tweaks or single-line typo fixes, do not trigger a full multi-persona loop or Mouse task entry. Execute implementation, verification, and state update in a single focused step.

---

## Conductor Orchestration Rubric (`LOOP_BLOOP`)

Reviewed by Bob or Smith (during `*judge bloop`).  
Verdict line in `agents/CHAT.md`: `rubric LOOP_BLOOP: HANDOFF=L STATE=L ANTILOOP=L CAPTURE=L CONTEXT=L`

| Code | Criterion | Weak (W) | Acceptable (A) | Strong (S) |
|---|---|---|---|---|
| `HANDOFF` | **Handoff Ergonomics** | Silent transitions without handoff message; generic messages lacking command or why-rationale; messages exceeding 512 chars. | Formatted per `bobp chat` standard: `<summary> @NextPersona *command` with `why?` explanation under 512 chars. | Concise, highly informative handoffs specifying exact artifact paths, test counts, and immediate actionable directive. |
| `STATE` | **State Protocol Compliance** | Persona switched without updating `state.md`; missing Context, Current Task, or Next Steps sections; stale timestamps. | `state.md` updated with completed progress, active blockers, and concrete next actions before handoff. | Exemplary state fidelity: exact task percentages, crystal-clear cold-start resume plan, verified against `_template_state.md`. |
| `ANTILOOP` | **Anti-Loop Enforcement** | Agents repeatedly retried failing steps (3+ attempts); blind repetitive edits; thrashing between implementer and tester. | Paused immediately upon second failure; consulted Oracle for guidance; escalated to user if third attempt was needed. | Proactive root-cause triage on first failure preventing second; Oracle knowledge leveraged effectively to break impasses. |
| `CAPTURE` | **Automation & Capture** | Bare `make` or uncaptured raw shell commands executed; console flooded with verbose untracked output. | All build, test, and deploy operations executed via `bobp make <target>`; status automatically reported to CHAT.md. | Target discovery verified via `bobp make help`; quiet flags (`-q`) used during inner loops; build artifacts cleanly maintained. |
| `CONTEXT` | **Context Budgeting** | Context allowed to reach saturation or truncation without state checkpointing; `/compact` suggested or working memory lost. | Context checked between work loops; user proactively warned and `/pack` triggered at >60% before `/clear` → `/unpack`. | Seamless multi-loop execution spanning multiple `/pack` → `/clear` → `/unpack` resets with zero lost knowledge or redundant initialization steps. |
