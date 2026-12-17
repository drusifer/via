# Sprint 29 Task 6.1: report legend and Agent Instructions copy (for @Neo)

Author: Cypher. Source: Trin UAT O1 (agents/trin/SPRINT29_PHASE5_UAT.md). Trace: STORY-VIA-290 AC4.
Neo implements this in `via/data/report/template.html` (and `report.js` only if a label changes). Cypher did not edit them.

## Findings that shape the copy

- The report has no separate smell legend. The only static explanation of smell badges is the Agent Instructions list item at template line ~605 (step "1.5", `Smelly Asserts`) and the fix bullet at ~610 (step 2.2, "Harden smelly assertions"). The coloured-dot legend (`.legend`, ~line 375) only has "Smelly assert" and needs no change.
- Existing mismatch: `SMELL_META` badge labels are `SWALLOWED` and `LOOP/IF ONLY`, but the 1.5 text says `SWALLOWED ASSERT` and `CONDITIONAL ONLY`. The copy below uses the label the user actually sees on the badge, with the Python-flavoured name in the description. If Neo prefers not to change existing wording, keep the old names and only add the two new items; the two new labels must match `SMELL_META` exactly: `NO MATCHER`, `NOT-THROW ONLY`.
- Template lint (C11): the text is static HTML only, no `innerHTML`, no data interpolation. Escape `<`, `>`, `&` as entities as the existing lines do. Keep the 8-space-free `<li>` structure of the neighbours.

## Copy A: replace the whole `<li>` for `Smelly Asserts` (step 1, item 5)

```html
      <li><strong><code>Smelly Asserts</code></strong> — Static AST checks for false-green tests, for Python and JavaScript (Vitest): <code>TAUTOLOGY</code> (<code>assert True</code> / <code>x == x</code>; JS <code>expect(x).toBe(x)</code>), <code>BROAD RAISES</code> (<code>pytest.raises(Exception)</code> without <code>match=</code>; JS <code>toThrow(Error)</code> with no message), <code>SWALLOWED</code> (assert inside a broad <code>try/except</code> or a <code>catch</code> that never rethrows), <code>LOOP/IF ONLY</code> (all assertions inside <code>for</code>/<code>if</code>/<code>catch</code> or a callback that never runs, with no non-empty guard), <code>NO ASSERTS</code> (0 assertions), <code>MOCK ASSERTS</code> (only <code>mock.assert_called*</code> / <code>toHaveBeenCalled*</code> with zero value checks), and two JavaScript-only smells: <code>NO MATCHER</code> (an <code>expect(...)</code> that never reaches a matcher call, e.g. <code>expect(add(1, 2))</code>, so it asserts nothing) and <code>NOT-THROW ONLY</code> (every assertion is <code>.not.toThrow()</code>, which only proves nothing was thrown).</li>
```

## Copy B: replace the "Harden smelly assertions" `<li>` (step 2, item 2) so it covers the new badges

```html
      <li><strong>Harden smelly assertions (don't silence them):</strong> Add <code>assert len(items) &gt; 0</code> before dynamic loops (<code>LOOP/IF ONLY</code>); use <code>with pytest.raises(ConcreteError, match=...)</code> instead of <code>try/except</code> or bare <code>Exception</code> (<code>BROAD RAISES</code>); assert an observable post-condition (DB state, <code>caplog</code>, flag, or spy) even on <code>*_is_safe</code> / <code>*_does_not_raise</code> tests (<code>NO ASSERTS</code>); pair <code>assert_called*</code> with a real behavioral assertion (<code>MOCK ASSERTS</code>). In JavaScript, finish every <code>expect(...)</code> with a matcher, e.g. <code>expect(add(1, 2)).toBe(3)</code> (<code>NO MATCHER</code>), and replace a lone <code>.not.toThrow()</code> with a check of the result or side effect, or <code>toThrow('message')</code> for the error case (<code>NOT-THROW ONLY</code>).</li>
```

## Tests Neo should add or update

1. Template content test (pure string, in the existing report-template test module): the rendered/static template contains `NO MATCHER` and `NOT-THROW ONLY` inside `id="agent-instructions"`, and the `SMELL_META` keys `no-matcher` / `not-throw-only` have labels equal to those strings (so the legend can never drift from the badge).
2. Every `SMELL_META` label appears at least once in the Agent Instructions block (a loop over the labels, so a future smell cannot be added without legend text).
3. Existing hostile-text template lint and the e2e hostile payload test stay green (static text only).
4. If a test asserts the old 1.5 sentence, update it to Copy A; `grep -rn "CONDITIONAL ONLY\|SWALLOWED ASSERT\|Static AST checks" tests` found none at drafting time.
5. Playwright e2e: no new test needed; run `bobp make test-e2e` once as the checkpoint (copy is static text).

## Acceptance (Cypher)

- A reader of the report can learn what `NO MATCHER` and `NOT-THROW ONLY` mean and how to fix each, without leaving the page.
- Copy A and Copy B are used verbatim (wording may only change to fix a factual error; tell Cypher).
