/**
 * Unit tests for the test-quality report front end (via/data/report/report.js, Task 4.3).
 *
 * Focused tests defer initial rendering and call only the units they assert on.
 * Named integration tests retain full rendering and language-event wiring.
 * Real-browser concerns (Tab order, Space/Enter, reload) live in
 * tests/e2e/report.spec.js; everything deterministic is covered here.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { JS, PY, analyzedJs, entries, kpis, mixed, pythonOnly, row } from './report_payload.js';

// Built from a variable: eslint's no-script-url flags any literal that starts with "javascript:", banner text included.
const JS_NAME = 'JavaScript';
const DIR = resolve(import.meta.dirname, '../../via/data/report');
const MARKUP = readFileSync(resolve(DIR, 'template.html'), 'utf8').replace(/<script>[\s\S]*<\/script>/, '');

let ViaReport;
const windows = [];
afterEach(() => { windows.splice(0).forEach(win => win.close()); });
beforeAll(async () => {
  await import('../../via/data/report/report.js');
  ViaReport = window.ViaReport;
});

function mount(payload, hash, renderers, url = 'http://localhost/report.html') {
  const dom = new JSDOM(MARKUP, { url: url + hash, pretendToBeVisual: true });
  windows.push(dom.window);
  const state = ViaReport.initReport(payload, dom.window.document, dom.window, { deferRender: renderers !== null });
  const draw = () => renderers.forEach(name => state.units[name]());
  if (renderers !== null) draw();
  const d = dom.window.document;
  return {
    dom, d, state, w: dom.window,
    $: sel => d.querySelector(sel),
    $$: sel => [...d.querySelectorAll(sel)],
    text: sel => (d.querySelector(sel) || { textContent: '' }).textContent,
    buttons: () => [...d.querySelectorAll('#lang-filter [data-lang]')].filter(b => !b.hidden),
    pressed: () => Object.fromEntries([...d.querySelectorAll('#lang-filter [data-lang]')].map(b => [b.dataset.lang, b.getAttribute('aria-pressed')])),
    click: sel => d.querySelector(sel).dispatchEvent(new dom.window.Event('click', { bubbles: true })),
    rows: () => [...d.querySelectorAll('#tests-tbody tr')],
    view: lang => { state.state.lang = lang; draw(); },
  };
}

const render = (payload, hash = '') => mount(payload, hash, null);
const focus = (payload, renderers, hash = '') => mount(payload, hash, renderers);
const allChips = r => r.click('.chip[data-filter="all"]');

describe('common coverage report', () => {
  it('uses the selected projection for audit, targets, both charts and compatible history', () => {
    const payload = mixed();
    payload.tests.forEach((test, i) => { test.runner = i < 2 ? 'pytest' : 'vitest'; });
    const sourceA = { id: 'captured', label: 'Collector scopes' };
    const model = { version: 1, languages: ['python', 'javascript'], runners: ['pytest', 'vitest'],
      sources: [sourceA], targets: { symbols: [
        { key: 'a', label: 'alpha', path: 'app.py', tests: [1] },
        { key: 'b', label: 'add <img>', path: 'src/m.js', tests: [2] },
      ], requirements: [{ key: 'q', label: 'Query works', path: 'src/m.js', tests: [] }] },
      facets: { requirements: [{ id: 'reviewed', label: 'Reviewed' }] }, selections: {},
    };
    const selection = (key, indices, targets) => ({ key, availability: 'measured', targets,
      measured_targets: targets, covered_targets: targets, covered: targets.length, eligible: targets.length,
      measured: targets.length, percentage: 100, scopes: [{ runner: 'all', roots: ['.'], status: 'measured' }],
      totals: { tests: indices.length, duration: 1, measured_tests: indices.length, flagged: 0 },
      tests: indices.map(index => ({ index, covered: 1, coverage_status: 'measured', flag: 'ok' })),
      scatter: indices.map(index => ({ index, flag: index === 1 ? 'slow-low' : 'ok', covered: 1, duration: 0.2 })),
      breadth: Array.from({ length: 20 }, (_, i) => i === 19 ? [indices.length, 0.2, 1] : [0, 0, 0]), files: [],
    });
    model.selections['symbols|all|all|captured'] = selection('all', [1, 2], [0, 1]);
    model.selections['symbols|all|all|captured'].tests.push({ index: 0, covered: null, coverage_status: 'not-collected' });
    payload.tests[0].covered = 99;
    model.selections['symbols|vitest|all|captured'] = selection('vitest', [2], [1]);
    model.selections['requirements|vitest|all|reviewed'] = {
      ...selection('requirement', [2], [0]), evidence: [{ target: 0, index: 2, status: 'verified' }],
    };
    payload.coverage_projection = model;
    payload.coverage.baseline = { snapshot: { recorded_at: '2025-01-01', total_dur: 3.8,
      coverage_by_lang: { python: { kind: 'module', cov_pct: 80 }, javascript: { kind: 'symbol', cov_pct: 93 } } } };
    payload.coverage.history = { runs: [{ recorded_at: '2026-01-01', projection: { selections: {
      'symbols|all|all|captured': { ...selection('all', [1], [0]), scopes: undefined,
        scatter: [['raw legacy identifier', 40, 50, 'ok']], files: undefined },
    } } }, { recorded_at: '2026-01-02' }] };
    const r = mount(payload, '', null, 'file:///tmp/modern-report.html');
    r.w.history.replaceState = () => { throw new r.w.DOMException('File origin', 'SecurityError'); };
    const hoverPoint = () => {
      const graph = r.$('#scatter-box svg');
      const dot = graph.querySelector('circle:last-of-type');
      graph.getScreenCTM = () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 });
      graph.dispatchEvent(new r.w.MouseEvent('pointermove', {
        clientX: Number(dot.getAttribute('cx')) + 6, clientY: Number(dot.getAttribute('cy')),
      }));
      return graph;
    };
    expect(r.text('#coverage-measurement')).toBe('2 of 2 covered (100%)');
    expect(r.$('#report-filters').hidden).toBe(false);
    for (const [control, group] of [
      ['#runner-filter', '#report-scope-filters'],
      ['#coverage-source', '#report-scope-filters'],
      ['#history-baseline', '#report-chart-filters'],
    ]) expect(r.$(control).closest('fieldset')).toBe(r.$(group));
    expect(r.$('#coverage-spectrum').contains(r.$('#spectrum-controls'))).toBe(true);
    expect(r.$('#test-audit-card').contains(r.$('#search-input'))).toBe(true);
    expect(r.$('#coverage-section').contains(r.$('#coverage-target-status'))).toBe(true);
    expect(r.$('#test-audit-card').nextElementSibling).toBe(r.$('#coverage-section'));
    expect(r.text('#spectrum-content')).toContain('Breadth');
    expect(r.text('#spectrum-content')).toContain('95–100');
    expect(r.text('#spectrum-content')).toContain('Tests per band');
    expect(r.text('#spectrum-content')).toContain('2 tests');
    r.click('#spectrum-controls [data-spectrum-mode="time"]');
    expect(r.$$('#spectrum-controls .active')).toEqual([r.$('#spectrum-controls [data-spectrum-mode="time"]')]);
    expect(r.$$('#spectrum-controls [aria-pressed="true"]')).toEqual([r.$('#spectrum-controls [data-spectrum-mode="time"]')]);
    expect(r.text('#spectrum-content')).toContain('Recorded seconds per band');
    expect(r.text('#spectrum-content')).toContain('0.200s');
    r.click('#spectrum-controls [data-spectrum-mode="coverage"]');
    expect(r.$$('#spectrum-controls .active')).toEqual([r.$('#spectrum-controls [data-spectrum-mode="coverage"]')]);
    expect(r.$$('#spectrum-controls [aria-pressed="true"]')).toEqual([r.$('#spectrum-controls [data-spectrum-mode="coverage"]')]);
    expect(r.rows()).toHaveLength(3);
    expect(r.$$('#scatter-box circle')).toHaveLength(2);
    expect(r.$('#scatter-box circle[fill="#f97316"]')).toBeTruthy();
    const activeGraph = hoverPoint();
    expect(r.$('#scatter-tip').style.display).toBe('block');
    expect(r.text('#scatter-tip')).toContain('Duration: 0.2s · Symbols covered: 1');
    activeGraph.dispatchEvent(new r.w.MouseEvent('pointermove', { clientX: 0, clientY: 0 }));
    expect(r.$('#scatter-tip').style.display).toBe('none');
    expect(r.text('#spectrum-status')).toContain('1 test without recorded duration');
    expect(r.text('#tool-footer')).toContain('pytest');
    expect(r.text('#tool-footer')).toContain('Vitest');
    expect(r.$('#coverage-target-status')).toBeTruthy();
    expect(r.$('#coverage-test-lookup')).toBeTruthy();
    expect(r.text('#agent-instructions')).toContain('comparable source inventories');
    expect(r.text('#agent-instructions')).toContain('Apply Merge Test Method to a contained pair');
    expect(r.text('#agent-instructions')).not.toContain('Python compares branch arcs');
    expect(r.text('#agent-instructions')).toContain('--playwright-js');
    expect(r.$('#files-tbody').closest('.card').querySelector('.section-head .meta').textContent)
      .toBe('Top 25 files by summed per-test duration');
    expect(r.$('#overlap-note').hidden).toBe(true);
    r.click('th[data-sort="cov"]');
    expect(r.rows().at(-1).id).toBe('test-result-0');
    r.click('th[data-sort="cov"]');
    expect(r.rows().at(-1).id).toBe('test-result-0');
    r.click('#test-result-1 button');
    expect(r.text('#coverage-test-label')).toContain('test_ok');
    expect(r.$$('#sym-pills button')).toHaveLength(1);
    expect(r.text('#sym-pills')).toContain('alpha');
    r.click('#coverage-test-lookup button');
    expect(r.$$('#sym-pills button')).toHaveLength(2);
    expect(r.text('#ba-meta')).toContain('Legacy');
    expect(r.text('#legacy-recorded-values')).toContain('Python statement/branch coverage: 80.0%');
    expect(r.text('#legacy-recorded-values')).toContain('JavaScript covered production symbols: 93.0%');
    expect(r.text('#ba-metrics-tbody')).not.toContain('93.0%');
    r.click('#scatter-mode-toggle [data-mode="before"]');
    expect(r.text('#scatter-baseline-status')).toContain('Showing After');
    r.$('#history-baseline').value = '0';
    r.$('#history-baseline').dispatchEvent(new r.w.Event('change'));
    expect(r.text('#ba-meta')).toContain('Comparable');
    expect(r.$('#legacy-recorded-values').hidden).toBe(true);
    expect(r.$$('#scatter-box circle')).toHaveLength(1);
    const beforeGraph = hoverPoint();
    expect(r.text('#scatter-tip')).toContain('raw legacy identifier');
    beforeGraph.dispatchEvent(new r.w.MouseEvent('pointerleave'));
    expect(r.$('#scatter-tip').style.display).toBe('none');
    expect(r.text('#ba-files-tbody')).toContain('unavailable');
    r.$('#runner-filter').value = 'vitest';
    r.$('#runner-filter').dispatchEvent(new r.w.Event('change'));
    expect(r.rows()).toHaveLength(1);
    expect(r.text('#tool-footer')).not.toContain('pytest');
    expect(r.text('#tool-footer')).toContain('Vitest');
    expect(r.w.location.hash).toContain('runner=vitest');
    expect(r.text('#coverage-measurement')).toBe('1 of 1 covered (100%)');
    expect(r.$('#sym-summary img')).toBeNull();
    r.$('#coverage-kind').value = 'requirements';
    r.$('#coverage-kind').dispatchEvent(new r.w.Event('change'));
    expect(r.text('#coverage-measurement')).toBe('1 of 1 verified (100%)');
    expect(r.$('#overlap-note').hidden).toBe(false);
    expect(r.text('#overlap-note')).toBe('Coverage, unique symbols, efficiency and overlap apply to Symbols.');
    expect(r.$('#coverage-spectrum').hidden).toBe(true);
    expect(r.$('#requirements-card').hidden).toBe(true);
    r.click('#sym-tests-tbody a');
    expect(r.d.activeElement.id).toBe('test-result-2');
  });
});

describe('Playwright result rows', () => {
  it('intersects runner and language filters and keeps result-only rows out of code metrics', () => {
    const payload = mixed();
    const original = ViaReport.buildCoverageSpectrum(payload);
    payload.tests.forEach(t => { t.runner = t.lang === 'javascript' ? 'vitest' : 'pytest'; });
    payload.runner_summary = {
      pytest: {}, vitest: {}, playwright: {
        published: { tests: 1, started_at: '2026-12-21T22:00:00Z' },
        latest: { status: 'partial', tests: 1, selection: 'shard 1/2' },
      },
    };
    payload.tests.push({
      test_id: 'playwright:browser', title: 'Query <img src=x> result',
      file: 'tests/e2e/query.spec.js', lang: 'javascript', runner: 'playwright',
      coverage_status: 'not-collected', dur: 2.5, outcome: 'flaky', expected_status: 'passed',
      final_status: 'passed', project: 'chromium',
      attempts: [{ status: 'failed', duration_seconds: 1 }, { status: 'passed', duration_seconds: 1.5 }],
    });
    expect(ViaReport.buildCoverageSpectrum(payload)).toEqual(original);
    const r = render(payload);
    const select = r.$('#runner-filter');
    select.value = 'playwright';
    select.dispatchEvent(new r.w.Event('change'));
    expect(r.rows()).toHaveLength(1);
    expect(r.rows()[0].textContent).toContain('Query <img src=x> result');
    expect(r.rows()[0].querySelector('img')).toBeNull();
    expect(r.rows()[0].textContent).toContain('Code coverage not collected');
    expect(r.text('#runner-totals')).toContain('2.500s recorded');
    expect(r.text('#playwright-freshness')).toContain('Latest partial capture: shard 1/2');
    r.click('#lang-filter [data-lang="python"]');
    expect(r.$('#empty-state')).toBeTruthy();
    expect(r.$('#playwright-freshness').hidden).toBe(true);
  });

  it('shows a measured browser zero separately from unavailable and uncollected coverage', () => {
    const payload = mixed();
    payload.runner_summary = { playwright: {} };
    const browser = (title, coverage_status, cov) => ({
      test_id: `playwright:${title}`, title, file: 'tests/e2e/app.spec.js', lang: 'javascript',
      runner: 'playwright', project: 'chromium', dur: 0.1, status: 'pass', outcome: 'expected',
      coverage_status, cov,
    });
    payload.tests.push(browser('Measured zero', 'measured', 0), browser('Unavailable', 'unavailable', null),
      browser('Uncollected', 'not-collected', null), browser('Query result', 'measured', 1));
    payload.symbols.push(['via/web/static/app.js:runQuery', 'function', [payload.tests.length - 1], 'javascript']);
    const r = render(payload);
    const rows = new Map(r.$$('tr[data-runner="playwright"]').map(row => [row.cells[2].firstChild.textContent, row]));
    expect(rows.get('Measured zero').cells[4].textContent).toBe('0');
    expect(rows.get('Measured zero').textContent).toContain('Chromium JavaScript');
    expect(rows.get('Unavailable').textContent).toContain('Browser code coverage unavailable');
    expect(rows.get('Uncollected').textContent).toContain('Code coverage not collected');
    r.$('#sym-search').value = 'via/web/static/app.js:runQuery';
    r.$('#sym-search').dispatchEvent(new r.w.Event('input'));
    expect(r.text('#sym-tests-tbody')).toContain('Query result');
  });
});

describe('requirement verification', () => {
  it('shows the four statuses and navigates to the linked test using an exact report row', () => {
    const payload = mixed();
    const testId = payload.tests[0].test_id;
    payload.requirements = {
      counts: { verified: 1, failed: 1, 'not-run': 1, 'missing-test': 1 },
      items: [
        { title: 'Query control', status: 'verified', tests: [{
          test_id: testId, title: 'Run control <img>', path: 'tests/unit/control.py', line: 17,
          assertion: 'Checks the Run control ID', status: 'verified', flaky: true,
        }] },
        { title: 'Query result', status: 'failed', tests: [{
          title: 'Matching result', path: 'tests/e2e/query.spec.js', line: 21, status: 'failed',
          assertion_result: 'unverified',
        }] },
        { title: 'Keyboard access', status: 'not-run', tests: [{
          title: 'Keyboard shortcuts', path: 'tests/e2e/report.spec.js', line: 52,
          status: 'not-run', stale: true,
        }] },
        { title: 'Focus ring', status: 'missing-test', tests: [] },
      ],
    };
    const r = render(payload, '#lang=javascript');
    expect(r.text('#requirements-summary')).toBe('1 of 4 verified');
    expect(r.$$('#requirements-tbody tr td:nth-child(2)').map(td => td.textContent))
      .toEqual(['Verified', 'Failed', 'Not run', 'Missing test']);
    expect(r.text('#requirements-tbody')).toContain('Assertion outcome unverified');
    expect(r.text('#requirements-tbody')).toContain('Stale evidence');
    expect(r.text('#requirements-tbody')).toContain('Flaky');
    expect(r.$('#requirements-tbody img')).toBeNull();
    r.click('#requirements-tbody a');
    expect(r.d.activeElement.id).toBe('test-result-0');
    expect(r.d.activeElement.textContent).toContain(testId);
  });
});

describe('asserted DOM coverage', () => {
  it('filters source occurrences and distinguishes unavailable, empty, and measured zero', () => {
    const payload = mixed();
    payload.dom_coverage = { pages: [
      { title: 'Query', status: 'available', path: 'via/web/template.py', eligible: 2, asserted: 1,
        controls: { eligible: 1, asserted: 0 }, elements: [
          { tag: 'button', name: '#run', target_key: 'run', line: 10, control: true, asserted: false },
          { tag: 'div', name: '<img src=x>', target_key: 'results', line: 14, control: false, asserted: true },
        ], evidence: [
          { target: 'run', selector: '#run', title: 'Query test', path: 'tests/query.js', line: 1,
            status: 'interaction', test_id: payload.tests[0].test_id },
          { target: 'dynamic', selector: '.result', title: 'Query test', path: 'tests/query.js', line: 2,
            status: 'unmapped' },
        ] },
      { title: 'Missing', status: 'unavailable' },
      { title: 'Empty', status: 'empty', eligible: 0, controls: { eligible: 0 } },
    ] };
    const r = render(payload);
    expect(r.text('#dom-summary')).toBe('1 of 2 elements asserted');
    expect(r.text('#dom-tbody')).toContain('via/web/template.py:10');
    expect(r.$('#dom-tbody img')).toBeNull();
    expect(r.text('#dom-evidence-tbody')).toContain('Interaction');
    expect(r.text('#dom-evidence-tbody')).toContain('Unmapped');
    r.click('#dom-evidence-tbody a');
    expect(r.d.activeElement.id).toBe('test-result-0');
    const checkbox = r.$('#dom-controls');
    checkbox.checked = true;
    checkbox.dispatchEvent(new r.w.Event('change'));
    expect(r.text('#dom-summary')).toBe('0 of 1 controls asserted');
    expect(r.$$('#dom-tbody tr')).toHaveLength(1);
    expect(r.text('#dom-tbody')).toContain('Uncovered');
    const select = r.$('#dom-page');
    select.value = '1';
    select.dispatchEvent(new r.w.Event('change'));
    expect(r.text('#dom-summary')).toContain('Source inventory unavailable');
    select.value = '2';
    select.dispatchEvent(new r.w.Event('change'));
    expect(r.text('#dom-summary')).toContain('No eligible controls');
  });
});

describe('pure helpers', () => {
  it('only the allow-listed languages survive', () => {
    expect(ViaReport.safeLang('javascript')).toBe('javascript');
    for (const bad of ['ruby', '<img>', '', null, undefined, 'JAVASCRIPT']) expect(ViaReport.safeLang(bad)).toBe('python');
  });

  it('parses the hash against the allow-list and the languages present', () => {
    const both = ['python', 'javascript'];
    expect(ViaReport.parseHash('#lang=javascript', both)).toBe('javascript');
    expect(ViaReport.parseHash('#lang=python', both)).toBe('python');
    expect(ViaReport.parseHash('#lang=all', both)).toBe('all');
    expect(ViaReport.parseHash('#lang=javascript', ['python'])).toBe('all');
    for (const bad of ['', '#', '#lang=', '#lang=ruby', '#lang=javascript&x=1', '#lang=<img src=x onerror=1>', '#x=lang=python', 'lang=python', null, 5]) {
      expect(ViaReport.parseHash(bad, both)).toBe('all');
    }
  });

  it('builds the hash only for an allow-listed language', () => {
    expect(ViaReport.hashFor('all')).toBe('');
    expect(ViaReport.hashFor('javascript')).toBe('#lang=javascript');
    expect(ViaReport.hashFor('<script>')).toBe('#lang=python');
  });

  it('writes the three banner forms', () => {
    const base = { id: 'javascript', name: 'JavaScript', ran: false, reason: 'disabled', detail: 'disabled by --no-js' };
    expect(ViaReport.bannerText({ ...base, status: 'ran-unknown' })).toBe(`${JS_NAME}: not run (disabled by --no-js)`);
    expect(ViaReport.bannerText({ ...base, status: 'stale', last_run: '2026-12-01T00:00:00' }))
      .toBe(`${JS_NAME}: not run (disabled by --no-js) - showing results from 2026-12-01T00:00:00`);
    expect(ViaReport.bannerText({ ...base, status: 'no-data' })).toBe(`${JS_NAME}: not run (disabled by --no-js) - no data`);
    expect(ViaReport.bannerText({ ...base, ran: true })).toBeNull();
    expect(ViaReport.bannerText({ ...base, detail: null, reason: 'not-installed', status: 'no-data' }))
      .toBe(`${JS_NAME}: not run (tool not installed) - no data`);
  });

  it('writes the empty-state copy', () => {
    expect(ViaReport.languageEmptyText({ name: 'JavaScript', tests: 0, ran: false, detail: 'node was not found', fix: 'install node' }))
      .toBe('No JavaScript results: JavaScript was not run (node was not found). Fix: install node.');
    expect(ViaReport.languageEmptyText({ name: 'JavaScript', tests: 0, ran: true, include: '**/*.test.js' }))
      .toBe('No JavaScript tests were found. JavaScript ran and discovered 0 tests (include: **/*.test.js).');
    expect(ViaReport.languageEmptyText({ name: 'JavaScript', tests: 3, ran: true })).toBeNull();
    expect(ViaReport.noMatchText(7)).toBe('No tests match the current filters. Clear filters to see all 7 tests.');
  });

  it('writes the nothing-flagged copy for the default view', () => {
    expect(ViaReport.noFlaggedText('', 3)).toBe('No tests flagged. Select All Tests to see all 3 tests.');
    expect(ViaReport.noFlaggedText('Python', 3)).toBe('No Python tests flagged. Select All Tests to see all 3 Python tests.');
    expect(ViaReport.noFlaggedText('JS', 4)).toBe('No JS tests flagged. Select All Tests to see all 4 JS tests.');
    expect(ViaReport.noFlaggedText('', 1)).toBe('No tests flagged. Select All Tests to see the 1 test.');
    expect(ViaReport.noFlaggedText('Python', 1)).toBe('No Python tests flagged. Select All Tests to see the 1 Python test.');
  });

  it('treats a failed test as flagged and a skipped one as not', () => {
    expect(ViaReport.isFlagged({ flag: 'ok', failed: true })).toBe(true);
    expect(ViaReport.isFlagged({ flag: 'skipped', skipped: true })).toBe(false);
    expect(ViaReport.isFlagged({ flag: 'slow-low' })).toBe(true);
    expect(ViaReport.langOfId('a/b.test.tsx::x')).toBe('javascript');
    expect(ViaReport.langOfId('tests/test_a.py::x')).toBe('python');
  });
});

