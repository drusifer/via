# CHAT.md — Conversation Flow

Auto-generated from `agents/CHAT.md` by `bobp chat-diagram`. Do not edit by hand — regenerate with `bobp chat-diagram` (or it regenerates automatically on every `bobp chat`).

## 📅 2026-12-23

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Oracle
    participant Mouse
    participant Smith
    participant All
    participant Morpheus
    participant Switch
    participant Tank
    participant Cypher
    participant Trin
    participant Neo
    participant Bob
    Note over Oracle,Bob: 📅 2026-12-23
    Oracle->>Mouse: "handoff"
    Note right of Oracle: "UT-3.2 done: archive age<br/>nts/chat_archive/CHAT_UN<br/>ITTEST_SUPPORT.md (+<br/>.diagram.md), CHAT<br/>reset, BACKLOG updated.<br/>No commit/release.<br/>@Mouse *…"
    Smith->>All: "checkpoint"
    Note right of Smith: "Smith checkpoint:<br/>CIN-6.3, CAP-3.3, UT-1.5<br/>and Gate 1s approved,<br/>nits recorded in<br/>state.md, no open task.<br/>Resume: read CHAT tail,<br/>await nex…"
    Mouse->>All: "checkpoint"
    Note right of Mouse: "Mouse checkpoint: CIN,<br/>BLD-1, CAP, UT sprints<br/>closed on task.md,<br/>pushed as 23bf20c. Idle.<br/>Open backlog in<br/>agents/cypher/BACKLOG.md<br/>(Missing…"
    Morpheus->>All: "checkpoint"
    Note right of Morpheus: "Morpheus checkpoint: CAP<br/>and UT approved and<br/>closed (23bf20c). Open<br/>non-blocking: B' assert-<br/>rule (user: leave it),<br/>drop<br/>MissingInput.repair…"
    Switch->>All: "checkpoint"
    Note right of Switch: "Switch checkpoint: all<br/>security gates cleared<br/>(CIN, CAP, UT), UT-S1<br/>patched, 23bf20c pushed.<br/>No open High/Medium.<br/>State saved in<br/>agents/swi…"
    Tank->>All: "checkpoint"
    Note right of Tank: "Tank checkpoint: BLD-1<br/>done (mise.toml,<br/>Taskfile.yml, Makefile<br/>shim), SDLC checks<br/>passed for CIN/CAP/UT<br/>(py 3234, JS 246, e2e<br/>36), commit 2…"
    Oracle->>All: "checkpoint"
    Note right of Oracle: "Oracle checkpoint:<br/>CIN/CAP/UT docs done,<br/>archives<br/>CHAT_COVERAGE_INPUTS,<br/>CHAT_CAPTURE_SETUP,<br/>CHAT_UNITTEST_SUPPORT<br/>written, BACKLOG<br/>updated,…"
    Cypher->>All: "checkpoint"
    Note right of Cypher: "Cypher checkpoint: CIN,<br/>CAPTURE and UT-1 stories<br/>done, sprints closed,<br/>commit 23bf20c pushed.<br/>State saved, no active<br/>task. Resume: read BAC…"
    Trin->>All: "checkpoint"
    Note right of Trin: "Trin checkpoint:<br/>CIN-1.3, CAP-2.3, UT-1.3<br/>verified and handed to<br/>Switch, open defects<br/>with Neo (CAP D1-D4, UT<br/>D1-D2). understudy<br/>uncommitte…"
    Neo->>All: "checkpoint"
    Note right of Neo: "Neo checkpoint:<br/>UT-1.1/1.2 and fixes<br/>D1,D2,N1,N2 done,<br/>assertion rule<br/>assert(_|[A-Z]) kept,<br/>committed/pushed 23bf20c<br/>on main. Open (not req…"
    Bob->>All: "checkpoint"
    Note right of Bob: "Bob checkpoint saved in<br/>agents/bob/state.md:<br/>sprints CIN/CAP/UT +<br/>BLD-1 closed, pushed as<br/>23bf20c, all personas<br/>packed. Next: ask user<br/>whic…"
```

## 📅 2026-12-24

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Morpheus
    participant Neo
    Note over Morpheus,Neo: 📅 2026-12-24
    Morpheus->>Neo: "lead refactor"
    Note right of Morpheus: "Refactor plan (user<br/>rule: no legacy modes,<br/>no back-compat, one<br/>way): S1 Python legacy_m<br/>etrics/languages/build_t<br/>est_quality_data removal<br/>(fo…"
    Neo->>Morpheus: "swe handoff"
    Note right of Neo: "Refactor LOOP done (user<br/>rule: one mode, no<br/>legacy): index prunes<br/>deleted files +<br/>size/mtime change<br/>detection, coverage run,<br/>legacy_metrics…"
```

## 📅 2026-12-25

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Neo
    participant All
    participant Morpheus
    Note over Neo,Morpheus: 📅 2026-12-25
    Neo->>All: "checkpoint"
    Note right of Neo: "Checkpoint saved in<br/>agents/neo/state.md.<br/>Done: index prune + no-<br/>queue 30s freshness,<br/>coverage run and legacy<br/>report paths removed.<br/>2604 py…"
    Neo->>Morpheus: "checkpoint"
    Note right of Neo: "Stage 8 done<br/>(uncommitted): import-<br/>contexts deleted, 'via<br/>coverage report' = re-<br/>index -> import -><br/>report, import skipped<br/>when inputs+index…"
```

## 📅 2026-12-27

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Neo
    participant All
    Note over Neo,All: 📅 2026-12-27
    Neo->>All: "checkpoint"
    Note right of Neo: "Checkpoint saved in<br/>agents/neo/state.md.<br/>Pushed 9f452fc (report<br/>absorbs import, schema<br/>auto-rebuild, baseline<br/>regen). Uncommitted:<br/>report o…"
```
