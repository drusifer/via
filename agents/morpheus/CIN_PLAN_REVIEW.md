# CIN-0.3 Plan review (Sprint Coverage Inputs, Tier 2) - 2026-12-22

Verdict: REJECT (board-only corrections, no design rework). Re-approval is a read-only recheck of the board once Mouse applies M1-M3.

rubric PLAN: SIZE=FAIL GATE=PASS VERIF=FAIL ALIGN=FAIL OWNER=PASS LEVEL=PASS

## Rubric evidence
- SIZE FAIL: Phase 6 has six tasks (CIN-6.1 to 6.6); the rule is 1-3 per phase. Phases 0-5 pass (3,1,3,2,3,1).
  Smallest fix: split into Phase 6 (CIN-6.1 Tank, 6.2 Oracle, 6.3 Smith: conformance and acceptance) and Phase 7 (CIN-6.4 Mouse, 6.5 Cypher, 6.6 Oracle: retro, launch, archive). Renumber or keep IDs; move the dependency sentence.
- GATE PASS: no new language, runtime, dependency or make target (stdlib ElementTree and json only), so no Tank Phase 0. Sprint ends with Tank sdlc-check (CIN-6.1). Security gates 2.2 and 4.2 and the mandatory scan are scheduled.
- VERIF FAIL: CIN-1.1 verifies with `bobp make test-q ARGS=...`, but the Makefile has no `test-q` target (only `test` with FILE and ARGS). Fix: `bobp make test FILE=tests/unit/test_coverage_inputs.py ARGS="-k 'coverage or junit'"` (plus the other touched test files). All other tasks name concrete commands or inspections.
- ALIGN FAIL (minor): CIN-1.1 Trace omits STORY-VIA-CIN-2 AC5 (wording), which is exactly what W1-W6 implement, and says only "apply Smith's wording changes". Fix: Trace gains AC5 and the description names W1-W6 (agents/smith/state.md "CIN-0.2 Gate 1/2"), and verification asserts each of W1-W6 in a test. Also add the Security findings S1-S4 below, with their STORY-VIA-CIN-1 AC4 trace.
- OWNER PASS. LEVEL PASS: CIN-1.1 stays L3 once S1-S4 are in; it is one coherent hardening increment in two files, and splitting would only add handoffs. If Neo prefers, ship wording and security fixes as two commits under the one task.

## Traceability
CIN-1 AC1-4: 1.1, 2.1, 2.2. CIN-2 AC1-3: 1.1, 2.1. AC4: 3.1, 3.2, 4.x. AC5: 1.1, 4.2 (escape), 6.3. CIN-3 AC1: 5.1. Phase order (importer, gates, surfaces, gates, docs, closeout) is sound: surfaces consume a stable MissingInput contract. The flaw: Phase 1 hardening is the contract owner, so S1-S4 and W1-W6 must land before 3.x, which the board already enforces.

## Security surface with the importer in view (for Neo in 1.1, verified by Switch in 2.2)
- S1 (verified defect, REQUIRED): the DTD pre-check `_DTD = rb'<!\s*(DOCTYPE|ENTITY)'` is an ASCII byte regex. I reproduced that a UTF-16 document with `<!DOCTYPE ... <!ENTITY x "y">` passes the check and `ET.fromstring` expands the entity. So AC4 "DTD/ENTITY rejected" is not met. Fix: do not rely on a byte regex; use an expat parser with `StartDoctypeDeclHandler`/`EntityDeclHandler` raising (`ET.XMLParser` then `parser.parser.StartDoctypeDeclHandler = ...`), or reject any input that is not UTF-8/ASCII-compatible by BOM and declaration before parsing. Keep the regex only as a cheap early exit. Test: UTF-16 LE and BE DOCTYPE and ENTITY inputs, plus a UTF-8 billion-laughs sample, all raise InputError.
- S2 (REQUIRED): an explicit `--junit PATH` is `Path(junit_path).resolve()`d before use, which follows symlinks, so the symlink refusal in `read_regular_file` never sees a link. Pass the unresolved path (resolve only for display). Same for the explicit coverage `path`. Test: explicit symlink to a JUnit file is refused with a clear message.
- S3 (REQUIRED): `is_json_file` opens the coverage path with plain `open()` before any regular-file check. A FIFO or device given as the path blocks or reads arbitrary files, and `data_file.exists()` follows symlinks. Route the sniff through the same `O_NOFOLLOW|O_NONBLOCK` + `fstat` S_ISREG gate (reuse `read_regular_file` helpers, or read the first bytes via a small function in `untrusted_json`). The SQLite branch (`_covered_lines_by_test`) hands an untrusted file to coverage.py/sqlite: state the residual risk in the docstring and gate it by the same regular-file, non-symlink check; add a size cap if cheap.
- S4 (RECOMMENDED): `_resolve_classname` builds `Path(*parts)` from classname segments that are not checked for `/` or a leading `/`, so an absolute segment makes `root / module` absolute and `is_file()` probes an arbitrary path (existence oracle only; the id string is still derived from parts). Filter parts with a clean-segment test (no separators, no NUL, non-empty). Add a test.
- S5 (note for Switch): worst-case memory is high (128 MB XML tree, 256 MB JSON, 500k ids x 4096 chars). Not blocking; Switch may ask for lower caps in 2.2. Error text uses `safe_display`; keep it that way for new messages (W1 changes).

## Forward notes for Phase 3 (Mouse: add to CIN-3.1 and CIN-3.2 notes; no scope change)
- The report and web surfaces know DB state, not files. Today's helpers take file paths (`missing_coverage(searched)`, `missing_contexts(path)`). Add in `coverage_inputs` one function returning `list[MissingInput]` from DB-state facts (no covered-by edges, no `test_runs`) whose Fix text ends with the `via coverage import-contexts` step. The CLI import and both surfaces then differ only in input, not wording.
- Single source in the browser: `MissingInput` should expose `to_dict()` carrying the fields and the pre-rendered `text`; the UI sets `textContent` (no innerHTML) so the Missing/Why/Fix labels are not re-implemented in JavaScript. This is how CIN-4.3 will check "one source of wording".
- Payload for complete inputs must stay byte-identical (golden): `missing_inputs` is omitted or `[]` only when nothing is missing; assert both.

## Required board changes (Mouse, via `*sm update`)
M1 split Phase 6 (SIZE). M2 correct CIN-1.1 verification command (VERIF). M3 CIN-1.1 Trace and description: add AC5, W1-W6 by reference, S1-S4 (ALIGN). Optional M4: append the forward notes to CIN-3.1/3.2. CIN-1.1 stays held until M1-M3 land.