describe('focused renderer helpers', () => {
  it('formats missing, finite and signed values without inventing a number', () => {
    expect(ViaReport.num(1.2345, 2)).toBe('1.23');
    expect(ViaReport.num('2.5', 1)).toBe('2.5');
    for (const value of [null, undefined, NaN, Infinity, 'unknown']) expect(ViaReport.num(value, 2)).toBe('—');
    expect(ViaReport.signed(1.5, 's')).toBe('+1.5s');
    expect(ViaReport.signed(-2, '%')).toBe('-2%');
    expect(ViaReport.signed(0)).toBe('0');
  });

  it('prefers a recorded reason detail and falls back to an honest unknown reason', () => {
    expect(ViaReport.reasonText({ detail: '<img onerror=1>', reason: 'disabled' })).toBe('<img onerror=1>');
    expect(ViaReport.reasonText({ reason: 'not-installed' })).toBe('tool not installed');
    expect(ViaReport.reasonText({ reason: 'not-a-reason' })).toBe('reason unknown');
    expect(ViaReport.reasonText(null)).toBe('reason unknown');
  });

  it('builds inert text, nested children and namespaced SVG without rendering a report', () => {
    const dom = new JSDOM('<!doctype html>');
    windows.push(dom.window);
    const { el, svg, badge } = ViaReport.builders(dom.window.document);
    const node = el('div', { title: '<img>', hidden: false, 'data-ready': true, 'data-empty': null },
      ['<script>alert(1)</script>', [null, false, 0, el('b', { text: 'safe' })]], badge('FAILED', 'b-zero'));
    expect(node.textContent).toBe('<script>alert(1)</script>0safeFAILED');
    expect(node.querySelectorAll('script, img')).toHaveLength(0);
    expect(node.getAttribute('title')).toBe('<img>');
    expect(node.hasAttribute('hidden')).toBe(false);
    expect(node.hasAttribute('data-empty')).toBe(false);
    expect(node.getAttribute('data-ready')).toBe('');
    expect(node.querySelector('.badge.b-zero').textContent).toBe('FAILED');
    const circle = svg('circle', { cx: 2, title: '<img>', unused: null });
    expect(circle.namespaceURI).toBe('http://www.w3.org/2000/svg');
    expect(circle.getAttribute('cx')).toBe('2');
    expect(circle.hasAttribute('unused')).toBe(false);
  });

  it('builds one KPI card with inert copy, a delta and its source scope', () => {
    const r = focus(mixed(), []);
    const card = r.state.units.card({ label: '<img>', val: '4', delta: '+1', deltaCls: 'b-zero', subs: ['<script>'], scope: 'src' });
    expect(card.querySelector('.kpi-label').textContent).toBe('<img>');
    expect(card.querySelector('.kpi-val').textContent).toBe('4');
    expect(card.querySelector('.kpi-delta.b-zero').textContent).toBe('+1');
    expect(card.querySelector('.kpi-scope').textContent).toBe('Source scope: src');
    expect(card.querySelectorAll('img, script')).toHaveLength(0);
    expect(r.$('#kpi-grid').childElementCount).toBe(0);
  });

  it('derives language card values without painting the page', () => {
    const r = focus(mixed(), []);
    const cards = r.state.units.langCards('javascript');
    expect(cards.map(card => card.label)).toEqual(['Suite Duration', 'Slow Test Time', 'Flagged Tests', 'Symbol Coverage']);
    expect(cards.find(card => card.label === 'Flagged Tests').val).toBe('2');
    expect(cards.every(card => card.scope === 'src')).toBe(true);
    expect(r.$('#kpi-grid').childElementCount).toBe(0);
  });

  it('filters by language, flags and search before sorting the matching rows', () => {
    const r = focus(mixed(), []);
    const state = r.state.state;
    const rows = r.state.units.filteredRows;
    state.lang = 'javascript';
    expect(rows().map(test => test.test_id)).toEqual([JS + 'slow add', JS + 'fails sub']);
    state.flag = 'all';
    state.q = 'ADD';
    state.sort = { col: 'test_id', dir: 1 };
    expect(rows().map(test => test.test_id)).toEqual([JS + 'fast add', JS + 'slow add']);
    state.q = 'not-in-any-test';
    expect(rows()).toEqual([]);
    expect(r.rows()).toHaveLength(0);
  });

  it('announces only the current language and keeps uncounted skipped tests in the label', () => {
    const r = focus(mixed(), []);
    expect(r.state.units.testsLabel()).toBe('5 tests (1 skipped)');
    r.state.state.lang = 'javascript';
    r.state.units.announce();
    expect(r.text('#filter-live')).toBe('Showing 4 tests: JS');
    expect(r.$('#kpi-grid').childElementCount).toBe(0);
  });

  it('chooses the empty-state message from filter state without painting a table', () => {
    const r = focus(mixed(), []);
    expect(r.state.units.emptyMessage()).toEqual({ text: 'No tests flagged. Select All Tests to see all 6 tests.', clear: false });
    r.state.state.q = 'missing';
    expect(r.state.units.emptyMessage()).toEqual({ text: 'No tests match the current filters. Clear filters to see all 6 tests.', clear: true });
    expect(r.rows()).toHaveLength(0);
  });

  it('renders status and smell badges using the public metadata without inherited lookups', () => {
    const r = focus(mixed(), []);
    const bad = row(PY + 'weak', 'python', { failed: true, flag: 'slow-zero', smells: ['not-throw-only', 'constructor'] });
    const cells = r.state.units.signalBadges(bad);
    expect(cells.map(node => node.textContent)).toEqual(['FAILED', 'SLOW + 0 COV', 'NOT-THROW ONLY', 'CONSTRUCTOR']);
    expect(cells[0].classList.contains(ViaReport.FLAG_META.failed.cls)).toBe(true);
    expect(cells[2].querySelector('.badge').classList.contains(ViaReport.SMELL_META['not-throw-only'].cls)).toBe(true);
    const tr = r.state.units.testRow({ ...bad, test_id: '<img>', smell_detail: '<script>' });
    expect(tr.textContent).toContain('<img>');
    expect(tr.textContent).toContain('smell: <script>');
    expect(tr.querySelectorAll('img, script')).toHaveLength(0);
  });
});

