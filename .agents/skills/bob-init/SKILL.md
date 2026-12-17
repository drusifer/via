---
name: bob-init
description: Initialize a fresh BobProtocol session (/bob-init, *init, *bob-init) with parallel team warm-boot of persona subagents, or hand off post-clear recovery (/unpack, *unpack) to the standalone unpack skill. Use when starting a fresh session to verify setup, read team chat and project facts, warm-boot personas, and post readiness.
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Formalizes the initialization, parallel team warm-boot, and session resume procedure across all supported AI harnesses.

TLDR:
    Invoked via `/bob-init`, `*init`, `*bob-init`, `*startup`, `/bob-protocol init` (or delegates `/unpack` / `*unpack` to `.agents/skills/unpack/SKILL.md`). Named `bob-init` to avoid colliding with built-in `/init` slash commands in Claude Code, Codex CLI, and Gemini CLI.
    Fresh session (Mode A): read CHAT.md & PROJECT.md, update `agents/bob/state.md`, post ready status and start-of-day prompt as Bob, then parallel warm-boot all persona subagents (on harnesses supporting resumable subagents) so each loads its role skill + state.md, posts its own genuine greeting, and stays warm for reuse. Fall back to a lightweight single-call greeting on harnesses without subagent resume (or skip greeting on quiet start). Display quick reference and wait for user direction.
    Cold start recovery (Mode B): delegate directly to `.agents/skills/unpack/SKILL.md` (`/unpack` or `*unpack`) so recovery skips fresh-session greetings and quick-reference overhead.
    Hard rule: Rapid Startup — NEVER run full test suites on init. Never auto-execute tasks without user direction. Never use `/compact`; use `/pack` → `/clear` → `/unpack`.

# Bob Protocol — Initialization & Startup Skill (`bob-init`)

## Requires

`bob-protocol`, `chat`, `bob-tools`, `pack`, `unpack`

## Overview

The `bob-init` skill governs the entry lifecycle for any AI agent entering a BobProtocol workspace. It guarantees that working memory, project setup (`.agents/skills/` and root `AGENTS.md`), team chat context, project facts, and warm persona subagents are reconciled consistently across supported Agent Skills harnesses without colliding with built-in `/init` commands.

---

## Triggers & Invocations

| Trigger / Command | Context | Primary Handler |
| :--- | :--- | :--- |
| `/bob-init`, `*init`, `*bob-init`, `/bob-protocol init` | Explicit session startup command | **Bob** (`*prompt`) |
| `*startup`, `*chat init` | Natural or chat-directed start | **Bob** (`*prompt`) |
| `/unpack`, `*unpack` (legacy: `*resume`) | Explicit context-clear or session restart | Delegates to `.agents/skills/unpack/SKILL.md` |
| `@<Persona>`, or a request for the persona subagent by name | Direct persona invocation | Target persona |

---

## The Initialization Lifecycle

```mermaid
flowchart TD
    Start["Startup / Invocation Trigger"] --> Step1["1. Log User Request to CHAT.md"]
    Step1 --> Step2["2. Check Setup (agents/PROJECT.md)"]
    Step2 --> Step3["3. Read CHAT.md (last 10-20 messages) & PROJECT.md"]
    Step3 --> Branch{"Handoff or Active Work Pending?"}
    Branch -- "No (Fresh Session)" --> ModeA["Mode A: Fresh Session (Bob)"]
    ModeA --> StepA1["Update agents/bob/state.md & Post Ready + Prompt"]
    StepA1 --> WarmCheck{"Resumable Subagents & Not Quiet?"}
    WarmCheck -- "Yes" --> WarmBoot["Parallel Warm-Boot: Spawn All Persona Subagents"]
    WarmBoot --> RecordIDs["Record Subagent IDs (Reuse Warm Subagents)"]
    WarmCheck -- "No (Fallback / Quiet)" --> Fallback["Single-Call Greeting (or Skip if Quiet)"]
    RecordIDs --> StepA3["Display Quick Reference Card"]
    Fallback --> StepA3
    StepA3 --> WaitUser["Wait for User Direction"]
    Branch -- "Yes (Mid-Task Unpack)" --> ModeB["Mode B: Delegate to unpack skill (.agents/skills/unpack/SKILL.md)"]
    ModeB --> Unpack["Fast Cold-Start Recovery from ## Next Steps"]
```

---

## Step-by-Step Procedure

### 1. Log Request (ALWAYS FIRST)
Any explicit slash command or invocation message must immediately be recorded to `agents/CHAT.md`:
```bash
bobp chat "<user request>" --persona User --cmd request
```
*Note for Direct Invocations*: If invoked directly as a persona (an `@neo` mention, or running as its subagent), immediately log entry:
```bash
bobp chat "Activating persona <Name> via harness invocation." --persona <Name> --cmd init
```

### 2. Check Project Setup
Skills are real directories in `.agents/skills/` and persona memory stays in `agents/<persona>/`. If either is missing, or `agents/PROJECT.md` does not exist, ask the user to run `bobp update <project>`.

### 3. Load Context & Project Facts
1. **Read `agents/CHAT.md`**: Inspect the last 10–20 messages (at the end of the file) to understand team history, recent commits, and active assignments.
2. **Read `agents/PROJECT.md`**: the project's stack, commands, working rules and what not to touch.

### 4. Branch on Session State

#### Mode A — Fresh Session (Parallel Team Warm-Boot)
When starting a new session or after a sprint/task has completed:

