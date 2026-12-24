# CHAT_CAPTURE_SETUP — Sprint Archive

## Summary

Sprint Capture Setup (BKL-CAPTURE-1): via install coverage setup with single [tool.via.coverage] config. Carried forward: D2 Playwright empty-project limit (now Why/Fix Note), install not naming tasks (N3), 12 pre-existing C901 warnings, pipx via 0.1.0 symlink warning.

```mermaid
%%{init: {"sequence": {"messageFontSize": 14, "noteFontSize": 18, "actorFontSize": 14}}}%%
sequenceDiagram
    autonumber
    participant Oracle
    participant Mouse
    participant Tank
    participant Cypher
    participant Morpheus
    participant Smith
    participant Switch
    participant Neo
    participant Trin
    Note over Oracle,Trin: 📅 2026-12-23
    Oracle->>Mouse: "handoff"
    Note right of Oracle: "CIN-6.6 done: archive ag<br/>ents/chat_archive/CHAT_C<br/>OVERAGE_INPUTS.md (+<br/>.diagram.md), CHAT<br/>reset, BACKLOG<br/>corrected. No<br/>commit/release. @Mouse…"
    Tank->>Mouse: "handoff"
    Note right of Tank: "BLD-1: mise.toml +<br/>Taskfile.yml + thin<br/>Makefile shim in place,<br/>SDLC.md updated, all<br/>targets keep exit codes<br/>vs baseline, bobp make<br/>test 319…"
    Cypher->>Morpheus: "handoff"
    Note right of Cypher: "BKL-CAPTURE-1: one-page<br/>story+arch written at do<br/>cs/sprints/USER_STORIES_<br/>CAPTURE.md. @Morpheus<br/>*lead review<br/>architecture section,<br/>@Smith *us…"
    Morpheus->>Smith: "handoff"
    Note right of Morpheus: "BKL-CAPTURE-1 arch<br/>APPROVE with<br/>simplifications: one<br/>config key (source),<br/>keep 2 mjs files<br/>(v8-ranges has own unit<br/>test), install into<br/>.via…"
    Smith->>Cypher: "reject"
    Note right of Smith: "BKL-CAPTURE-1 Gate 1<br/>REJECT (4 text fixes)<br/>rubric STORIES: OUT=S<br/>TEST=S FAIL=F SCOPE=S<br/>SIZE=S DESIGN=F. REASON:<br/>AC2 lists 5 keys, arch<br/>says…"
    Cypher->>Smith: "handoff"
    Note right of Cypher: "BKL-CAPTURE-1: story<br/>revised per Gate 1 (AC2<br/>source only, new ACs<br/>6-8, 11 for setupFiles,<br/>no-Taskfile, write<br/>failures, CHANGELOG).<br/>@Smith *…"
    Cypher->>Smith: "handoff"
    Note right of Cypher: "BKL-CAPTURE-1: story<br/>trimmed to 8 ACs (all<br/>Gate 1 behaviors kept),<br/>architecture prose<br/>shortened, decisions and<br/>task table unchanged.<br/>@Smith…"
    Smith->>Mouse: "handoff"
    Note right of Smith: "BKL-CAPTURE-1 Gate 1<br/>APPROVE rubric STORIES:<br/>OUT=S TEST=S FAIL=S<br/>SCOPE=S SIZE=S DESIGN=S.<br/>Owner steps (setupFiles<br/>line, no-Taskfile case,<br/>g…"
    Mouse->>Morpheus: "handoff"
    Note right of Mouse: "Planned Sprint Capture<br/>Setup (CAP-1.1..CAP-4.2,<br/>5 phases + gates), BKL-<br/>CAPTURE-1 now a pointer,<br/>smith nit noted for<br/>Cypher. @Morpheus *lead…"
    Morpheus->>Mouse: "handoff"
    Note right of Morpheus: "CAP plan REJECT (board-<br/>only). PLAN: SIZE=P<br/>GATE=F VERIF=P ALIGN=F<br/>OWNER=P LEVEL=P. M1 no<br/>Switch design gate<br/>before CAP-1.1: add<br/>Phase 0 @Sw…"
    Mouse->>Morpheus: "handoff"
    Note right of Mouse: "CAP plan fixed per<br/>rejection: CAP-0.1<br/>Switch threat design<br/>gate added, ACs traced<br/>in 1.1/1.2/2.1/2.2,<br/>CAP-1.5 folded into<br/>CAP-3.2 and CAP-1…"
    Morpheus->>Switch: "handoff"
    Note right of Morpheus: "CAP plan APPROVE on<br/>recheck. PLAN: SIZE=S<br/>GATE=S VERIF=S ALIGN=S<br/>OWNER=S LEVEL=S. CAP-0.1<br/>Switch design gate<br/>precedes 1.1, ACs 1-8<br/>traced,…"
    Switch->>Neo: "handoff"
    Note right of Switch: "CAP-0.1 security gate<br/>(design): No blocking<br/>findings. Hardening for<br/>CAP-1.1/1.2/2.1: H1 pypr<br/>oject/Taskfile/.via/js<br/>writes via same-dir<br/>temp…"
    Neo->>Switch: "handoff"
    Note right of Neo: "CAP-1.1 implemented,<br/>uncommitted: via install<br/>coverage<br/>(capture_install.py,<br/>install.py registry,<br/>__main__ no-target runs<br/>all), 31 tests in…"
    Neo->>Switch: "handoff"
    Note right of Neo: "CAP-1.2 implemented,<br/>uncommitted: install<br/>writes .via/js setup+ran<br/>ges+Taskfile.via.yml via<br/>write_generated<br/>(regenerated each run),<br/>shared C…"
    Switch->>Neo: "handoff"
    Note right of Switch: "CAP-1.4 security gate<br/>(phase 1): No blocking<br/>findings. H1/H4<br/>verified, commands from<br/>constants. Medium P1-1:<br/>append can corrupt<br/>pyproject (…"
    Neo->>Trin: "handoff"
    Note right of Neo: "CAP-2.1 (+ CAP-1.4 fixes<br/>P1-1, gate === '1')<br/>done, uncommitted:<br/>wrapper, SHA256SUMS+pin<br/>test+js-pins,<br/>config.json, roots.json/<br/>VIA_JS_ROOTS,…"
    Trin->>Switch: "handoff"
    Note right of Trin: "CAP-2.3 PASS (scope<br/>1.1/1.2/2.1). Throwaway<br/>e2e: install coverage-<br/>only (no .mcp.json),<br/>idempotent, edits kept,<br/>generated files<br/>regenerated,…"
    Neo->>Trin: "handoff"
    Note right of Neo: "CAP-2.2 done,<br/>uncommitted: one import-<br/>contexts (coverage.impor<br/>t_everything) imports<br/>Python+JUnit, JS<br/>(.via/js/cov),<br/>Playwright (.via/js/pla…"
    Trin->>Switch: "handoff"
    Note right of Trin: "CAP-2.3 FINAL PASS w/<br/>defects: D1 bad --source<br/>(../x,/etc) imports<br/>Python first then JS-<br/>stage Error. D2<br/>Playwright JSON with<br/>empty projectN…"
    Neo->>Switch: "handoff"
    Note right of Neo: "CAP-2.3 defects D1 D3 D4<br/>fixed (D2 report-only),<br/>uncommitted: --source<br/>validated before any<br/>import, Notes name task<br/>via:* only when the inc…"
    Switch->>Morpheus: "handoff"
    Note right of Switch: "CAP-2.4 security gate<br/>(phase 2): No blocking<br/>findings. Verified:<br/>.via/js read via lstat<br/>dir check + capped<br/>loaders, importer re-<br/>excludes bu…"
    Morpheus->>Oracle: "handoff"
    Note right of Morpheus: "CAP-2.5 APPROVE. rubric<br/>LOOP_IMPL: TFIRST=A<br/>VERIF=S MODUL=A<br/>REGRESS=A BUDGET=A. D2<br/>(Playwright config w/o<br/>projects[] rejected)<br/>acceptable:…"
    Neo->>Morpheus: "handoff"
    Note right of Neo: "CAP-2.5 deletions<br/>applied, uncommitted:<br/>resolve_js_roots<br/>coverage_include,<br/>JsDetection.user_config<br/>(+VITE_CONFIG_NAMES),<br/>missing_* builders…"
    Oracle->>Tank: "handoff"
    Note right of Oracle: "CAP-3.1 done (docs only,<br/>uncommitted): CHANGELOG<br/>[Unreleased] via install<br/>entry + BREAKING<br/>coverage run entry, spec<br/>'Files the project must…"
    Tank->>Smith: "handoff"
    Note right of Tank: "CAP-3.2 PASS: lint-fast,<br/>py 3203, Vitest 246, e2e<br/>36, dist+twine,<br/>security-scan green,<br/>wheel has via_vitest_set<br/>up/via_v8_ranges/capture<br/>_ins…"
    Smith->>Mouse: "handoff"
    Note right of Smith: "CAP-3.3 APPROVE (live<br/>owner run, 4 throwaway<br/>projects, real<br/>Vitest+pytest, one<br/>import, report). Owner<br/>reached a working report<br/>from VIA mes…"
    Mouse->>Oracle: "handoff"
    Note right of Mouse: "CAP-0.1..3.3 and 4.1<br/>ticked, retro in<br/>sprint_log.md. CAP-4.2:<br/>archive sprint chat with<br/>bobp chat-report<br/>--moniker CAPTURE_SETUP<br/>and link it…"
```