describe('language filter', () => {
  it('is a named group of three buttons with counts, All pressed by default', () => {
    const r = focus(mixed(), ['renderFilterButtons']);

    expect(r.$('#lang-filter').getAttribute('role')).toBe('group');
    expect(r.$('#lang-filter').getAttribute('aria-label')).toBe('Filter by language');
    expect(r.buttons().map(b => b.textContent)).toEqual(['All (6)', 'Python (2)', 'JS (4)']);
    expect(r.buttons().every(b => b.tagName === 'BUTTON' && b.type === 'button' && !b.disabled && b.tabIndex >= 0)).toBe(true);
    expect(r.pressed()).toEqual({ all: 'true', python: 'false', javascript: 'false' });
    expect(r.$('#lang-filter-row').hidden).toBe(false);
  });

  it('integration: toggles aria-pressed, the URL hash and the live region', () => {
    const r = render(mixed());

    r.click('#lang-filter [data-lang="javascript"]');

    expect(r.pressed()).toEqual({ all: 'false', python: 'false', javascript: 'true' });
    expect(r.w.location.hash).toBe('#lang=javascript');
    expect(r.text('#filter-live')).toBe('Showing 4 tests: JS');
    expect(r.$('#filter-live').getAttribute('aria-live')).toBe('polite');
    r.click('#lang-filter [data-lang="all"]');
    expect(r.w.location.hash).toBe('');
    expect(r.text('#filter-live')).toBe('Showing 6 tests: All');
  });

  it('integration: applies one state to the KPIs, tables, files, chips and symbol lookup', () => {
    const r = render(mixed());
    allChips(r);
    expect(r.rows()).toHaveLength(6);
    expect(r.$$('.lang-kpis').map(s => s.dataset.lang)).toEqual(['python', 'javascript']);

    r.click('#lang-filter [data-lang="python"]');
    expect(r.rows().map(tr => tr.dataset.lang)).toEqual(['python', 'python']);
    expect(r.$$('.lang-kpis').map(s => s.dataset.lang)).toEqual(['python']);
    expect(r.$$('#files-tbody tr').map(tr => tr.dataset.lang)).toEqual(['python']);
    expect(r.text('#c-all')).toBe('2');
    expect(r.text('#sym-pills')).toContain('alpha');
    expect(r.text('#sym-pills')).not.toContain('add');

    r.click('#lang-filter [data-lang="javascript"]');
    expect(r.rows().map(tr => tr.dataset.lang)).toEqual(Array(4).fill('javascript'));
    expect(r.$$('.lang-kpis').map(s => s.dataset.lang)).toEqual(['javascript']);
    expect(r.text('#c-all')).toBe('4');
    expect(r.text('#sym-pills')).toContain('add');
    expect(r.text('#sym-pills')).not.toContain('alpha');
    expect(r.text('#uncov-syms-tbody')).toContain('src/m.js:sub');
    expect(r.text('#uncov-syms-tbody')).not.toContain('lonely');
  });

  it('redraws the scatter plot for the selected language', () => {
    const r = focus(mixed(), ['renderScatter']);
    const dots = () => r.$$('#scatter-box circle').length;

    expect(dots()).toBe(6);
    r.view('javascript');
    expect(dots()).toBe(4);
    r.view('python');
    expect(dots()).toBe(2);
  });

  it('restores the language from the hash on load', () => {
    const r = focus(mixed(), ['renderFilterButtons', 'renderKpis'], '#lang=javascript');

    expect(r.pressed().javascript).toBe('true');
    expect(r.$$('.lang-kpis').map(s => s.dataset.lang)).toEqual(['javascript']);
  });

  it('integration: follows hashchange (back/forward) without rewriting the hash', () => {
    const r = render(mixed());
    r.w.location.hash = '#lang=python';
    r.w.dispatchEvent(new r.w.HashChangeEvent('hashchange'));

    expect(r.pressed().python).toBe('true');
    expect(r.w.location.hash).toBe('#lang=python');
  });

  it('integration: ignores a hostile or unknown hash and never puts it in the page', () => {
    const hostile = '#lang=%3Cimg%20src%3Dx%20onerror%3D1%3E';
    for (const hash of [hostile, '#lang=<img src=x onerror=1>', '#lang=ruby', '#lang=javascript"onmouseover="x']) {
      const r = render(mixed(), hash);
      expect(r.pressed().all).toBe('true');
      expect(r.d.body.innerHTML).not.toContain('onerror');
      expect(r.d.body.innerHTML).not.toContain('onmouseover');
      expect(r.$$('img')).toHaveLength(0);
    }
  });

  it('falls back to All when the hash names a language that is not in the report', () => {
    const r = focus(pythonOnly(), [], '#lang=javascript');

    expect(r.state.state.lang).toBe('all');
  });

  it('integration: moves focus to the empty-state message when a filter yields no rows', () => {
    const r = render(mixed());
    r.click('#lang-filter [data-lang="python"]');
    r.click('.chip[data-filter="slow-0uniq"]');

    const empty = r.$('#empty-state');
    expect(empty.textContent).toBe('No tests match the current filters. Clear filters to see all 6 tests.');
    expect(empty.getAttribute('role')).toBe('status');
    expect(r.d.activeElement).toBe(empty);
    expect(r.$('.empty-clear').textContent).toBe('Clear filters');
    r.click('.empty-clear');
    expect(r.pressed().all).toBe('true');
    expect(r.rows().length).toBe(6);
    expect(r.$('#search-input').value).toBe('');
  });

  it('hides the filter, banners and JS cards for a Python-only report', () => {
    const r = focus(pythonOnly(), ['renderFilterButtons', 'renderBanners', 'renderKpis', 'renderOverlapNotes', 'renderSafetyNet']);

    expect(r.$('#lang-filter-row').hidden).toBe(true);
    expect(r.$$('.lang-banner')).toHaveLength(0);
    expect(r.$$('.lang-kpis')).toHaveLength(0);
    expect(r.$$('#kpi-grid .card')).toHaveLength(4);
    expect(r.$('#overlap-lang-note').hidden).toBe(true);
    expect(r.$('#kpi-grid').textContent).not.toContain('JavaScript');
    expect(r.$('#safety-net-note').hidden).toBe(true);
  });

  it('sorts by the language column', () => {
    const r = focus(mixed(), ['renderTests']);
    allChips(r);
    r.click('th[data-sort="lang"]');
    expect(r.rows().map(tr => tr.dataset.lang)).toEqual(['javascript', 'javascript', 'javascript', 'javascript', 'python', 'python']);
    r.click('th[data-sort="lang"]');
    expect(r.rows()[0].dataset.lang).toBe('python');
  });
});