1. **Adopt Bob (`*prompt`) & Announce Readiness**:
   - The conductor adopts **Bob** as protocol steward and team coordinator.
   - Update `agents/bob/state.md` to reflect the initialized state.
   - Post readiness and Bob's start-of-day prompt to `agents/CHAT.md`:
     ```bash
     bobp chat "Bob Protocol initialized. Team ready." --persona Bob --cmd ready
     bobp chat "Good morning, team! What is your favorite part of your job? Why: a quick check-in starts the day together." --persona Bob --cmd greeting
     ```

2. **Parallel Team Warm-Boot** (on harnesses that support resumable subagents — Claude Code, Codex CLI, Antigravity — unless the user asks for a quiet start):
   - Spawn all persona subagents (every folder under `agents/` with a `state.md`, so new personas are included automatically) **in parallel**.
   - Brief each persona subagent to:
     1. Skip full `bob-init` (it is a persona subagent).
     2. Load its own persona definition, its role skill (`.agents/skills/<role>/SKILL.md`), `agents/PROJECT.md`, and its own `agents/<persona>/state.md`.
     3. Post **its own genuine start-of-day greeting** to `agents/CHAT.md` (under 512 characters, in character, truthful to what the persona actually does, varying from the last greeting visible in `CHAT.md`, with a brief *why*):
        ```bash
        bobp chat "<favorite part, in character>. Why: <one-line reason>." --persona <Name> --cmd greeting --to all
        ```
     4. Return ready/idle without performing any project work.
   - **Record & Reuse Subagent IDs**: The conductor records each persona's subagent ID (`agentId` / `conversationId`) and **resumes** that warm subagent whenever work routes to that persona. Start a fresh subagent for a persona only after it runs `/pack` due to low context (then invoke `/unpack` in the new subagent).

3. **Fallback on Harnesses Without Subagent Resume (or Quiet Start)**:
   - On harnesses without resumable subagents (e.g., Gemini CLI), do **not** spawn non-reusable subagents. Instead, fall back to the lightweight single-call greeting: post one short in-character `bobp chat` reply per persona (drawn from each persona's definition, without loading every `state.md`) in a single shell call.
   - If the user asks for a **quiet start**, skip the start-of-day greeting (and warm-boot greeting posts) entirely.

4. **Present the Quick Reference Card** (see below).

5. **HALT and WAIT**: Do NOT auto-execute tasks. Wait for explicit user instruction. If `bob-init` ran automatically at session start and the user's first message already asks for work, continue with that request instead (resuming the warm persona subagent(s) as needed).

#### Mode B — Cold Start Recovery (Unpacking Mid-Task)
When invoked with `/unpack` or `*unpack` (or legacy `*resume`), or when `agents/CHAT.md` shows an active checkpoint/handoff from `/pack` + `/clear`:
- **Delegate directly to `.agents/skills/unpack/SKILL.md`** and follow its fast cold-start recovery procedure (including its empty-checkpoint fallback if state is missing).
- Skip Mode A's fresh-session greeting, parallel warm-boot, and Quick Reference Card.

---

## Hard Rules & Invariants

1. **Rapid Startup (CRITICAL)**: Do **NOT** run full test suites (`bobp make test`) or heavy builds on startup unless explicitly requested by the user or validating recent code modifications. Rapid startup avoids wasting context and compute.
2. **No Unrequested Work**: Never begin modifying code, drafting stories, or executing tasks during `bob-init` without explicit user direction. The start-of-day greeting and warm-boot context load are read/chat-only and do not count as project work.
3. **State Management**: Every persona activated during startup must load its `state.md` upon entry and save `state.md` upon exit from any work task.

---

## Quick Reference Card

### Bloop Workflow Loops
```
*fix <bug>           → Neo fix → Trin UAT → Morpheus review
*impl <feature>      → Neo impl → Trin UAT → Switch security review → Morpheus review
*qa <thing>          → Trin test → Morpheus review
*review <thing>      → Morpheus review → Trin (if needed)
*plan sprint         → Cypher → Smith gate → Morpheus → Smith gate → Switch → Mouse
```

### Team Routing & Personas
```
*chat <message>                      # Auto-select persona
*chat @<Persona> *<command> <args>   # Direct invocation
@<Persona> <message>                 # Gemini-style direct invocation
```

| Persona | Role | Triggers | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **Neo** | Senior SWE | `*swe impl`, `*swe fix`, `*swe test` | Code changes, bug fixes, refactoring |
| **Morpheus** | Tech Lead | `*lead arch`, `*lead decide` | Architecture, technical decisions, ADRs |
| **Trin** | QA Guardian | `*qa test`, `*qa verify`, `*qa review` | Test execution, quality gates, UAT |
| **Oracle** | Knowledge Officer | `*ora ask`, `*ora record`, `*ora groom` | Lessons, documentation, research spikes |
| **Mouse** | Scrum Master | `*sm status`, `*sm plan`, `*sm blocked` | Task board, sprint tracking |
| **Cypher** | Product Manager | `*pm story`, `*pm doc`, `*pm assess` | User stories, requirements |
| **Smith** | HCI / UX Advocate | `*user review`, `*user test`, `*user approve` | Review rubrics, acceptance gates |
| **Tank** | DevOps Engineer | `*devops deploy`, `*devops infra`, `*devops sdlc` | Environment hygiene, CI/CD, SDLC |
| **Switch** | Security Engineer | `*sec review`, `*sec threat`, `*sec deps` | Security reviews, threat models, dependency audits |
| **Bob** | Prompt Engineer | `*prompt`, `*reprompt`, `*learn`, `/bob-init` | Skills, agent prompts, protocol maintenance |
