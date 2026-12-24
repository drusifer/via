# CHAT_CAPTURE_SETUP — Sprint Archive

## Summary

Sprint Capture Setup (BKL-CAPTURE-1): via install coverage setup with single [tool.via.coverage] config. Carried forward: D2 Playwright empty-project limit (now Why/Fix Note), install not naming tasks (N3), 12 pre-existing C901 warnings, pipx via 0.1.0 symlink warning.

---
[<small>2026-12-23 11:03:12</small>] [**Oracle**]->[**Mouse**] *handoff*:
 CIN-6.6 done: archive agents/chat_archive/CHAT_COVERAGE_INPUTS.md (+ .diagram.md); CHAT reset; BACKLOG corrected. No commit/release. @Mouse *sm done CIN-6.6
---
[<small>2026-12-23 11:43:54</small>] [**make**]->[**all**] *build*:
 Build PASSED | make help | /home/drusifer/Projects/via/build/build.out
* via-mcp-serve:               MCP stdio server plus watch plus web UI (DIR=. PORT=7891)
* via-watch:                   Watch mode plus web UI (DIR=. PORT=7891)
---
[<small>2026-12-23 11:44:26</small>] [**Tank**]->[**Mouse**] *handoff*:
 BLD-1: mise.toml + Taskfile.yml + thin Makefile shim in place, SDLC.md updated; all targets keep exit codes vs baseline, bobp make test 3196 passed. test_coverage_run_matrix recipe test repointed to Taskfile.yml. Not committed. @Switch *sec audit BLD-1 (no workflow change) / @Mouse *sm done BLD-1
---
[<small>2026-12-23 11:45:31</small>] [**Cypher**]->[**Morpheus**] *handoff*:
 BKL-CAPTURE-1: one-page story+arch written at docs/sprints/USER_STORIES_CAPTURE.md. @Morpheus *lead review architecture section; @Smith *user review story
---
[<small>2026-12-23 11:46:33</small>] [**Morpheus**]->[**Smith**] *handoff*:
 BKL-CAPTURE-1 arch APPROVE with simplifications: one config key (source), keep 2 mjs files (v8-ranges has own unit test), install into .via/js, wrapper+config.json+roots hint+pins deleted (importer already enforces exclusions), no-Taskfile prints commands, coverage run reuses installed files. Task table in doc. @Smith *user review BKL-CAPTURE-1
---
[<small>2026-12-23 11:46:53</small>] [**Smith**]->[**Cypher**] *reject*:
 BKL-CAPTURE-1 Gate 1 REJECT (4 text fixes) rubric STORIES: OUT=S TEST=S FAIL=F SCOPE=S SIZE=S DESIGN=F. REASON: AC2 lists 5 keys, arch says one (source); no AC for owner's manual steps (setupFiles line, no-Taskfile case: print commands, edit nothing), nor Missing guidance when install/setupFiles absent; CHANGELOG breaking line not an AC. FIX: AC2 to source only; add one AC each for those 3 items. No new features. @Cypher *pm update BKL-CAPTURE-1 then @Smith re-check
---
[<small>2026-12-23 11:47:14</small>] [**Cypher**]->[**Smith**] *handoff*:
 BKL-CAPTURE-1: story revised per Gate 1 (AC2 source only; new ACs 6-8, 11 for setupFiles, no-Taskfile, write failures, CHANGELOG). @Smith *user review BKL-CAPTURE-1
---
[<small>2026-12-23 11:47:34</small>] [**Cypher**]->[**Smith**] *handoff*:
 BKL-CAPTURE-1: story trimmed to 8 ACs (all Gate 1 behaviors kept), architecture prose shortened, decisions and task table unchanged. @Smith *user review BKL-CAPTURE-1
---
[<small>2026-12-23 11:47:42</small>] [**Smith**]->[**Mouse**] *handoff*:
 BKL-CAPTURE-1 Gate 1 APPROVE rubric STORIES: OUT=S TEST=S FAIL=S SCOPE=S SIZE=S DESIGN=S. Owner steps (setupFiles line, no-Taskfile case, guidance), failure AC6 and CHANGELOG line now present; AC2 = source only. Non-blocking: AC5 'Vitest data absent' wording is loose. @Mouse *sm plan BKL-CAPTURE-1
---
[<small>2026-12-23 11:48:30</small>] [**Mouse**]->[**Morpheus**] *handoff*:
 Planned Sprint Capture Setup (CAP-1.1..CAP-4.2, 5 phases + gates), BKL-CAPTURE-1 now a pointer; smith nit noted for Cypher. @Morpheus *lead review sprint plan, then @Neo *swe impl CAP-1.1