describe('banners and empty states', () => {
  const notRun = (status, extra = {}) => ({
    languages: { javascript: { ran: false, status, reason: 'disabled', detail: 'disabled by --no-js', fix: 'via coverage run', ...extra } },
  });

  it('shows the stale banner above the KPI cards, with stale markers', () => {
    const r = focus(mixed(notRun('stale')), ['renderBanners', 'renderKpis', 'renderTests']);
    const banner = r.$('.lang-banner');

    expect(banner.textContent).toBe(`${JS_NAME}: not run (disabled by --no-js) - showing results from 2026-12-01T00:00:00`);
    expect(banner.getAttribute('role')).toBe('status');
    expect(r.$('#lang-banners').compareDocumentPosition(r.$('#kpi-grid')) & 4).toBeTruthy(); // banners come first
    expect(r.$('.lang-kpis[data-lang="javascript"] h2').textContent).toContain('stale');
    allChips(r);
    const jsRows = r.rows().filter(tr => tr.dataset.lang === 'javascript');
    expect(jsRows.every(tr => tr.textContent.includes('stale'))).toBe(true);
    expect(r.rows().filter(tr => tr.dataset.lang === 'python').some(tr => tr.textContent.includes('stale'))).toBe(false);
  });

  it('shows the no-data banner and the not-run empty state, with the fix command', () => {
    const r = focus(mixed({
      ...notRun('no-data', { tests: 0, detail: 'node was not found on PATH', fix: 'install Node.js' }),
      payload: { tests: mixed().tests.filter(t => t.lang === 'python'), kpis_by_lang: { python: kpis() }, coverage_by_lang: { python: mixed().coverage_by_lang.python } },
    }), ['renderBanners', 'renderKpis', 'renderTests']);

    expect(r.$('.lang-banner').textContent).toBe(`${JS_NAME}: not run (node was not found on PATH) - no data`);
    r.state.state.focusEmpty = true;
    r.view('javascript');
    expect(r.text('#empty-state')).toBe('No JavaScript results: JavaScript was not run (node was not found on PATH). Fix: install Node.js.');
    expect(r.d.activeElement.id).toBe('empty-state');
    expect(r.text('.lang-kpis[data-lang="javascript"]')).toContain('No JavaScript results.');
  });

  it('shows the plain not-run banner when there is neither a timestamp nor a no-data verdict', () => {
    const r = focus(mixed(notRun('stale', { last_run: null })), ['renderBanners']);

    expect(r.$('.lang-banner').textContent).toBe(`${JS_NAME}: not run (disabled by --no-js)`);
  });

  it('says JavaScript ran and found no tests', () => {
    const r = focus(mixed({
      languages: { javascript: { tests: 0 } },
      payload: { tests: mixed().tests.filter(t => t.lang === 'python'), kpis_by_lang: { python: kpis(), javascript: kpis({ total_tests: 0 }) } },
    }), ['renderBanners', 'renderTests']);

    r.view('javascript');
    expect(r.text('#empty-state')).toBe('No JavaScript tests were found. JavaScript ran and discovered 0 tests (include: **/*.test.js).');
    expect(r.$$('.lang-banner')).toHaveLength(0);
  });

  it('shows every banner for a Python-less run too', () => {
    const r = focus(mixed({ languages: { python: { ran: false, status: 'no-data', tests: 0, reason: 'disabled', detail: 'disabled by --js-only' } } }), ['renderBanners']);

    expect(r.$$('.lang-banner').map(b => b.textContent)).toEqual(['Python: not run (disabled by --js-only) - no data']);
  });

  it('uses the default flagged view without an empty state when there are flagged tests', () => {
    const r = focus(mixed(), ['renderTests']);

    expect(r.$('#empty-state')).toBeNull();
    expect(r.rows().length).toBeGreaterThan(0);
  });
});

