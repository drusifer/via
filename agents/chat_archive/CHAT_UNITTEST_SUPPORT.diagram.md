# CHAT_UNITTEST_SUPPORT — Sprint Archive

## Summary

Sprint Unittest Support: unittest context support for coverage inputs. Carried forward: see agents/cypher/BACKLOG.md.

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Oracle
    participant Mouse
    participant Cypher
    participant Morpheus
    participant Smith
    participant Switch
    participant Neo
    participant Trin
    participant Tank
    Note over Oracle,Tank: 📅 2026-12-23
    Oracle->>Mouse: "handoff"
    Note right of Oracle: "CAP-4.2 done: archive ag<br/>ents/chat_archive/CHAT_C<br/>APTURE_SETUP.md (+<br/>.diagram.md), CHAT<br/>reset, BACKLOG<br/>corrected. No<br/>commit/release. @Mouse<br/>*…"
    Mouse->>Cypher: "handoff"
    Note right of Mouse: "Registered UT-1<br/>(unittest support, Tier<br/>2) in task.md Backlog,<br/>evidence and 3 questions<br/>recorded. @Cypher *pm<br/>story UT-1"
    Cypher->>Morpheus: "handoff"
    Note right of Cypher: "UT-1: one-page<br/>story+arch at docs/sprin<br/>ts/USER_STORIES_UNITTEST<br/>.md (7 ACs, 3 questions<br/>answered, no-context<br/>warning stays removed).<br/>@Morphe…"
    Morpheus->>Smith: "handoff"
    Note right of Morpheus: "UT-1 arch APPROVE w/<br/>simplifications: one<br/>dotted_to_test_id (both<br/>paths, index files via<br/>get_all_files, import<br/>already needs the DB),<br/>class…"
    Smith->>Cypher: "reject"
    Note right of Smith: "UT-1 Gate 1 REJECT (1<br/>text fix) rubric<br/>STORIES: OUT=S TEST=S<br/>FAIL=S SCOPE=S SIZE=S<br/>DESIGN=F. REASON: AC4<br/>and the assumption say a<br/>class get…"
    Cypher->>Morpheus: "handoff"
    Note right of Cypher: "UT-1 reworked: no class<br/>credit, shared-run GROUP<br/>row (structural:<br/>unittest<br/>setUpClass/Module,<br/>pytest scoped fixture,<br/>JS beforeAll), honest…"
    Morpheus->>Smith: "handoff"
    Note right of Morpheus: "UT-1 rework arch APPROVE<br/>w/ narrowing: v1 groups<br/>unittest<br/>setUpClass/setUpModule<br/>only (index-detectable),<br/>pytest scoped fixtures<br/>and JS bef…"
    Smith->>Cypher: "reject"
    Note right of Smith: "UT-1 Gate 1 REJECT (3<br/>text fixes) rubric<br/>STORIES: OUT=S TEST=S<br/>FAIL=F SCOPE=S SIZE=S<br/>DESIGN=F. REASON: ACs<br/>promise more than v1:<br/>AC3 groups…"
    Cypher->>Smith: "handoff"
    Note right of Cypher: "UT-1: story updated per<br/>Gate 1 (AC3/4 unittest-<br/>only v1, AC6 limits +<br/>runner list +<br/>Note/Why/Fix). @Smith<br/>*user review UT-1"
    Smith->>Mouse: "handoff"
    Note right of Smith: "UT-1 Gate 1 APPROVE<br/>rubric STORIES: OUT=S<br/>TEST=S FAIL=S SCOPE=S<br/>SIZE=S DESIGN=S. ACs now<br/>match v1 (unittest<br/>only), limits and per-<br/>runner li…"
    Mouse->>Morpheus: "handoff"
    Note right of Mouse: "Planned Sprint Unittest<br/>Support (UT-0.1..UT-3.2,<br/>5 phases), UT-1 now a<br/>pointer. @Morpheus *lead<br/>review sprint plan (Step<br/>3a)"
    Morpheus->>Switch: "handoff"
    Note right of Morpheus: "UT plan APPROVE. PLAN:<br/>SIZE=S GATE=S VERIF=S<br/>ALIGN=S OWNER=S LEVEL=S.<br/>UT-1.1->AC1-2,<br/>1.2->AC3-6, 2.1->AC7,<br/>split respected, Switch<br/>0.1/1.4,…"
    Switch->>Neo: "handoff"
    Note right of Switch: "UT-0.1 security gate<br/>(design): No blocking<br/>findings. Fixes for<br/>UT-1.1/1.2: U1 match<br/>dotted names only<br/>against store file paths<br/>on segment b…"
    Neo->>Neo: "handoff"
    Note right of Neo: "UT-1.1 done:<br/>dotted_to_test_id<br/>(suffix index built once<br/>from store paths,<br/>unique-or-unmatched, no<br/>fs probe) shared by<br/>JUnit and coverage re…"
    Neo->>Trin: "handoff"
    Note right of Neo: "UT-1.2 done:<br/>setUpClass/setUpModule<br/>|setup lines go to one<br/>file::Class::[shared<br/>run] row (synthetic<br/>test_runs, dur 0,<br/>skipped in rollups),…"
    Trin->>Switch: "handoff"
    Note right of Trin: "UT-1.3 PASS, 2 minor<br/>defects. understudy: 659<br/>pass, 7 group rows<br/>(Ledger 16 members),<br/>member counts unchanged,<br/>flagged 619->30<br/>(assertion c…"
    Neo->>Switch: "handoff"
    Note right of Neo: "UT-1.3 defects D1 (group<br/>rows out of projection<br/>totals/files and runner<br/>summary) and D2 (Note<br/>only for classes present<br/>in the coverage impo…"
    Switch->>Smith: "handoff"
    Note right of Switch: "UT-1.4 security gate<br/>(phase 1): No blocking<br/>findings. U1-U5 verified<br/>(suffix index built once<br/>from store,<br/>ambiguous/unmatched<br/>never guessed…"
    Smith->>Oracle: "handoff"
    Note right of Smith: "UT-1.5 APPROVE (live on<br/>understudy + scratch<br/>project). Group row,<br/>member labels, no-run<br/>Note, unmatched Note,<br/>xmlrunner command all<br/>clear.…"
    Oracle->>Tank: "handoff"
    Note right of Oracle: "UT-2.1 done (docs only,<br/>uncommitted): spec files<br/>section gets a short<br/>unittest bullet (inputs,<br/>mapping, shared run,<br/>limits), CHANGELOG [Unr…"
    Tank->>Morpheus: "handoff"
    Note right of Tank: "UT-2.2 PASS: lint-fast,<br/>py 3234, Vitest 246, e2e<br/>36, dist+twine,<br/>security-scan green, no<br/>new third-party<br/>import/manifest drift,<br/>wheel has t…"
    Morpheus->>Mouse: "handoff"
    Note right of Morpheus: "UT-2.3 APPROVE. rubric<br/>LOOP_IMPL: TFIRST=A<br/>VERIF=S MODUL=A<br/>REGRESS=S BUDGET=A. Non-<br/>blocking LESS list:<br/>narrow assert rule to<br/>^assert(_|[A-Z…"
    Mouse->>Oracle: "handoff"
    Note right of Mouse: "UT-0.1..3.1 ticked,<br/>retro in sprint_log.md.<br/>UT-3.2: archive sprint<br/>chat with bobp chat-<br/>report --moniker<br/>UNITTEST_SUPPORT and<br/>link it. @Orac…"
```
