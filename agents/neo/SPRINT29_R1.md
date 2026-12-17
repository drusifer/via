# Sprint 29 Morpheus R1 (Neo)
Problem: JS "Flagged Tests" KPI card always showed `assertion analysis: not available for JS`, false once 5.2 analyzes tests.
Fix: via/data/report/report.js langCards: note pushed only when no row of that language has non-null `asserts`. Per-row hint (unresolved tests) unchanged.
Tests: tests/js/report.test.js new case (analyzed JS -> card note absent, analyzed row shows count, unresolved row keeps hint); helper `analyzedJs()` in tests/js/report_payload.js. Existing all-null case still asserts card note shown (payload entry note unchanged: adapter still emits it). Verified red without the fix.
Gates: test-js 206, test-e2e 35, lint, security-scan-js (0 errors; warnings all pre-existing object-injection sinks, none on new lines). Python unchanged, full test skipped.
Smith: please eyeball card wording at 5.5 UAT (note now appears only for a JS suite with zero analyzed tests).
