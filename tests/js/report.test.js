/**
 * Unit tests for the test-quality report front end (via/data/report/report.js).
 *
 * The report has one renderer, driven by the payload's `coverage_projection`. Real-browser concerns (Tab order,
 * Space/Enter, reload, a hostile payload parsed by a real HTML parser) live in tests/e2e/report.spec.js.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { JS, PY, projectedPayload, row, selection } from './report_payload.js';

const DIR = resolve(import.meta.dirname, '../../via/data/report');
const MARKUP = readFileSync(resolve(DIR, 'template.html'), 'utf8').replace(/<script>[\s\S]*<\/script>/, '');

let ViaReport;
const windows = [];
afterEach(() => { windows.splice(0).forEach(win => win.close()); });
beforeAll(async () => {
  await import('../../via/data/report/report.js');
  ViaReport = window.ViaReport;
});

function mount(payload, { hash = '', url = 'http://localhost/report.html', opts } = {}) {
  const dom = new JSDOM(MARKUP, { url: url + hash, pretendToBeVisual: true });
  windows.push(dom.window);
  const report = ViaReport.initReport(payload, dom.window.document, dom.window, opts);
  const d = dom.window.document;
  return {
    dom, d, report, w: dom.window,
    $: sel => d.querySelector(sel),
    $$: sel => [...d.querySelectorAll(sel)],
    text: sel => (d.querySelector(sel) || { textContent: '' }).textContent,
    click: sel => d.querySelector(sel).dispatchEvent(new dom.window.Event('click', { bubbles: true })),
    rows: () => [...d.querySelectorAll('#tests-tbody tr')],
    choose: (sel, value) => {
      d.querySelector(sel).value = value;
      d.querySelector(sel).dispatchEvent(new dom.window.Event('change'));
    },
  };
}

describe('common coverage report', () => {
  it('uses the selected projection for audit, targets, both charts and compatible history', () => {
    const payload = projectedPayload();
    payload.tests[0].covered = 99;
    payload.coverage.baseline = { snapshot: { recorded_at: '2025-01-01', total_dur: 3.8 } };
    payload.coverage.history = { runs: [{ recorded_at: '2026-01-01', projection: { selections: {
      'symbols|all|all|captured': { ...selection('all', [1], [0]), scopes: undefined,
        scatter: [['raw historical identifier', 40, 50, 'ok']], files: undefined },
    } } }, { recorded_at: '2026-01-02' }] };
    const r = mount(payload, { url: 'file:///tmp/modern-report.html' });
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
    expect(r.text('#agent-instructions')).toContain('via coverage report');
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
    expect(r.text('#ba-meta')).toContain('Before unavailable');
    r.click('#scatter-mode-toggle [data-mode="before"]');
    expect(r.text('#scatter-baseline-status')).toContain('Showing After');
    r.choose('#history-baseline', '0');
    expect(r.text('#ba-meta')).toContain('Comparable');
    expect(r.$$('#scatter-box circle')).toHaveLength(1);
    const beforeGraph = hoverPoint();
    expect(r.text('#scatter-tip')).toContain('raw historical identifier');
    beforeGraph.dispatchEvent(new r.w.MouseEvent('pointerleave'));
    expect(r.$('#scatter-tip').style.display).toBe('none');
    expect(r.text('#ba-files-tbody')).toContain('unavailable');
    r.choose('#runner-filter', 'vitest');
    expect(r.rows()).toHaveLength(1);
    expect(r.text('#tool-footer')).not.toContain('pytest');
    expect(r.text('#tool-footer')).toContain('Vitest');
    expect(r.w.location.hash).toContain('runner=vitest');
    expect(r.text('#coverage-measurement')).toBe('1 of 1 covered (100%)');
    expect(r.$('#sym-summary img')).toBeNull();
    expect(r.$('#coverage-spectrum').hidden).toBe(false);
    r.click('#sym-tests-tbody a');
    expect(r.d.activeElement.id).toBe('test-result-2');
  });
});

describe('report construction seam', () => {
  it('defers rendering but retains hash state and input listeners', () => {
    const r = mount(projectedPayload(), { hash: '#runner=vitest', opts: { deferRender: true } });
    expect(r.report.state.runner).toBe('vitest');
    expect(r.rows()).toHaveLength(0);
    expect(r.$('#scatter-box circle')).toBeNull();

    r.report.state.flag = 'all';
    const search = r.$('#search-input');
    search.value = 'add';
    search.dispatchEvent(new r.w.Event('input', { bubbles: true }));
    expect(r.report.state.q).toBe('add');
    expect(r.rows().length).toBeGreaterThan(0);
    expect(r.$('#scatter-box circle')).toBeNull();
  });

  it('renders the charts only when a full render is requested', () => {
    const r = mount(projectedPayload(), { opts: { deferRender: true } });
    expect(r.$('#scatter-box circle')).toBeNull();
    r.report.renderAll();
    expect(r.$$('#scatter-box circle')).toHaveLength(2);
  });

  it('renders immediately unless deferRender is exactly true', () => {
    for (const opts of [undefined, {}, { deferRender: false }, { deferRender: 'true' }]) {
      const r = mount(projectedPayload(), { opts });
      expect(r.$$('#scatter-box circle')).toHaveLength(2);
    }
  });
});

describe('hostile content is always inert text', () => {
  const EVIL = '</script><img src=x onerror="window.__pwn=1">';
  const hostile = () => {
    const p = projectedPayload();
    p.tests[2].test_id = `tests/js/${EVIL}.test.js::${EVIL} > <!--<script>`;
    p.tests[2].file = `tests/js/${EVIL}.test.js`;
    p.tests[2].smell_detail = EVIL;
    p.tests[2].title = EVIL;
    p.coverage_projection.targets.symbols[1] = { key: 'b', label: EVIL, path: `src/${EVIL}.js`, tests: [2] };
    p.coverage_projection.notes = [EVIL];
    p.coverage_projection.selections['symbols|all|all|captured'].scopes = [
      { runner: 'all', roots: [EVIL], status: 'measured', threshold: 0.5 }];
    return p;
  };

  it('renders titles, paths, scopes and notes as text, never as elements', () => {
    const r = mount(hostile());
    r.click('.chip[data-filter="all"]');

    expect(r.$$('img')).toHaveLength(0);
    expect(r.$$('script')).toHaveLength(0);
    expect(r.$$('[onerror]')).toHaveLength(0);
    expect(r.w.__pwn).toBeUndefined();
    expect(r.text('#parse-warnings')).toContain(EVIL);
    expect(r.text('#coverage-scope')).toContain(EVIL);
    expect(r.text('#sym-pills')).toContain(EVIL);
  });

  it('never builds a link from a test id', () => {
    const r = mount(hostile());
    r.click('.chip[data-filter="all"]');
    r.click('#sym-pills button');

    const links = r.$$('a[href]');
    expect(links.length).toBeGreaterThan(0);
    for (const link of links) expect(link.getAttribute('href')).toMatch(/^#test-result-\d+$/);
    expect(r.$$('[src], [srcdoc], [formaction]')).toHaveLength(0);
  });

  it('keeps a hostile language value off the allow-list out of classes and attributes', () => {
    const p = projectedPayload();
    p.tests[0].lang = 'python" onmouseover="x';
    const r = mount(p);
    r.click('.chip[data-filter="all"]');

    expect(r.$$('[onmouseover]')).toHaveLength(0);
    expect(r.$$('img')).toHaveLength(0);
  });
});

describe('prototype-safe lookups', () => {
  it('looks keys up on the table itself only', () => {
    const table = { ok: { rank: 6 } };
    expect(ViaReport.own(table, 'ok')).toEqual({ rank: 6 });
    for (const key of ['constructor', '__proto__', 'toString', 'hasOwnProperty', 5, null, undefined]) {
      expect(ViaReport.own(table, key)).toBeUndefined();
    }
  });

  it('renders a test whose flag is `constructor` without throwing', () => {
    const p = projectedPayload();
    const view = p.coverage_projection.selections['symbols|all|all|captured'];
    view.tests[0].flag = 'constructor';
    view.scatter[0].flag = '__proto__';
    const r = mount(p);
    r.click('.chip[data-filter="all"]');

    expect(r.$('#test-result-1').textContent).toContain('pass'); // an unknown flag falls back to the outcome label
    expect(r.$$('#scatter-box circle').length).toBeGreaterThan(0);
  });
});

describe('smell badges', () => {
  it('shows each smell code as a labelled badge and its detail as text', () => {
    const p = projectedPayload();
    p.tests[0].smells = ['no-asserts', 'constructor'];
    p.tests[0].smell_detail = '0 assertions';
    const row0 = mount(p).$('#test-result-0');

    expect(row0.textContent).toContain('NO ASSERTS');
    expect(row0.textContent).toContain('CONSTRUCTOR'); // a code off the allow-list keeps its text
    expect(row0.textContent).toContain('smell: 0 assertions');
  });
});

describe('formatting helpers', () => {
  it('formats numbers and signed deltas', () => {
    expect(ViaReport.num(1.23456, 2)).toBe('1.23');
    expect(ViaReport.num(null, 2)).toBe('—');
    expect(ViaReport.num('x', 2)).toBe('—');
    expect(ViaReport.signed(3, 's')).toBe('+3s');
    expect(ViaReport.signed(-3, 's')).toBe('-3s');
    expect(ViaReport.signed(0, '')).toBe('0');
  });
});

describe('slow + low coverage zone', () => {
  const zones = r => r.$$('#scatter-box polygon[data-zone]');
  const outline = zone => zone.getAttribute('points').split(' ').map(point => point.split(',').map(Number));
  const area = points => Math.abs(points.reduce((sum, [x, y], i) => {
    const [nextX, nextY] = points[(i + 1) % points.length];
    return sum + x * nextY - nextX * y;
  }, 0)) / 2;
  const withScatter = (scatter, scopes) => {
    const p = projectedPayload();
    Object.assign(p.coverage_projection.selections['symbols|all|all|captured'], { ...(scatter && { scatter }), ...(scopes && { scopes }) });
    return p;
  };

  it('draws one zone per slow threshold, named for the runners that use it', () => {
    const r = mount(withScatter(undefined, [
      { runner: 'pytest', roots: ['app'], status: 'measured', threshold: 0.5 },
      { runner: 'vitest', roots: ['src'], status: 'measured', threshold: 0.1 },
    ]));

    expect(zones(r).map(zone => zone.dataset.zone).sort()).toEqual(['Vitest', 'pytest']);
    expect(r.text('#scatter-box')).toContain('slow + low coverage (≥0.1s)');
    expect(r.text('#scatter-box')).toContain('slow + low coverage (≥0.5s)');
  });

  it('labels the log duration axis so the slow threshold can be read off it', () => {
    const r = mount(withScatter(undefined, [{ runner: 'pytest', roots: ['app'], status: 'measured', threshold: 0.5 }]));
    const labels = r.$$('#scatter-box text[data-tick]').map(label => label.textContent);

    expect(labels.length).toBeGreaterThanOrEqual(3);
    expect(labels).toContain('1s');
    expect(labels).toContain('10ms');
    const places = r.$$('#scatter-box text[data-tick]').map(label => Number(label.getAttribute('x')));
    expect([...places].sort((a, b) => a - b)).toEqual(places);  // left to right, increasing
    expect(Math.max(...places)).toBeLessThanOrEqual(690);        // inside the plot
  });

  it('merges runners that share a threshold into one zone', () => {
    const r = mount(withScatter(undefined, [
      { runner: 'pytest', roots: ['app'], status: 'measured', threshold: 0.5 },
      { runner: 'vitest', roots: ['src'], status: 'measured', threshold: 0.5 },
    ]));

    expect(zones(r).map(zone => zone.dataset.zone)).toEqual(['pytest / Vitest']);
  });

  it('follows the selected runner and keeps its own threshold', () => {
    const r = mount(projectedPayload());
    r.choose('#runner-filter', 'vitest');

    expect(zones(r).map(zone => zone.dataset.zone)).toEqual(['Vitest']);
    expect(r.text('#scatter-box')).toContain('(≥0.1s)');
  });

  it('starts at the slow threshold, reaches the right edge and has area even when no test is slow', () => {
    const r = mount(withScatter([{ index: 1, flag: 'ok', covered: 1, duration: 0.01 }]));
    const [zone] = zones(r);
    const points = outline(zone);
    const xs = points.map(([x]) => x);

    expect(zones(r)).toHaveLength(1);
    expect(Math.min(...xs)).toBeGreaterThan(48);
    expect(Math.max(...xs)).toBeCloseTo(672, 0);
    expect(new Set(points.map(point => point.join(','))).size).toBeGreaterThan(3);
    expect(area(points)).toBeGreaterThan(0);
  });

  it('stays visible when one test covers thousands of symbols', () => {
    const r = mount(withScatter([
      { index: 1, flag: 'ok', covered: 5000, duration: 0.2 },
      { index: 2, flag: 'slow-low', covered: 3, duration: 10 },
    ]));
    const points = outline(zones(r)[0]);
    const rightEdge = points.at(-2);
    const baseline = points.at(-1)[1];

    expect(baseline - rightEdge[1]).toBeGreaterThan(5); // a 10s test needs 250 symbols/s of 5000 to escape the zone
    expect(area(points)).toBeGreaterThan(100);
  });

  it('draws the boundary from the payload policy, not a hard-coded height', () => {
    const p = withScatter([{ index: 1, flag: 'ok', covered: 1000, duration: 0.5 }]);
    p.coverage_projection.low_coverage = { symbols: 500, per_second: 1 };
    const [first] = outline(zones(mount(p))[0]).slice(1); // the point on the slow threshold itself

    expect(first[1]).toBeCloseTo(236 - 208 * 500 / 1000, 0);
  });
});