describe('language-specific text', () => {
  it('labels the language of every row with PY or JS and shows the path', () => {
    const r = focus(mixed(), ['renderTests']);
    allChips(r);

    const badges = r.rows().map(tr => tr.querySelector('.b-lang').textContent);
    expect(badges.filter(b => b === 'PY')).toHaveLength(2);
    expect(badges.filter(b => b === 'JS')).toHaveLength(4);
    expect(r.rows().some(tr => tr.textContent.includes('tests/js/m.test.js::fast add'))).toBe(true);
    expect(r.$('.b-lang').getAttribute('title')).toMatch(/Python|JavaScript/);
  });

  it('lists failed and skipped JS tests with status text and a badge', () => {
    const r = focus(mixed(), ['renderTests']);
    allChips(r);
    const failed = r.rows().find(tr => tr.textContent.includes('fails sub'));
    const skipped = r.rows().find(tr => tr.textContent.includes('::skipped'));

    expect(failed.querySelector('.badge').textContent).toBe('FAILED');
    expect(failed.textContent).toContain('status: fail');
    expect(skipped.querySelector('.badge').textContent).toBe('SKIPPED');
    expect(skipped.textContent).toContain('status: skip');
    expect(failed.textContent).not.toContain('OK');
  });

  it('counts a failing test with coverage in Flagged, and keeps skipped out of it', () => {
    const r = focus(mixed(), ['renderTests']);

    r.view('javascript');
    expect(r.text('#c-flagged')).toBe('2'); // fails sub + slow add
    expect(r.rows().some(tr => tr.textContent.includes('fails sub'))).toBe(true);
    expect(r.rows().some(tr => tr.textContent.includes('::skipped'))).toBe(false);
  });

  it('never shows 0 assertions for JavaScript; it says the analysis is not available', () => {
    const r = focus(mixed(), ['renderTests', 'renderKpis']);
    r.view('javascript');
    allChips(r);

    const fast = r.rows().find(tr => tr.textContent.includes('fast add'));
    expect(fast.textContent).toContain('assertion analysis: not available for JS');
    expect(fast.querySelectorAll('td.num')[4].textContent).toBe('—');
    expect(r.text('.lang-kpis[data-lang="javascript"]')).toContain('assertion analysis: not available for JS');
    expect(r.text('.lang-kpis[data-lang="python"]')).toBe('');
  });

  it('drops the card-level "not available" note once any JS test has an assertion count, keeping the per-row hint for unresolved tests', () => {
    const r = focus(analyzedJs(), ['renderTests', 'renderKpis']);
    r.view('javascript');
    allChips(r);

    expect(r.text('.lang-kpis[data-lang="javascript"]')).not.toContain('assertion analysis');
    const fast = r.rows().find(tr => tr.querySelector('.mono').textContent === JS + 'fast add');
    expect(fast.querySelectorAll('td.num')[4].textContent).toBe('2');
    expect(fast.textContent).not.toContain('assertion analysis');
    const unresolved = r.rows().find(tr => tr.textContent.includes('fails sub'));
    expect(unresolved.querySelectorAll('td.num')[4].textContent).toBe('—');
    expect(unresolved.textContent).toContain('assertion analysis: not available for JS');
  });

  it('shows the active slow threshold and its flag on each language card', () => {
    const r = focus(mixed(), ['renderKpis']);

    expect(r.text('.lang-kpis[data-lang="python"]')).toContain('(≥0.5s, --slow-threshold)');
    expect(r.text('.lang-kpis[data-lang="javascript"]')).toContain('(≥0.1s, --slow-threshold-js)');
    expect(r.text('.lang-kpis[data-lang="javascript"] .meta')).toContain('slow threshold 0.1s (--slow-threshold-js)');
  });

  it('labels the JS headline symbol coverage and explains why there is no statement figure', () => {
    const r = focus(mixed(), ['renderKpis']);
    const js = r.$('.lang-kpis[data-lang="javascript"]');

    expect(js.textContent).toContain('Symbol Coverage');
    expect(js.textContent).toContain('symbol coverage: 2/3 syms');
    expect(js.textContent).toContain('stmts/branches: n/a (JS) - V8 provides no executable-line denominator');
    expect(js.textContent).not.toContain('Coverage Safety Net');
    expect(r.$('.lang-kpis[data-lang="python"]').textContent).toContain('Coverage Safety Net');
  });

  it('notes that overlap is computed within each language', () => {
    const r = focus(mixed(), ['renderOverlapNotes']);

    expect(r.$('#overlap-lang-note').hidden).toBe(false);
    expect(r.text('#overlap-lang-note')).toBe('Overlap is computed within each language only; a Python test and a JS test never overlap.');
    expect(r.text('#overlap-note')).toContain('Overlap (branches for Python, symbols for JavaScript)');
  });

  it('states that JavaScript symbol coverage understates real coverage', () => {
    const r = focus(mixed(), ['renderSafetyNet']);
    const note = r.$('#safety-net-note');

    expect(note.hidden).toBe(false);
    expect(note.textContent).toContain('understates');
    expect(note.textContent).toContain('callbacks, nested functions');
    r.view('python');
    expect(r.$('#safety-net-note').hidden).toBe(true);
  });

  it('keeps the module table Python-only and explains the JS gap', () => {
    const r = focus(mixed(), ['renderSafetyNet']);
    expect(r.text('#low-mods-tbody')).toContain('via/low.py');
    r.view('javascript');
    expect(r.text('#low-mods-tbody')).toContain('stmts/branches: n/a (JS) - V8 provides no executable-line denominator');
  });

  it('de-emphasises a blended All row in the All view only', () => {
    const r = focus(mixed(), ['renderKpis']);

    expect(r.text('.kpi-blended')).toContain('All languages (blended): 5 tests (1 skipped)');
    r.view('python');
    expect(r.$('.kpi-blended')).toBeNull();
  });
});