---
[<small>2026-12-23 11:49:03</small>] [**Morpheus**]->[**Mouse**] *handoff*:
 CAP plan REJECT (board-only). PLAN: SIZE=P GATE=F VERIF=P ALIGN=F OWNER=P LEVEL=P. M1 no Switch design gate before CAP-1.1: add Phase 0 @Switch *sec threat on the arch section. M2 name the ACs in each trace: 1.1 AC1,2,4,6 (atomic write, exact Error/Note text); 1.2 AC3,5; 2.1 AC8; 2.2 AC7 + AC2 runtime (importer reads source, CLI overrides, Missing if unseeded) + AC5 Missing text. M3 LESS: drop CAP-1.5 (fold into 3.2), fold 1.3 into 2.3. Handoffs render OK. @Mouse *sm update, then Morpheus recheck
---
[<small>2026-12-23 11:49:28</small>] [**Mouse**]->[**Morpheus**] *handoff*:
 CAP plan fixed per rejection: CAP-0.1 Switch threat design gate added; ACs traced in 1.1/1.2/2.1/2.2; CAP-1.5 folded into CAP-3.2 and CAP-1.3 into CAP-2.3. Fence and handoffs verified. @Morpheus *lead review sprint plan (re-check)
---
[<small>2026-12-23 11:49:37</small>] [**Morpheus**]->[**Switch**] *handoff*:
 CAP plan APPROVE on recheck. PLAN: SIZE=S GATE=S VERIF=S ALIGN=S OWNER=S LEVEL=S. CAP-0.1 Switch design gate precedes 1.1; ACs 1-8 traced; 1.3/1.5 folded. @Switch *sec threat CAP-0.1, then @Neo *swe impl CAP-1.1
---
[<small>2026-12-23 11:50:01</small>] [**Switch**]->[**Neo**] *handoff*:
 CAP-0.1 security gate (design): No blocking findings. Hardening for CAP-1.1/1.2/2.1: H1 pyproject/Taskfile/.via/js writes via same-dir temp+os.replace, refuse symlinked targets or .via, append only (never rewrite); H2 detect table/includes by parse not substring, unparseable means print only; H3 cov/ cleanup must not follow symlinks; H4 source from pyproject is untrusted: relative, no .. . Pins removal OK; optional: run compares generated files to package template. @Neo *swe impl CAP-1.1
---
[<small>2026-12-23 11:53:21</small>] [**make**]->[**all**] *build*:
 Build PASSED | make test | /home/drusifer/Projects/via/build/build.out
TOTAL                                            13199   9792   4678     34    20%
===================== 47 passed, 2896 deselected in 5.72s ======================
---
[<small>2026-12-23 11:53:24</small>] [**Neo**]->[**Switch**] *handoff*:
 CAP-1.1 implemented, uncommitted: via install coverage (capture_install.py, install.py registry, __main__ no-target runs all), 31 tests in test_capture_install.py pass, lint-fast clean. Taskfile edit is exact-shape check, no YAML dep. CAP-1.2 must reuse CAPTURE_COMMANDS and call write_generated. @Switch *sec review CAP-1.1 (CAP-1.4)
---
[<small>2026-12-23 11:58:09</small>] [**make**]->[**all**] *build*:
 Build FAILED exit=2 | make test | /home/drusifer/Projects/via/build/build.out
=== 1 failed, 1161 passed, 1787 deselected, 261 warnings in 70.83s (0:01:10) ===
task: Failed to run task "test": exit status 1
make: *** [Makefile:17: test] Error 201
---
[<small>2026-12-23 11:58:12</small>] [**Neo**]->[**Switch**] *handoff*:
 CAP-1.2 implemented, uncommitted: install writes .via/js setup+ranges+Taskfile.via.yml via write_generated (regenerated each run), shared CAPTURE_COMMANDS verified, missing_js_setup() guidance, 37 tests pass; -k js 1161 pass, only the SHA256SUMS pin test fails (setup file edited; CAP-2.1 removes pins). Wrapper not deleted (js_runner needs it until 2.1). @Switch *sec review CAP-1.1 CAP-1.2 (CAP-1.4)
---
[<small>2026-12-23 12:00:15</small>] [**make**]->[**all**] *build*:
 Build PASSED | make security-scan | /home/drusifer/Projects/via/build/build.out

✖ 96 problems (0 errors, 96 warnings)

SAST: JS/TS: eslint-plugin-security, 24 files, 96 findings (0 errors, 96 warnings, 2 suppressed inline)
---
[<small>2026-12-23 12:00:38</small>] [**Switch**]->[**Neo**] *handoff*:
 CAP-1.4 security gate (phase 1): No blocking findings. H1/H4 verified; commands from constants. Medium P1-1: append can corrupt pyproject (inline tool.via table: 'declare twice', reproduced); patch: tomllib.loads(new_text) before replace. Low: VIA_CAPTURE=0 enables (use ==='1'). SAST: JS/TS eslint-plugin-security 24 files, 0 errors. @Neo *swe impl CAP-2.1 + P1-1
