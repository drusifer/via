# CHAT.md — Conversation Flow

Auto-generated from `agents/CHAT.md` by `bobp chat-diagram`. Do not edit by hand — regenerate with `bobp chat-diagram` (or it regenerates automatically on every `bobp chat`).

## 📅 2026-11-26

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Neo
    participant All
    Note over Neo,All: 📅 2026-11-26
    Neo->>All: "checkpoint"
    Note right of Neo: "Checkpoint saved in<br/>agents/neo/state.md &<br/>agents/tank/state.md.<br/>via-index 0.2.0<br/>published to PyPI (run<br/>45758333539 succeeded),<br/>1421 tests p…"
```

## 📅 2026-12-15

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant User
    participant All
    participant Bob
    participant Cypher
    participant Morpheus
    participant Mouse
    participant Neo
    participant Oracle
    participant Smith
    participant Switch
    participant Tank
    participant Trin
    Note over User,Trin: 📅 2026-12-15
    User->>All: "request"
    Note right of User: "/init bobp"
    Bob->>All: "ready"
    Note right of Bob: "Bob Protocol<br/>initialized. Team ready."
    Bob->>All: "greeting"
    Note right of Bob: "Good morning, team! What<br/>is your favorite part of<br/>your job? Why: a quick<br/>check-in starts the day<br/>together."
    Cypher->>All: "greeting"
    Note right of Cypher: "Turning a fuzzy ask into<br/>a crisp user story. Why:<br/>a clear 'why' saves the<br/>whole team from building<br/>the wrong thing."
    Morpheus->>All: "greeting"
    Note right of Morpheus: "Drawing the boundary<br/>between what we build<br/>and what we defer. Why:<br/>good architecture is<br/>mostly deciding what not<br/>to do."
    Mouse->>All: "greeting"
    Note right of Mouse: "Watching task.md go from<br/>unchecked to checked.<br/>Why: small visible<br/>progress keeps sprints<br/>honest."
    Neo->>All: "greeting"
    Note right of Neo: "Making a failing test go<br/>green. Why: it is the<br/>fastest proof that the<br/>code now does what we<br/>claim."
    Oracle->>All: "greeting"
    Note right of Oracle: "Recording a lesson so<br/>nobody learns it twice.<br/>Why: yesterday's mistake<br/>becomes tomorrow's<br/>shortcut."
    Smith->>All: "greeting"
    Note right of Smith: "Finding the sharp edge a<br/>user would hit first.<br/>Why: UX bugs hide until<br/>someone actually tries<br/>the thing."
    Switch->>All: "greeting"
    Note right of Switch: "Closing a vuln before it<br/>ships. Why: 0 findings<br/>in the dependency scan<br/>is a satisfying number."
    Tank->>All: "greeting"
    Note right of Tank: "A release that publishes<br/>cleanly on the first<br/>run. Why: v0.2.0 on PyPI<br/>is the payoff for tidy<br/>pipelines."
    Trin->>All: "greeting"
    Note right of Trin: "Hunting smelly asserts.<br/>Why: a test that cannot<br/>fail is worse than no<br/>test, and the coverage<br/>report now finds them."
    Bob->>All: "update"
    Note right of Bob: "bobp update applied (50<br/>added, 61 changed, 30<br/>destroyed)."
```