describe('report-wide notes', () => {
  it('shows the source scope in the header and on every card', () => {
    const r = focus(mixed(), ['renderHeader', 'renderKpis']);

    expect(r.text('#scope-note')).toBe('Source scope: Python: via, app; JavaScript: src');
    const scopes = r.$$('.kpi-scope').map(n => n.textContent);
    expect(scopes).toHaveLength(8);
    expect(scopes.filter(s => s === 'Source scope: via, app')).toHaveLength(4);
    expect(scopes.filter(s => s === 'Source scope: src')).toHaveLength(4);
  });

  it('shows the fallback and whole-project scopes verbatim', () => {
    const fallback = focus(pythonOnly(), ['renderHeader']);
    expect(fallback.text('#scope-note')).toBe('Source scope: via, app');

    const whole = mixed({ languages: { python: { source_scope: 'whole project (fallback)' }, javascript: { source_scope: 'whole project (--source .)' } },
      payload: { source_scope: { python: 'whole project (fallback)', javascript: 'whole project (--source .)' } } });
    const r = focus(whole, ['renderHeader', 'renderKpis']);
    expect(r.text('#scope-note')).toBe('Source scope: Python: whole project (fallback); JavaScript: whole project (--source .)');
    expect(r.$$('.kpi-scope').map(n => n.textContent)).toContain('Source scope: whole project (--source .)');
  });

  it('says so when the scope was not recorded', () => {
    const r = focus(mixed({ languages: { python: { source_scope: null }, javascript: { source_scope: null } }, payload: { source_scope: null } }), ['renderHeader', 'renderKpis']);

    expect(r.text('#scope-note')).toBe('Source scope: not recorded');
    expect(r.$$('.kpi-scope').every(n => n.textContent === 'Source scope: not recorded')).toBe(true);
  });

  it('shows source scope changed with both sides', () => {
    const cmp = {
      total_dur: { before: 1, after: 1.5, delta: 0.5 }, slow_dur: { before: 0, after: 0.3, delta: 0.3 }, flagged_count: { before: 1, after: 3, delta: 2 },
      cov_pct: { before: 90, after: 91.2, delta: 1.2 }, covered_symbols: { before: 4, after: 4, delta: 0 }, file_deltas: [], prev_scatter: [],
      by_lang: { python: { total_dur: { before: 1, after: 1, delta: 0 }, slow_dur: { before: 0, after: 0, delta: 0 }, flagged_count: { before: 1, after: 1, delta: 0 }, total_tests: { before: 2, after: 2, delta: 0 } },
        javascript: { total_dur: { before: null, after: 0.5, delta: null }, slow_dur: { before: null, after: 0.3, delta: null }, flagged_count: { before: null, after: 2, delta: null }, total_tests: { before: null, after: 4, delta: null } } },
      source_scope: { was: 'not recorded', now: 'Python: via', changed: true, message: 'source scope changed (was not recorded, now Python: via)' },
    };
    const payload = mixed();
    payload.coverage = { ...payload.coverage, has_previous: true, comparison: cmp };
    const r = focus(payload, ['renderComparison']);

    expect(r.$('#before-after-card').style.display).toBe('block');
    expect(r.text('#ba-meta')).toContain('source scope changed (was not recorded, now Python: via)');
    expect(r.text('#ba-metrics-tbody')).toContain('source scope changed (was not recorded, now Python: via)');
    expect(r.text('#ba-metrics-tbody')).toContain('Python duration');
    expect(r.text('#ba-metrics-tbody')).not.toContain('JavaScript duration'); // no previous JS figure to compare with
  });

  it('shows the parse warnings count only when it is above zero', () => {
    const warnings = focus(mixed({ payload: { parse_warnings: 3 } }), ['renderHeader']);
    expect(warnings.text('#parse-warnings')).toBe('Parse warnings: 3 file(s) (run via index . to list them)');
    expect(warnings.$('#parse-warnings').hidden).toBe(false);
    const none = focus(mixed(), ['renderHeader']);
    expect(none.$('#parse-warnings').hidden).toBe(true);
    expect(none.text('#parse-warnings')).toBe('');
  });

  it('lists the tool versions and the importer notes in the footer', () => {
    const r = focus(mixed({ payload: { import_notes: ['2 worker files ignored: not valid JSON'] } }), ['renderFooter']);
    const foot = r.text('#tool-footer');

    expect(foot).toContain('Tool versions: Python (pytest 8.3.1, coverage 7.6.0, python 3.13.5); JavaScript (vitest 4.0.1, node v22.1.0)');
    expect(foot).toContain('2 worker files ignored: not valid JSON');
    expect(focus(mixed({ languages: { python: { tool_version: null }, javascript: { tool_version: null } } }), ['renderFooter']).text('#tool-footer')).toBe('Tool versions: not recorded');
  });
});

describe('hostile content is always inert text', () => {
  const EVIL = '</script><img src=x onerror="window.__pwn=1">';
  const hostile = () => {
    const p = mixed({ languages: { javascript: { source_scope: '<img onerror=1>', detail: EVIL, ran: false, status: 'stale', reason: 'run-failed' } } });
    p.tests[2].test_id = `tests/js/${EVIL}.test.js::${EVIL} > <!--<script>`;
    p.tests[2].smell_detail = EVIL;
    p.tests[2].peer = EVIL;
    p.files[1].file = EVIL;
    p.symbols[1][0] = `src/${EVIL}.js:<b>x</b>`;
    p.source_scope = { python: '<img onerror=1>', javascript: EVIL };
    p.import_notes = [EVIL];
    p.coverage.uncovered_top = [{ symbol: EVIL, type: EVIL, loc: 1 }];
    p.coverage_by_lang.python.uncovered_top = p.coverage.uncovered_top;
    p.coverage.low_modules = [{ file: EVIL, cover_pct: 1, stmts: 1, miss_stmts: 1, branches: 1, miss_branches: 1 }];
    p.coverage_by_lang.python.low_modules = p.coverage.low_modules;
    p.coverage.newly_uncovered = [EVIL];
    return p;
  };

  it('integration: renders titles, paths, scopes, reasons and notes as text, never as elements', () => {
    const r = render(hostile());
    allChips(r);
    r.click('#lang-filter [data-lang="all"]');

    expect(r.$$('img')).toHaveLength(0);
    expect(r.$$('script')).toHaveLength(0);
    expect(r.$$('[onerror]')).toHaveLength(0);
    expect(r.w.__pwn).toBeUndefined();
    expect(r.rows().some(tr => tr.textContent.includes(EVIL))).toBe(true);
    expect(r.text('#scope-note')).toContain(EVIL);
    expect(r.text('#tool-footer')).toContain(EVIL);
    expect(r.text('.lang-banner')).toContain(EVIL);
    expect(r.text('#reg-list')).toContain(EVIL);
    expect(r.text('#uncov-syms-tbody')).toContain(EVIL);
    expect(r.text('#low-mods-tbody')).toContain(EVIL);
    expect(r.text('#files-tbody')).toContain(EVIL);
  });

  it('integration: keeps a hostile language value off the allow-list out of classes and attributes', () => {
    const p = mixed();
    p.tests[0].lang = 'python" onmouseover="x';
    p.files[0].lang = '<script>';
    p.symbols[0][3] = '"><img>';
    const r = render(p);
    allChips(r);

    expect(r.d.body.innerHTML).not.toContain('onmouseover');
    expect(r.$$('img')).toHaveLength(0);
    expect(new Set(r.$$('[data-lang]').map(n => n.dataset.lang))).toEqual(new Set(['all', 'python', 'javascript']));
  });

  it('integration: never builds a link from a test id', () => {
    const r = render(hostile());
    allChips(r);

    expect(r.$$('a[href], [href], [src], [srcdoc], [formaction]')).toHaveLength(0);
  });

  it('integration: survives a legacy payload without any of the multi-language keys', () => {
    const legacy = pythonOnly();
    for (const key of ['languages', 'kpis_by_lang', 'coverage_by_lang', 'source_scope', 'overlap_modes', 'import_notes', 'parse_warnings']) delete legacy[key];
    delete legacy.lang;
    const r = render(legacy);

    expect(r.$('#lang-filter-row').hidden).toBe(true);
    expect(r.$$('#kpi-grid .card')).toHaveLength(4);
    expect(r.text('#scope-note')).toBe('Source scope: not recorded');
    expect(r.text('#tool-footer')).toBe('Tool versions: not recorded');
  });
});

describe('before/after scatter toggle', () => {
  const withPrev = () => {
    const p = mixed();
    p.coverage = {
      ...p.coverage, has_previous: true,
      comparison: {
        total_dur: { before: 1, after: 1.5, delta: 0.5 }, slow_dur: { before: 0, after: 0.3, delta: 0.3 }, flagged_count: { before: 1, after: 3, delta: 2 },
        cov_pct: { before: 90, after: 91.2, delta: 1.2 }, covered_symbols: { before: 4, after: 4, delta: 0 }, file_deltas: [], by_lang: {},
        source_scope: null,
        prev_scatter: [[PY + 'test_ok', 0.5, 2, 'ok'], [JS + 'old test', 0.3, 1, 'slow-low']],
      },
    };
    return p;
  };

  it('offers Before/After only when there is a previous run, per language', () => {
    expect(focus(mixed(), ['renderScatter']).$('#scatter-mode-toggle').style.display).toBe('none');
    const r = focus(withPrev(), ['renderScatter']);

    expect(r.$('#scatter-mode-toggle').style.display).toBe('inline-flex');
    expect(r.$$('#scatter-box circle')).toHaveLength(7); // 6 current + one test that only existed before
    r.view('python');
    expect(r.$$('#scatter-box circle')).toHaveLength(2);
  });

  it('switches mode and shows a tooltip for a point', () => {
    const r = focus(withPrev(), ['renderScatter']);
    r.click('#scatter-mode-toggle [data-mode="before"]');

    expect(r.$('#scatter-mode-toggle [data-mode="before"]').classList.contains('active')).toBe(true);
    const circle = r.$$('#scatter-box circle')[0];
    circle.dispatchEvent(new r.w.MouseEvent('mouseenter', { clientX: 5, clientY: 5 }));
    expect(r.$('#scatter-tip').style.display).toBe('block');
    expect(r.text('#scatter-tip')).toMatch(/Dur:/);
    circle.dispatchEvent(new r.w.MouseEvent('mouseleave'));
    expect(r.$('#scatter-tip').style.display).toBe('none');
  });

  it('clicking a dot filters the audit table to that test', () => {
    const r = focus(mixed(), ['renderScatter']);
    r.$$('#scatter-box circle')[0].dispatchEvent(new r.w.Event('click'));

    expect(r.rows()).toHaveLength(1);
    expect(r.$('#search-input').value).toMatch(/::/);
  });
});

