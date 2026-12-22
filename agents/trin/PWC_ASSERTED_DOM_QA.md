# PWC-10.1 indexed HTML and asserted DOM coverage QA

**PASS.** Verified physical source identity and exact per-page coverage in a scratch index using current repository templates, then audited the final CLI, HTML, MCP and report checks. PWC-10.2 security review is next. [Controlled DOM report](../../coverage/playwright-coverage/trin-dom/controlled-dom-report.html)

## Indexed occurrence and assertion proof

The ordinary `element` lookup returned Query `#run-btn` and `#result-list` at source lines 713 and 738 and the report `#lang-filter` at line 361. `.seg-btn` resolved to nine distinct physical occurrences across the two documents. The independent fixture returned two distinct `.qa-shared` occurrences, and the first span selected the exact multiline opening tag after a non-ASCII prefix. A tag spelled in a comment produced no occurrence. Every checked offset and length selected the authored opening tag, and the stored line matched the opening byte offset. The final focused suite also verified passive parsing of the Python template, including a fixture with executable Python outside its literal, and covered style and raw-text boundaries. [Physical lookup and verified counts](../../coverage/playwright-coverage/trin-dom/verification.json)

| Source document | Asserted occurrences | Eligible occurrences | Asserted controls | Eligible controls |
| --- | ---: | ---: | ---: | ---: |
| Query page | 2 | 110 | 1 | 22 |
| Test quality report | 0 | 187 | 0 | 26 |

The controlled scratch import reused the native 35-case outcome file as fixture data against the current reviewed source revisions. The browser assertion credits `#result-list`. The Run click is interaction evidence, and the checked runtime result card is unmapped. Adding a controlled static markup proof credits `#run-btn` separately. Four requirement rows remain distinct from the element totals. Fourteen report buttons without an authored ID remain eligible and uncredited. This is an independent controlled integration check. Native browser assertion provenance for the requirements was already verified in PWC-8.1. [Previous managed requirement capture](PWC_REQUIREMENT_EVIDENCE_QA.md)

Before indexing, both documents showed unavailable. Current indexed sources with no evidence showed measured zero. Editing the Query source made its inventory unavailable until reindex, after which the old assertions were stale and credited zero. Reindexing two occurrences of the same Run ID kept both physical elements in the denominator. A new assertion following the ID became unmapped rather than crediting either occurrence. An indexed source with no eligible elements showed empty. The final fixture and frontend logs cover failed, partial, passive and ambiguous evidence without numerator credit. The live index, Python coverage and test metadata matched their pre-check hashes.

Verification reused 12 passed CLI/HTML/MCP checks, 114 broader Python checks and 238 JavaScript checks. No additional native browser run was needed. [Entry-point and parser checks](../../coverage/playwright-coverage/neo-dom/python-entries.log) · [Broader Python checks](../../coverage/playwright-coverage/neo-dom/python-verify.log) · [JavaScript checks](../../coverage/playwright-coverage/neo-dom/js.log)