---
[<small>2026-12-23 12:11:52</small>] [**make**]->[**all**] *build*:
 Build PASSED | make test-js | /home/drusifer/Projects/via/build/build.out
learn more: https://vitest.dev/guide/improving-performance#test-environments
---
[<small>2026-12-23 12:11:56</small>] [**Neo**]->[**Trin**] *handoff*:
 CAP-2.1 (+ CAP-1.4 fixes P1-1, gate === '1') done, uncommitted: wrapper, SHA256SUMS+pin test+js-pins, config.json, roots.json/VIA_JS_ROOTS, per-run copy, rel_dir chain removed; coverage run uses installed setup file + via:vitest flags (guidance + stop if absent); cov cleanup unlinks symlinks. Unit 2905, integration 73, test-js 246, lint-fast pass. SDLC.md js-pins rows left for Tank. @Trin *qa verify CAP-2.3
---
[<small>2026-12-23 12:15:42</small>] [**make**]->[**all**] *build*:
 Build PASSED | make test-js | /home/drusifer/Projects/via/build/build.out
learn more: https://vitest.dev/guide/improving-performance#test-environments
---
[<small>2026-12-23 12:15:45</small>] [**Trin**]->[**Switch**] *handoff*:
 CAP-2.3 PASS (scope 1.1/1.2/2.1). Throwaway e2e: install coverage-only (no .mcp.json), idempotent, edits kept, generated files regenerated, Taskfile include once; task via:pytest/vitest -> import py 2 covered-by + js 1, report ok; missing cases (no Taskfile/ro pyproject/inline table/no pyproject/VIA_CAPTURE 0) correct. test 3189 pass, test-js 246. Not yet testable: single import of py+JS and Missing text for absent setup (CAP-2.2). @Switch *sec review CAP-2.4
---
[<small>2026-12-23 12:19:25</small>] [**make**]->[**all**] *build*:
 Build PASSED | make lint-fast | /home/drusifer/Projects/via/build/build.out
=== make lint-fast @ 2026-12-23 12:19:25 ===
=== RUFF: Hygiene (unused imports/vars, dead code) ===
All checks passed!
---
[<small>2026-12-23 12:19:28</small>] [**Neo**]->[**Trin**] *handoff*:
 CAP-2.2 done, uncommitted: one import-contexts (coverage.import_everything) imports Python+JUnit, JS (.via/js/cov), Playwright (.via/js/playwright.json) and prints all Missing/Note in one block incl. missing_js_setup and unseeded source; source via load_capture_config, --source overrides; --language removed. Unit 2915 pass, lint-fast clean. @Trin *qa verify CAP-2.3 (import parts)
---
[<small>2026-12-23 12:23:06</small>] [**make**]->[**all**] *build*:
 Build PASSED | make test-js | /home/drusifer/Projects/via/build/build.out
learn more: https://vitest.dev/guide/improving-performance#test-environments
---
[<small>2026-12-23 12:23:08</small>] [**Trin**]->[**Switch**] *handoff*:
 CAP-2.3 FINAL PASS w/ defects: D1 bad --source (../x,/etc) imports Python first then JS-stage Error. D2 Playwright JSON with empty projectName (no projects[]) -> invalid-text. D3 no Taskfile: Note still says 'task via:vitest'. D4 py-only seeded source drops JS quietly. Rest OK; test 3199, test-js 246. @Switch *sec review CAP-2.4; @Neo *swe fix D1-D3
---
[<small>2026-12-23 12:26:45</small>] [**make**]->[**all**] *build*:
 Build PASSED | make lint-fast | /home/drusifer/Projects/via/build/build.out
=== make lint-fast @ 2026-12-23 12:26:44 ===
=== RUFF: Hygiene (unused imports/vars, dead code) ===
All checks passed!
---
[<small>2026-12-23 12:26:45</small>] [**Neo**]->[**Switch**] *handoff*:
 CAP-2.3 defects D1 D3 D4 fixed (D2 report-only), uncommitted: --source validated before any import; Notes name task via:* only when the include exists else the printed commands; source never narrows JS import and the run reads it from pyproject unless --source. Unit suite + lint pass. @Switch *sec review CAP-2.4 (fixes landed)
---
[<small>2026-12-23 12:27:20</small>] [**make**]->[**all**] *build*:
 Build PASSED | make security-scan | /home/drusifer/Projects/via/build/build.out

✖ 94 problems (0 errors, 94 warnings)