describe('one flagged rule and honest copy (Gate 4 B1)', () => {
  const pyFailing = () => {
    const p = pythonOnly();
    p.tests.push(row(PY + 'test_boom', 'python', { status: 'fail', failed: true, flag: 'ok' }));
    p.tests.push(row(PY + 'test_skipped', 'python', { status: 'skip', skipped: true, flag: 'ok', dur: 0 }));
    p.tests.push(row(PY + 'test_skip_smell', 'python', { status: 'skip', skipped: true, flag: 'smelly-assert', smells: ['no-asserts'] }));
    return p;
  };
  const flaggedCard = r => r.$$('#kpi-grid .card').find(c => c.querySelector('.kpi-label').textContent === 'Flagged Tests').querySelector('.kpi-val').textContent;

  it('counts a failed Python test and ignores skipped ones, in the card, the chip and the table', () => {
    const r = focus(pyFailing(), ['renderKpis', 'renderTests']);

    expect(flaggedCard(r)).toBe('2'); // test_slow (slow-low) + test_boom
    expect(r.text('#c-flagged')).toBe('2');
    expect(r.rows()).toHaveLength(2);
    expect(r.rows().some(tr => tr.textContent.includes('test_boom') && tr.querySelector('.badge').textContent === 'FAILED')).toBe(true);
  });

  it('matches the server rule for every kind of row', () => {
    const rows = [
      { flag: 'ok' }, { flag: 'ok', failed: true }, { flag: 'ok', skipped: true }, { flag: 'smelly-assert', skipped: true },
      { flag: 'slow-low' }, { flag: 'failed', failed: true }, { flag: 'skipped', skipped: true },
    ];
    expect(rows.map(ViaReport.isFlagged)).toEqual([false, true, false, false, true, true, false]);
  });

  it('words skipped tests per language: Python ones are counted, JavaScript ones are not', () => {
    const r = focus(mixed({ payload: {
      kpis_by_lang: { python: kpis({ skipped_count: 1 }), javascript: kpis({ total_tests: 3, skipped_count: 1 }) },
    } }), ['renderKpis']);

    expect(r.text('.lang-kpis[data-lang="python"]')).toContain('1 skipped');
    expect(r.text('.lang-kpis[data-lang="python"]')).not.toContain('not counted');
    expect(r.text('.lang-kpis[data-lang="javascript"]')).toContain('1 skipped (not counted)');
  });

  it('draws a failed test in the failed colour and lists Failed in the legend', () => {
    const p = pythonOnly();
    p.tests.push(row(PY + 'test_boom', 'python', { status: 'fail', failed: true, flag: 'ok' }));
    const r = focus(p, ['renderScatter']);

    expect(r.$$('#scatter-box circle').map(c => c.getAttribute('fill'))).toContain('rgb(220,38,38)');
    expect(r.text('.legend')).toContain('Failed');
  });

  it('shows the cause next to FAILED', () => {
    const p = mixed();
    p.tests.push(row(PY + 'boom_slow', 'python', { status: 'fail', failed: true, flag: 'slow-zero', dur: 2 }));
    const r = focus(p, ['renderTests']);
    allChips(r);
    const tr = r.rows().find(x => x.textContent.includes('boom_slow'));

    expect([...tr.querySelectorAll('td:first-child .badge')].map(b => b.textContent)).toEqual(['FAILED', 'SLOW + 0 COV']);
  });
});

describe('scatter slow zones (Gate 4 N3)', () => {
  it('draws one zone per language at its own threshold in the All view', () => {
    const r = focus(mixed(), ['renderScatter']);

    expect(r.$$('#scatter-box rect[data-zone]').map(z => z.dataset.zone)).toEqual(['Python', 'JavaScript']);
    expect(r.text('#scatter-box')).toContain('Python: slow + low coverage (≥0.5s)');
    expect(r.text('#scatter-box')).toContain(`${JS_NAME}: slow + low coverage (≥0.1s)`);
    r.view('javascript');
    expect(r.$$('#scatter-box rect[data-zone]')).toHaveLength(1);
  });
});

describe('comparison card follows the language filter (Gate 4 B2)', () => {
  const d = (b, a, dl) => ({ before: b, after: a, delta: dl });
  const lang = (dur, slow, flagged, total) => ({ total_dur: dur, slow_dur: slow, flagged_count: flagged, total_tests: total });
  const BY = {
    python: lang(d(1, 1, 0), d(0.5, 0.5, 0), d(1, 1, 0), d(2, 2, 0)),
    javascript: lang(d(0.2, 0.5, 0.3), d(0, 0.3, 0.3), d(0, 2, 2), d(3, 4, 1)),
  };
  const withCmp = (payload, primary = 'python') => {
    payload.lang = primary;
    payload.coverage = {
      ...payload.coverage, has_previous: true,
      comparison: {
        total_dur: d(1, 1.5, 0.5), slow_dur: d(0.5, 0.8, 0.3), flagged_count: d(1, 3, 2), cov_pct: d(90, 91.2, 1.2),
        covered_symbols: d(4, 4, 0), file_deltas: [], prev_scatter: [], source_scope: null, by_lang: BY,
      },
    };
    return payload;
  };
  const labels = r => r.$$('#ba-metrics-tbody tr').map(tr => tr.querySelector('td').textContent);

  it('blends honestly in the All view: no single threshold, coverage named for the primary language', () => {
    const r = focus(withCmp(mixed()), ['renderComparison']);

    expect(labels(r)).toContain('Slow Test Time (each language at its own threshold)');
    expect(labels(r).join('|')).not.toMatch(/Slow Test Time \(≥0\.5s\)/);
    expect(labels(r)).toContain('Coverage (Stmt + Branch)');
    expect(labels(r)).not.toContain('Symbol coverage');
  });

  it('shows only the JavaScript rows, with its own threshold, under the JS filter', () => {
    const r = focus(withCmp(mixed()), ['renderComparison']);
    r.view('javascript');

    expect(labels(r)).toEqual(['JavaScript duration', 'JavaScript slow test time (≥0.1s)', 'JavaScript flagged tests', 'JavaScript tests']);
    expect(r.text('#ba-metrics-tbody')).not.toContain('91.2%'); // Python's coverage never sits next to JS data
    expect(r.text('#ba-meta')).toContain('+0.3s runtime change');
  });

  it('shows the Python rows and its coverage under the Python filter', () => {
    const r = focus(withCmp(mixed()), ['renderComparison']);
    r.view('python');

    expect(labels(r)).toEqual(['Python duration', 'Python slow test time (≥0.5s)', 'Python flagged tests', 'Python tests', 'Coverage (Stmt + Branch)']);
  });

  it('never labels JavaScript symbol coverage as statements and branches (JS-only payload)', () => {
    const p = withCmp(mixed({ languages: { python: { ran: false, status: 'no-data', tests: 0, reason: 'disabled', detail: 'disabled by --js-only' } } }), 'javascript');
    p.tests = p.tests.filter(t => t.lang === 'javascript');
    p.kpis_by_lang = { javascript: p.kpis_by_lang.javascript };
    p.coverage_by_lang = { javascript: p.coverage_by_lang.javascript };
    const r = focus(p, ['renderComparison']);

    expect(labels(r)).toContain('Symbol coverage');
    expect(labels(r)).not.toContain('Coverage (Stmt + Branch)');
    r.view('python');
    expect(labels(r).join('|')).not.toContain('Symbol coverage');
    expect(labels(r).join('|')).not.toContain('Stmt + Branch');
  });

  it('says there is nothing to compare when the language has no previous figures', () => {
    const p = withCmp(mixed());
    p.coverage.comparison.by_lang.javascript = lang(d(null, 1, null), d(null, 1, null), d(null, 1, null), d(null, 1, null));
    const r = focus(p, ['renderComparison']);
    r.view('javascript');

    expect(r.text('#ba-meta')).toContain('No previous JavaScript results to compare');
    expect(r.text('#ba-metrics-tbody')).toContain('No previous JavaScript results to compare.');
  });

  it('leaves a single-language report as it was', () => {
    const r = focus(withCmp(pythonOnly()), ['renderComparison']);

    expect(labels(r)).toEqual(['Total Test Duration', 'Slow Test Time (≥0.5s)', 'Flagged Tests', 'Coverage (Stmt + Branch)', 'Covered Symbols']);
  });
});

describe('Morpheus and Smith review items', () => {
  const JS_OVERLAP = 'JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.';
  const FIXTURE_GUIDANCE = 'Check Asserts & the named faster neighbor before deleting — high overlap with distinct assertions is a fixture-sharing candidate.';

  it('N2: keeps fixture-sharing guidance and the JS overlap warning scoped to each view', () => {
    const r = focus(mixed(), ['renderOverlapNotes']);

    expect(r.$('#overlap-js-note').hidden).toBe(false);
    expect(r.text('#overlap-js-note')).toBe(JS_OVERLAP);
    expect(ViaReport.JS_OVERLAP_NOTE).toBe(JS_OVERLAP);
    expect(r.text('#overlap-note').endsWith(FIXTURE_GUIDANCE), 'All-view fixture-sharing guidance').toBe(true);
    r.view('javascript');
    expect(r.$('#overlap-js-note').hidden).toBe(false);
    expect(r.text('#overlap-note').endsWith(FIXTURE_GUIDANCE), 'JS-view fixture-sharing guidance').toBe(true);
    r.view('python');
    expect(r.$('#overlap-js-note').hidden).toBe(true);
    expect(r.text('#overlap-js-note')).toBe('');
  });

  it('N2: keeps Python guidance without a JS warning in Python-only or no-JS-data reports', () => {
    const py = focus(pythonOnly(), ['renderOverlapNotes']);
    expect(py.$('#overlap-js-note').hidden, 'Python-only report must have no JS warning').toBe(true);
    expect(py.text('#overlap-note')).toMatch(/^Overlap \(branches\) = highest Jaccard similarity \(or strict subset SUB\) against a faster test\. /);
    expect(py.text('#overlap-note').endsWith(FIXTURE_GUIDANCE), 'Python-only fixture-sharing guidance').toBe(true);
    const none = focus(mixed({ languages: { javascript: { ran: false, status: 'no-data', tests: 0, reason: 'disabled' } } }), ['renderOverlapNotes']);
    expect(none.$('#overlap-js-note').hidden).toBe(true);
  });

  it('scopes coverage regressions to the language filter (banner, card and comparison meta)', () => {
    const p = mixed();
    const lang = (a, b) => ({ total_dur: { before: a, after: b, delta: b - a }, slow_dur: { before: 0, after: 0, delta: 0 }, flagged_count: { before: 0, after: 0, delta: 0 }, total_tests: { before: 1, after: 1, delta: 0 } });
    p.coverage = {
      ...p.coverage, has_previous: true, newly_uncovered: ['app.py:alpha', 'src/m.js:add', 'src/other.ts:thing'],
      comparison: {
        total_dur: { before: 1, after: 1.5, delta: 0.5 }, slow_dur: { before: 0, after: 0.3, delta: 0.3 }, flagged_count: { before: 1, after: 3, delta: 2 },
        cov_pct: { before: 90, after: 91.2, delta: 1.2 }, covered_symbols: { before: 4, after: 4, delta: 0 }, file_deltas: [], prev_scatter: [], source_scope: null,
        by_lang: { javascript: lang(0.2, 0.5), python: lang(1, 1) },
      },
    };
    const r = focus(p, ['renderRegressions', 'renderKpis', 'renderComparison']);

    expect(r.text('#reg-title')).toContain('3 symbols');
    expect(r.text('#ba-meta')).toContain('3 coverage regressions');
    r.view('javascript');
    expect(r.text('#reg-title')).toContain('2 symbols');
    expect(r.text('#reg-list')).not.toContain('alpha');
    expect(r.text('#ba-meta')).toContain('2 coverage regressions');
    r.view('python');
    expect(r.text('#reg-title')).toContain('1 symbol lost');
    expect(r.text('#ba-meta')).toContain('1 coverage regressions');
    expect(r.text('.lang-kpis[data-lang="python"]')).toContain('1 regressions');
  });

  it('hides the regression banner when the selected language has none', () => {
    const p = mixed();
    p.coverage = { ...p.coverage, newly_uncovered: ['app.py:alpha'] };
    const r = focus(p, ['renderRegressions']);
    r.view('javascript');

    expect(r.$('#reg-banner').style.display).toBe('none');
  });

  it('marks failed tests with a dark outline, apart from the red slow + 0 cov dots', () => {
    const p = pythonOnly();
    p.tests.push(row(PY + 'test_boom', 'python', { status: 'fail', failed: true, flag: 'ok' }));
    p.tests.push(row(PY + 'test_zero', 'python', { flag: 'slow-zero', cov: 0 }));
    const r = focus(p, ['renderScatter']);
    const failed = r.$$('#scatter-box circle[data-failed="true"]');

    expect(failed).toHaveLength(1);
    expect(failed[0].getAttribute('stroke')).toBe('#111827');
    expect(r.$$('#scatter-box circle').filter(c => !c.dataset.failed).every(c => !c.getAttribute('stroke'))).toBe(true);
    expect(r.text('.legend')).toContain('Failed (dark outline)');
  });
});

