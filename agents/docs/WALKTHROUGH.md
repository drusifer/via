# Building a Restaurant Reservation App with Bob Protocol: A Complete Walkthrough

Welcome to the **Bob Protocol** walkthrough. This guide takes you step-by-step through building a greenfield application from scratch — an automated CLI and API-driven restaurant reservation system called **TableCraft**.

You will learn how to initialize the protocol, coordinate with a specialized 10-persona AI team, execute strategic **Planning Loops**, drive quality through test-first **Work Loops**, and use **Brookhart Rubrics** to ensure production-grade software delivery.

---

## Table of Contents

1. [Mental Model: Personas, Loops, and Invariants](#1-mental-model-personas-loops-and-invariants)
2. [Step 0: Setup & Session Initialization](#step-0-setup--session-initialization)
3. [Step 1: Strategic Planning — The Epic Loop (`*plan epic`)](#step-1-strategic-planning--the-epic-loop-plan-epic)
4. [Step 2: Specification — The Story Loop (`*plan story`)](#step-2-specification--the-story-loop-plan-story)
5. [Step 3: Cadence & Task Board — The Sprint Loop (`*plan sprint`)](#step-3-cadence--task-board--the-sprint-loop-plan-sprint)
6. [Step 4: Tactical Execution — The Work Loops](#step-4-tactical-execution--the-work-loops)
   - [4.1 Feature Implementation Loop (`*impl`)](#41-feature-implementation-loop-impl)
   - [4.2 Context Checkpoint & Safe Reset (`/pack` → `/clear` → `/unpack`)](#42-context-checkpoint--safe-reset-pack--clear--unpack)
   - [4.3 Defect Diagnosis & Surgical Bugfix Loop (`*fix`)](#43-defect-diagnosis--surgical-bugfix-loop-fix)
   - [4.4 User Acceptance & Usability Loop (`*uat`)](#44-user-acceptance--usability-loop-uat)
7. [Step 5: Sprint Close & Knowledge Harvest](#step-5-sprint-close--knowledge-harvest)
8. [Summary & Key Takeaways](#summary--key-takeaways)

---

## 1. Mental Model: Personas, Loops, and Invariants

Instead of treating the AI as an undifferentiated chatbot writing code in a single prompt, Bob Protocol models a **complete agile software engineering organization**:

```mermaid
flowchart TD
    subgraph Planning ["Planning Loops (Strategic)"]
        Epic["*plan epic (Shape Up / Cagan)"] --> Story["*plan story (Patton / Cohn)"]
        Story --> Sprint["*plan sprint (The Scrum Guide)"]
    end

    subgraph Execution ["Work Loops (Tactical)"]
        Sprint --> TaskBoard["task.md index + agents/tasks/ (Ordered Work Loops)"]
        TaskBoard --> Impl["*impl (Beck TDD)"]
        TaskBoard --> Fix["*fix (Agans Debugging)"]
        TaskBoard --> Refactor["*refactor (Fowler Two-Hats)"]
        TaskBoard --> Spike["*spike (XP Prototyping)"]
        TaskBoard --> UAT["*uat (Crispin & Gregory)"]
        TaskBoard --> Deploy["*deploy (Humble & Farley CD)"]
    end

    subgraph Conductor ["Conductor & Governance"]
        Bloop["bloop (Work-Loops Conductor)"]
        AntiLoop["Active Anti-Loop Guard (2-failure limit)"]
        Pack["/pack (Context Budget Guard)"]
    end
```

### The 10 Specialist Personas

| Persona | Role | Prefix | Primary Focus |
|:---|:---|:---|:---|
| **Bob** | Prompt Engineer & System Custodian | `*prompt` | Skills, agent instructions, system initialization (`/bob-init`, `*init`) |
| **Cypher** | Product Manager | `*pm` | Business vision, problem framing, user stories, release launch |
| **Morpheus** | Tech Lead & Architect | `*lead` | Domain modeling, system architecture (`ARCH.md`), ADRs, code review |
| **Mouse** | Scrum Master | `*sm` | Sprint cadence, breaking stories into typed Work Loops, one file per task in `agents/tasks/` |
| **Neo** | Senior Software Engineer | `*swe` | Test-driven development (TDD), surgical bugfixing, refactoring |
| **Oracle** | Knowledge Officer | `*ora` | Lessons learned, knowledge base queries, documentation grooming |
| **Smith** | Expert User & UX Advocate | `*user` | Usability audits, ergonomics, review gates (STORIES, ARCH, UAT) |
| **Switch** | Security Engineer | `*sec` | Security reviews, threat models, build-time scans, dependency fixes |
| **Tank** | DevOps Engineer | `*devops` | SDLC governance (`docs/SDLC.md`), Makefile targets, CI/CD, deploys |
| **Trin** | QA Guardian & SDET | `*qa` | Quality strategy, test execution, regression sweeps, UAT verification |

---

## Step 0: Setup & Session Initialization

This walkthrough uses BobProtocol from the local source checkout so that it
matches the current `main` branch. From the root of that
checkout, create a new directory for your restaurant reservation app,
`tablecraft`:

```bash
uv init --name tablecraft tablecraft
cd tablecraft
uv add --editable ..
uv add --dev pytest
```

Scaffold the Bob Protocol framework into your project:

```bash
uv run bobp install .
```

`bobp install` places real skill directories in `.agents/skills/`, writes root
`AGENTS.md`, and creates the `agents/` workspace with seeded state files (no
symlinks are created). It also creates `agents/PROJECT.md`; fill in your project's facts there. `uv add`
creates `uv.lock`; commit it to make the environment reproducible. Run Bobp CLI
tools with `uv run bobp ...` unless the project's environment is activated.

### Starting Your Session

Open your agent harness (Claude Code, Codex, Gemini CLI, Cursor, Copilot, or Antigravity) and initialize the session:

```text
User: /bob-init
```

**Bob** checks the project setup (10 persona subagents, 34 skills under `.agents/skills/`), reads `agents/CHAT.md` and `agents/PROJECT.md`, posts that the team is ready, and prints the team quick reference:

```text
[bob]->[all] *ready*:
 Bob Protocol initialized. Team ready.
```

---

## Step 1: Strategic Planning — The Epic Loop (`*plan epic`)

We start by shaping the business initiative: **TableCraft — Real-Time Restaurant Reservations**.

### 1.1 Triggering the Epic Loop

```text
User: @Cypher *plan epic Restaurant Table Reservations
```

Grounded in Ryan Singer's *Shape Up* and Marty Cagan's *Inspired*, Cypher frames the problem, desired customer outcomes, appetite, and explicit boundaries:

1. **Cypher drafts `VISION.md`**:
   - **Problem**: Walk-in guests face unpredictable wait times; restaurant hosts struggle with manual seating paper charts and accidental double bookings.
   - **Appetite**: 1 sprint (fixed budget, variable scope).
   - **No-Gos (Out of Scope)**: Point-of-Sale (POS) integration, online payment processing, and SMS marketing. Focus strictly on real-time availability and conflict-free booking.

2. **Cypher hands off to Smith for Problem Validation**:
   ```bash
   uv run bobp chat "Epic shaped: problem framed with appetite. @Smith *user review epic" --persona Cypher --cmd "pm handoff" --to Smith
   ```

3. **Gate 1 — Smith Reviews Problem Formulation**:
   Smith confirms the problem statement reflects authentic diner and host pain points:
   ```bash
   uv run bobp chat "*user approve. Problem framing solves genuine dining friction. @Morpheus *lead arch epic" --persona Smith --cmd "user approve" --to Morpheus
   ```

4. **Morpheus models the Domain (`docs/DOMAIN.md`)**:
   Morpheus establishes the ubiquitous domain language and entity boundaries:
   - **Aggregates**: `Restaurant`, `Table` (capacity, status: Active/Inactive).
   - **Entities**: `Reservation` (id, guest_name, guest_contact, party_size, time_slot).
   - **Value Objects**: `TimeSlot` (start_time, duration), `PartySize` (1..12).
   - **Domain Invariants**:
     - *No Overbooking*: A table cannot have overlapping time slots.
     - *Capacity Constraint*: `PartySize <= Table.capacity`.

5. **Technical De-risking via Spike**:
   Morpheus notices a potential rabbit hole: how to handle simultaneous booking requests without race conditions in SQLite. Morpheus delegates an isolated **Spike Loop** (`*spike`):
   - Neo builds a 20-line concurrent script in `scratch/test_locks.py`.
   - Result: SQLite `IMMEDIATE` transactions provide deterministic write locks without lock contention at target load.
   - Outcome documented in `docs/DECISIONS.md` (ADR-001); prototype code is discarded.

6. **Gate 2 — Smith Approves Shaped Epic**:
   Smith reviews `DOMAIN.md` against the Brookhart DOMAIN rubric:
   ```text
   rubric DOMAIN: LANG=PASS BOUND=PASS INVAR=PASS STATE=PASS EVENT=PASS
   ```
   Smith posts `*user approve`. Cypher hands off to the **Story Loop**.

---

## Step 2: Specification — The Story Loop (`*plan story`)

Now we vertically slice the shaped epic into independent, testable user stories with explicit acceptance criteria.

```text
User: @Cypher *plan story Core Reservation Flow
```

Grounded in Jeff Patton's *User Story Mapping* and Mike Cohn's *User Stories Applied*:

### 2.1 Cypher Authors Stories (`docs/sprints/USER_STORIES_SPRINT1.md`)

```markdown
### Story 1: Table Capacity Configuration
As a restaurant host,
I want to configure dining tables with seat capacities,
So that the system knows our seating limits.

- Scenario: Successfully add a table
  Given an empty dining room
  When I register Table "T1" with capacity 4
  Then Table "T1" is saved and available for booking

### Story 2: Conflict-Free Table Booking
As a diner,
I want to reserve a table for my party size and time slot,
So that our table is guaranteed when we arrive.

- Scenario: Successful booking
  Given Table "T1" (capacity 4) has no reservations for 2026-10-15 19:00
  When Party of 3 requests a reservation for 2026-10-15 19:00
  Then the reservation is confirmed with a confirmation code

- Scenario: Rejecting double booking
  Given Table "T1" is reserved for 2026-10-15 19:00
  When another party requests Table "T1" for 2026-10-15 19:00
  Then the request is rejected with "TimeSlotUnavailableError"
```

### 2.2 Gate 1 — Smith Evaluates Stories (STORIES Rubric)

Smith audits the user stories:
```text
[smith]->[cypher] *user review*:
 rubric STORIES: OUT=PASS TEST=PASS FAIL=PASS SCOPE=PASS SIZE=PASS DESIGN=PASS
 Stories approved. Vertical slices clear with testable boundary conditions. @Morpheus *lead arch story
```

### 2.3 Morpheus Authors System Architecture (`docs/ARCH.md`)

Morpheus defines the technical architecture:
- Modular Python service: `tablecraft/domain/`, `tablecraft/services/`, `tablecraft/storage/`, `tablecraft/cli.py`.
- In-memory / SQLite transactional repository implementing the `TableRepository` and `ReservationRepository` protocols.
- Pure domain services with zero external I/O leakage.

### 2.4 Gate 2 — Smith Evaluates Architecture (ARCH Rubric)

```text
[smith]->[morpheus] *user feedback*:
 rubric ARCH: BOUND=PASS FLOW=PASS FAIL=PASS USER=PASS DECS=PASS FEAS=PASS
 Architecture approved. Boundaries cleanly isolate domain rules from CLI and database. @Trin write the test strategy.
```

### 2.5 Trin Establishes Quality Strategy (`docs/TEST_STRATEGY.md`)

Trin defines the testing pyramid:
- **Unit**: Fast isolated domain checks (`tests/unit/`). Target: < 50ms per test.
- **Integration**: Database transaction locks and repository persistence (`tests/integration/`).
- **UAT**: End-to-end CLI booking flows executed directly against running binary.

---

## Step 3: Cadence & Task Board — The Sprint Loop (`*plan sprint`)

With ready specifications, we schedule the sprint container.

```text
User: @Mouse *plan sprint
```

### 3.1 Stage 0: SDLC Gate (Blocker)

Mouse verifies that `docs/SDLC.md` exists. Tank confirms the project's native build and test commands. In this new Python project, tests run with `uv run pytest`; a `Makefile` is optional. `bobp make <target>` applies only when that target exists in the project's own Makefile.

### 3.2 Stage 1: Mouse Structures the Task Board into Typed Work Loops

Mouse breaks the stories into ordered, atomic **Work Loops**: one folder per phase, one file per task, with `task.md` as the index.

```text
task.md                              # index: sprint title, phases, bobp-board fence
agents/tasks/sprint-1/
  sprint.md                          # goal, tier, branch, binding rules
  phase-1-entities/
    phase.md                         # goal, acceptance criteria, constraints
    S1-1.1.md                        # (*impl) Table entity and capacity validation (Neo)
    S1-1.2.md                        # (*impl) Reservation and TimeSlot overlap logic (Neo)
  phase-2-booking/
    phase.md
    S1-2.1.md                        # (*impl) atomic double-booking protection (Neo)
    S1-2.2.md                        # (*uat) end-to-end CLI reservation flow (Trin)
```

A real plan also has the gate and closeout task files (see the `sm` skill); the tree is abridged. Each task file holds its own checkbox, the only completion status. `bobp tasks` prints the board, and each persona reads only its assigned task files.

Morpheus approves the task breakdown. Mouse signals the start of execution:
```bash
uv run bobp chat "Sprint 1 task board ready with typed Work Loops. Starting Phase 1. @Neo *impl S1-1.1" --persona Mouse --cmd "sm handoff" --to Neo
```

---

## Step 4: Tactical Execution — The Work Loops

### 4.1 Feature Implementation Loop (`*impl`)

Grounded in Kent Beck's *Test-Driven Development: By Example*: **Test-First Invariant**. No production code may be written without an observable failing test.

#### Step 1: Neo Writes the Failing Test (Red Phase)

Neo reads Task 1.1 and creates `tests/unit/test_table.py`:

```python
import pytest
from tablecraft.domain.table import Table

def test_table_creation_valid_capacity():
    table = Table(id="T1", capacity=4)
    assert table.id == "T1"
    assert table.capacity == 4

def test_table_creation_rejects_zero_or_negative_capacity():
    with pytest.raises(ValueError, match="Capacity must be at least 1"):
        Table(id="T1", capacity=0)
```

Neo runs the focused test file to prove the test fails:
```text
=== uv run pytest tests/unit/test_table.py -q ===
ModuleNotFoundError: No module named 'tablecraft.domain.table'
=== 1 failed ===
```

#### Step 2: Neo Writes Minimal Code (Green Phase)

Neo creates `tablecraft/domain/table.py`:

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Table:
    id: str
    capacity: int

    def __post_init__(self):
        if self.capacity < 1:
            raise ValueError("Capacity must be at least 1")
```

Neo re-runs the focused test:
```text
=== uv run pytest tests/unit/test_table.py -q ===
2 passed in 0.04s
```

#### Step 3: Trin Verifies Acceptance

Trin runs the affected tests and audits edge conditions:
```bash
uv run pytest tests/unit/test_table.py -q
```
Run broader regression tests when changes span multiple areas or at sprint close. Trin hands off to Switch:
```bash
uv run bobp chat "S1-1.1 unit tests green. Acceptance verified. @Switch *sec review S1-1.1" --persona Trin --cmd "qa handoff" --to Switch
```

#### Step 4: Switch Reviews Security

Switch reviews the diff. A one-line pass is enough when nothing security-relevant changed:
```bash
uv run bobp chat "security gate: PASS, Task 1.1. @Morpheus *lead review Task 1.1" --persona Switch --cmd "sec review" --to Morpheus
```

#### Step 5: Morpheus Reviews & Scores (`LOOP_IMPL` Rubric)

Morpheus inspects the diff: pure dataclass, strict validation, no leaky dependencies.
```text
[morpheus]->[all] *lead review*:
 rubric LOOP_IMPL: TFIRST=S VERIF=S MODUL=S REGRESS=S BUDGET=S
 Code clean and modular. Task 1.1 approved. @Mouse *sm done Task 1.1
```

---

### 4.2 Context Checkpoint & Safe Reset (`/pack` → `/clear` → `/unpack`)

Between Work Loops, agents monitor LLM context consumption and proactively warn you as context runs low (around **60–70%**). **Never use `/compact`** — compaction degrades loaded Bob Protocol skills and breaks active work threads (and is actively blocked by `bobp block-compact` hooks across Claude Code, Gemini CLI, and OpenAI Codex CLI). Instead, run the **Pack Protocol**:

```text
User: /pack
```

The active persona executes the canonical checkpoint:
1. Reconciles all pending decisions and completed items in `state.md`.
2. Writes an explicit, step-by-step **Cold-Start Resume Plan** into `state.md`:
   ```markdown
   ## Next Steps
   ### Immediate Next Action
   Execute Task 1.2: Implement Reservation entity and TimeSlot overlapping logic via *impl Task 1.2.
   ### Waiting On
   Neo (*swe impl Task 1.2)
   ```
3. Posts a checkpoint message to `agents/CHAT.md`:
   ```bash
   uv run bobp chat "Checkpoint saved: Task 1.1 complete (focused tests green). Next: Task 1.2 Reservation entity. Ready for /clear; restore with /unpack (or *unpack)." --persona Mouse --cmd checkpoint
   ```

You can now safely type `/clear` in your harness! When restarting, invoke the standalone `unpack` skill:

```text
User: /unpack
```

(or `*unpack`). The agent loads `agents/CHAT.md` and `agents/PROJECT.md`, detects the checkpoint, loads `agents/mouse/state.md`, and continues immediately on Task 1.2 with **zero memory loss** and no fresh-session greeting overhead.

---

### 4.3 Defect Diagnosis & Surgical Bugfix Loop (`*fix`)

During the development of the booking engine, a tester reports a subtle bug: *Two users booking the same table simultaneously for overlapping slots can both receive confirmation.*

```text
User: *fix double booking race condition on Table T1
```

Grounded in David Agans' *Debugging*: **Reproduce & Diagnose First Invariant**. Never modify application code based on symptoms alone.

#### Step 0: Neo Reproduces and Explains Before Touching Code

Neo writes a concurrent test in `tests/integration/test_concurrency.py`:

```python
import concurrent.futures
from tablecraft.services.reservation import ReservationService

def test_concurrent_reservations_prevent_double_booking(service):
    def book():
        return service.create_reservation(table_id="T1", time="2026-10-15 19:00", party=2)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(book)
        f2 = executor.submit(book)
        results = [f1.result(), f2.result()]

    confirmed = [r for r in results if r.success]
    assert len(confirmed) == 1, "Only one booking should be confirmed!"
```

The test fails! Neo identifies the root cause: the reservation check and the table write occur in separate database queries without transaction isolation.

**Neo explains to the user and pauses:**
```text
[neo]->[user] *swe fix*:
 Observed: Both threads see table free before either writes.
 Root Cause: Read and write lack row lock; race condition occurs between check and commit.
 Proposed Fix: Wrap booking in an atomic IMMEDIATE transaction inside SQLite storage layer.
 Awaiting confirmation before editing code.
```

The user (or Morpheus) responds: *"Approved, apply surgical fix."*

#### Step 1: Neo Applies the Surgical Fix

Neo updates `tablecraft/storage/sqlite.py` with an atomic transaction lock:

```python
with self.connection:
    self.connection.execute("BEGIN IMMEDIATE")
    if self._has_overlapping_reservation(table_id, start_time, duration):
        raise ConflictError("Table already reserved for this slot")
    self._insert_reservation(reservation)
```

Neo re-runs the focused concurrency test. The reproduction test passes!
```bash
uv run pytest tests/integration/test_concurrency.py -q
```

#### Step 2: Trin Runs Full Regression Sweep

Trin runs affected tests first, then the full suite when the change is broad or at sprint close:
```bash
uv run pytest tests/integration/test_concurrency.py -q
# Broader regression check, when appropriate:
uv run pytest -q
```
Result: 14 passed, 0 failures, zero regressions across prior phases.

#### Step 3: Morpheus Evaluates (`LOOP_FIX` Rubric)

```text
[morpheus]->[all] *lead review*:
 rubric LOOP_FIX: REPRO=S DIAG=S SURG=S NOSIDE=S GUARD=S
 Surgical 6-line fix resolves race condition. Zero side-effects. Bug resolved.
```

---

### 4.4 User Acceptance & Usability Loop (`*uat`)

All tasks in Phase 2 are now coded. Now we critique the running software using Lisa Crispin and Janet Gregory's Agile Testing Quadrants.

```text
User: @Smith *uat Phase 2 CLI reservation flow
```

#### Step 1: Trin Executes Acceptance Matrix

Trin exercises the running CLI against realistic customer booking paths:
- Booking a 2-person table at 7:00 PM: passes, returns booking confirmation `#TC-8492`.
- Attempting to book a 10-person party on a 4-person table: correctly rejected with clear explanation: `Party size (10) exceeds table capacity (4)`.
- Inputting invalid date format: rejected cleanly without Python stack traces.

#### Step 2: Smith Conducts HCI & Usability Audit

Smith evaluates the human experience:
- Is `--help` discoverable and descriptive? Yes.
- Are error messages actionable? Yes, advises the user on next available time slots.
- Is output formatted cleanly? Returns readable tables and JSON flags.

```text
[smith]->[all] *user test*:
 rubric LOOP_UAT: REALIS=S MATRIX=S ERGON=S DEFECT=A GOAL=S
 *user approve. CLI reservation experience is intuitive, responsive, and resilient.
```

#### Step 3: Cypher Signs Off Business Value

Cypher confirms all acceptance criteria from `docs/sprints/USER_STORIES_SPRINT1.md` are fulfilled without scope creep.

---

## Step 5: Sprint Close & Knowledge Harvest

With all Work Loops passing, Mouse coordinates sprint close:

1. **SDLC Compliance Audit**: Tank runs `*devops sdlc-check` to verify no dependency drift occurred in `pyproject.toml`.
2. **Knowledge Grooming**: Oracle runs `*ora groom` to bring the docs up to date and `*ora record` to log key lessons (e.g., SQLite WAL mode locks) to `docs/LESSONS.md`. After the launch post, `*ora report <MONIKER>` archives the sprint chat.
3. **Sprint Retrospective**: The team holds a retro (`*sprint retro`). Insights:
   - *Keep*: Spike loops dramatically reduced concurrency bugs upfront.
   - *Improve*: Add `--json` CLI output earlier in Phase 1 for easier automated UAT testing.
4. **Launch**: Cypher announces the release:
   ```text
   [cypher]->[all] *pm launch*:
    TableCraft v0.1.0 released! Core seating and conflict-free booking verified. Changelog updated. Sprint 1 closed.
   ```

---

## Summary & Key Takeaways

By following Bob Protocol on TableCraft, you achieved:

| Challenge in Traditional AI Coding | How Bob Protocol Solved It |
|:---|:---|
| **Hallucinated Features & Scope Creep** | Bounded in **Epic** (`*plan epic`) and **Story** (`*plan story`) loops with Smith review gates before code was written. |
| **Fragile, Untested Code** | **Test-First Invariant** (`*impl`) mandated failing automated tests before minimal production code was introduced. |
| **Collateral Damage & Regressions** | **Reproduce First Invariant** (`*fix`) mandated diagnosing root cause and user confirmation before code edits. |
| **Lost Context & Amnesia** | **Pack Protocol** (`/pack` → `/clear` → `/unpack`) and `state.md` working memory allowed safe `/clear` resets with zero lost progress. |
| **Endless Retry Loops** | **Active Anti-Loop Guard** stopped execution after 2 failures and escalated to Oracle and the user. |
| **Subjective "Looks Good" Approvals** | **Brookhart Rubrics** evaluated deliverables and loop effectiveness against observable, empirical criteria. |

---

### Command Quick Reference

#### Bobp CLI Tools

Bobp tools run directly and do not require a project Makefile:

```bash
uv run bobp chat "..." --persona Neo --cmd "swe handoff" --to Trin
uv run bobp chat-diagram
uv run bobp tldr
```

For project tasks, follow `docs/SDLC.md`. This example runs tests with `uv run pytest`; use `uv run bobp make <target>` only if the project has a Makefile and that target exists. `bobp make` wraps the project's Makefile; it does not create one.

#### Workflow Triggers

```bash
# Lifecycle
/bob-init (or *init)           # Initialize session and warm-boot team
/pack (or *pack)               # Pack state before /clear (never /compact)
/unpack (or *unpack)           # Fast cold-start recovery from last checkpoint

# Planning Loops
*plan epic <name>              # Problem framing, appetite, domain model
*plan story <slice>            # User stories, acceptance criteria, ADRs
*plan sprint                   # Sprint container, task board breakdown

# Work Loops
*impl <task>                   # Test-Driven Development (TDD) feature loop
*fix <defect>                  # Reproduce & diagnose defect fix loop
*refactor <target>             # Behavior-preserving refactoring loop
*spike <topic>                 # Timeboxed disposable exploration loop
*uat <scope>                   # End-to-end acceptance & usability loop
*deploy <env>                  # Pipeline deployment & smoke test loop
```