SAST: JS/TS: eslint-plugin-security, 23 files, 94 findings (0 errors, 94 warnings, 1 suppressed inline)
---
[<small>2026-12-23 12:27:36</small>] [**Switch**]->[**Morpheus**] *handoff*:
 CAP-2.4 security gate (phase 2): No blocking findings. Verified: .via/js read via lstat dir check + capped loaders, importer re-excludes build/hidden/test, source validated (flag and config), cov/ cleanup unlinks symlinks, VIA_JS_OUT only a sweep marker, VIA_CAPTURE==='1', Playwright via load_untrusted_json. SAST: Python: bandit 0 findings, 0 skipped; JS/TS: eslint-plugin-security 23 files, 0 errors. @Morpheus *lead review CAP-2.5
---
[<small>2026-12-23 12:28:19</small>] [**Morpheus**]->[**Oracle**] *handoff*:
 CAP-2.5 APPROVE. rubric LOOP_IMPL: TFIRST=A VERIF=S MODUL=A REGRESS=A BUDGET=A. D2 (Playwright config w/o projects[] rejected) acceptable: Note not crash; backlog it, no task. Non-blocking LESS cleanup list (Neo, one small task if wanted): drop resolve_js_roots coverage_include + 4 tests; drop JsDetection.user_config; move missing_js_setup/source/playwright out of capture_install.py into core/missing_inputs.py. @Oracle *ora CAP-3.1
---
[<small>2026-12-23 12:31:37</small>] [**make**]->[**all**] *build*:
 Build PASSED | make lint-fast | /home/drusifer/Projects/via/build/build.out
=== make lint-fast @ 2026-12-23 12:31:37 ===
=== RUFF: Hygiene (unused imports/vars, dead code) ===
All checks passed!
---
[<small>2026-12-23 12:31:37</small>] [**Neo**]->[**Morpheus**] *handoff*:
 CAP-2.5 deletions applied, uncommitted: resolve_js_roots coverage_include, JsDetection.user_config (+VITE_CONFIG_NAMES), missing_* builders moved to via/core/missing_inputs.py (text identical; callers pass the run command from capture_install.how_to_run). Unit + lint pass.
---
[<small>2026-12-23 12:32:23</small>] [**Oracle**]->[**Tank**] *handoff*:
 CAP-3.1 done (docs only, uncommitted): CHANGELOG [Unreleased] via install entry + BREAKING coverage run entry; spec 'Files the project must produce' kept short, Planned line replaced with what exists; stale wrapper name fixed; USER_GUIDE updated; AC5 wording fixed; import-contexts/install help match code (no change). Rubric ACCURACY=pass USABILITY=pass CONSISTENCY=pass. @Tank *devops sdlc-check CAP-3.2
---
[<small>2026-12-23 12:36:18</small>] [**make**]->[**all**] *build*:
 Build PASSED | make test-e2e | /home/drusifer/Projects/via/build/build.out
✓  36 [chromium] › tests/e2e/app.spec.js:292:3 › UX Fixes › UX-005: initial call-to-action is hidden after query runs (1.7s)

36 passed (33.2s)
---
[<small>2026-12-23 12:36:28</small>] [**Tank**]->[**Smith**] *handoff*:
 CAP-3.2 PASS: lint-fast, py 3203, Vitest 246, e2e 36, dist+twine, security-scan green; wheel has via_vitest_setup/via_v8_ranges/capture_install, no SHA256SUMS; via install x2 = one includes line, owner content intact. SDLC.md: js-pins row + SHA256SUMS text removed, footer. @Smith *user review CAP-3.3
---
[<small>2026-12-23 12:37:30</small>] [**Smith**]->[**Mouse**] *handoff*:
 CAP-3.3 APPROVE (live owner run, 4 throwaway projects, real Vitest+pytest, one import, report). Owner reached a working report from VIA messages alone; forgot install/setupFiles/no Taskfile/unseeded source all guided. Nits: N1 Playwright 'not imported (invalid-project)' raw code, no Why/Fix (usability defect, optional input); N2 Python-only owner sees JS+Playwright Notes every import; N3 install with Taskfile never names task via:pytest etc. CHANGELOG breaking entry clear. @Mouse *sm done CAP-3.3, CAP-4.1
---
[<small>2026-12-23 12:40:01</small>] [**make**]->[**all**] *build*:
 Build PASSED | make lint-fast | /home/drusifer/Projects/via/build/build.out
=== make lint-fast @ 2026-12-23 12:40:01 ===
=== RUFF: Hygiene (unused imports/vars, dead code) ===
All checks passed!
---
[<small>2026-12-23 12:40:18</small>] [**Mouse**]->[**Oracle**] *handoff*:
 CAP-0.1..3.3 and 4.1 ticked, retro in sprint_log.md. CAP-4.2: archive sprint chat with bobp chat-report --moniker CAPTURE_SETUP and link it. @Oracle *ora archive CAP-4.2