describe('prototype-safe lookups (Switch P4-3)', () => {
  it('looks keys up on the table itself only', () => {
    const table = { ok: { rank: 6 } };
    expect(ViaReport.own(table, 'ok')).toEqual({ rank: 6 });
    for (const key of ['constructor', '__proto__', 'toString', 'hasOwnProperty', 5, null, undefined]) {
      expect(ViaReport.own(table, key)).toBeUndefined();
    }
  });

  it('renders a test whose flag or smell is `constructor` without throwing', () => {
    const p = mixed();
    p.tests.push(row(PY + 'weird', 'python', { flag: 'constructor', smells: ['constructor', '__proto__'], dur: 1 }));
    p.coverage = { ...p.coverage, has_previous: true, comparison: {
      total_dur: { before: 1, after: 1, delta: 0 }, slow_dur: { before: 0, after: 0, delta: 0 }, flagged_count: { before: 0, after: 0, delta: 0 },
      cov_pct: { before: 1, after: 1, delta: 0 }, covered_symbols: { before: 1, after: 1, delta: 0 }, file_deltas: [], by_lang: {}, source_scope: null,
      prev_scatter: [['tests/test_x.py::old', 0.2, 2, 'constructor']],
    } };
    const r = focus(p, ['renderTests', 'renderScatter']);
    allChips(r);
    const tr = r.rows().find(x => x.textContent.includes('weird'));

    expect(tr).toBeTruthy();
    expect(tr.textContent).toContain('OK'); // unknown flag falls back to the neutral badge
    expect(tr.textContent).toContain('CONSTRUCTOR'); // unknown smell keeps its text label
    expect(r.$$('#scatter-box circle').length).toBeGreaterThan(0);
  });
});

describe('JS smell codes (Sprint 29 Task 5.2)', () => {
  const EVIL = '</script><img src=x onerror="window.__pwn=1">\u202e';
  const jsSmelly = smells => {
    const p = mixed();
    p.tests.push(row(`${JS}weak`, 'javascript', { flag: 'smelly-assert', smells, dur: 1, asserts: 1 }));
    p.tests[p.tests.length - 1].smell_detail = EVIL;
    return p;
  };

  it('renders both new codes with their own label and the badge class of their rank peers', () => {
    const r = focus(jsSmelly(['no-matcher', 'not-throw-only']), ['renderTests']);
    r.click('.chip[data-filter="all"]');
    const tr = r.rows().find(x => x.textContent.includes('weak'));
    const badges = [...tr.querySelector('td').querySelectorAll('.badge')]; // first cell: signals (the second is the language)

    expect(badges.map(b => b.textContent)).toEqual(['NO MATCHER', 'NOT-THROW ONLY']);
    expect(badges.every(b => b.classList.contains('b-low'))).toBe(true);
  });

  it('keeps the smell detail inert text (C11)', () => {
    const r = focus(jsSmelly(['not-throw-only']), ['renderTests']);
    r.click('.chip[data-filter="all"]');
    const tr = r.rows().find(x => x.textContent.includes('weak'));

    expect(tr.textContent).toContain(`smell: ${EVIL}`);
    expect(tr.querySelectorAll('img, script')).toHaveLength(0);
    expect(r.w.__pwn).toBeUndefined();
  });
});

describe('empty audit table and counts (Sprint 29 Phase 4: N1, N2, N4)', () => {
  const noneFlagged = p => ({ ...p, tests: p.tests.map(t => ({ ...t, flag: t.skipped ? 'skipped' : 'ok', failed: false })) });
  const clearButtons = r => r.$$('.empty-clear');
  const NO_MATCH = 'No tests match the current filters. Clear filters to see all 6 tests.';

  it('N1: the untouched default view with nothing flagged describes the state and has no button', () => {
    const r = focus(noneFlagged(pythonOnly()), ['renderTests']);

    expect(r.$$('#tests-tbody [data-lang]')).toHaveLength(0);
    expect(r.text('#empty-state')).toBe('No tests flagged. Select All Tests to see all 2 tests.');
    expect(r.$('#empty-state').getAttribute('role')).toBe('status');
    expect(r.$('#empty-state').getAttribute('tabindex')).toBe('-1');
    expect(clearButtons(r)).toHaveLength(0);
  });

  it('N1: names the language when the language filter narrows the default view', () => {
    const r = focus(noneFlagged(mixed()), ['renderTests']);

    expect(r.text('#empty-state')).toBe('No tests flagged. Select All Tests to see all 6 tests.');
    r.view('python');
    expect(r.text('#empty-state')).toBe('No Python tests flagged. Select All Tests to see all 2 Python tests.');
    expect(clearButtons(r)).toHaveLength(0);
    r.view('javascript');
    expect(r.text('#empty-state')).toBe('No JS tests flagged. Select All Tests to see all 4 JS tests.');
  });

  it('N1: a single test reads "the 1 test"', () => {
    const p = noneFlagged(pythonOnly());
    p.tests = p.tests.slice(0, 1);

    expect(focus(p, ['renderTests']).text('#empty-state')).toBe('No tests flagged. Select All Tests to see the 1 test.');
  });

  it('N1: a search or any non-default chip keeps the no-match copy and the Clear filters button', () => {
    const r = focus(noneFlagged(mixed()), ['renderTests']);

    r.click('.chip[data-filter="slow-0uniq"]');
    expect(r.text('#empty-state')).toContain(NO_MATCH);
    expect(clearButtons(r)).toHaveLength(1);
    r.click('.chip[data-filter="flagged"]');
    expect(r.text('#empty-state')).toContain('No tests flagged.');
    const search = r.$('#search-input');
    search.value = 'zzz-no-such-test';
    search.dispatchEvent(new r.w.Event('input', { bubbles: true }));
    expect(r.text('#empty-state')).toContain(NO_MATCH);
    expect(clearButtons(r)).toHaveLength(1);
  });

  it('N1: Select All Tests (the All chip) shows every test again', () => {
    const r = focus(noneFlagged(pythonOnly()), ['renderTests']);
    allChips(r);

    expect(r.rows()).toHaveLength(2);
    expect(r.$('#empty-state')).toBeNull();
  });

  it('N4: the header and blended line show the skipped delta so the total adds up to the All filter', () => {
    const r = focus(mixed(), ['renderHeader', 'renderFilterButtons', 'renderKpis']);

    expect(r.text('#gen-meta')).toContain('• 5 tests (1 skipped) •');
    expect(r.buttons()[0].textContent).toBe('All (6)');
    expect(r.text('.kpi-blended')).toContain('All languages (blended): 5 tests (1 skipped) •');
    expect(r.text('.lang-kpis[data-lang="javascript"]')).toContain('1 skipped (not counted)');
  });

  it('N4: a report with no uncounted skipped tests keeps the plain count', () => {
    const py = focus(pythonOnly(), ['renderHeader']);
    expect(py.text('#gen-meta')).toContain('• 2 tests •');
    expect(py.text('#gen-meta')).not.toContain('skipped');

    const skippedPy = pythonOnly();
    skippedPy.tests.push(row(PY + 'test_skipped', 'python', { status: 'skip', skipped: true, flag: 'ok', dur: 0 }));
    skippedPy.kpis = kpis({ total_tests: 3 }); // Python skipped tests are inside total_tests
    expect(focus(skippedPy, ['renderHeader']).text('#gen-meta')).not.toContain('skipped');
  });
});
