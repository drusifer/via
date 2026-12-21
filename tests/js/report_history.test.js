import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { mixed } from './report_payload.js';

const DIR = resolve(import.meta.dirname, '../../via/data/report');
const MARKUP = readFileSync(resolve(DIR, 'template.html'), 'utf8').replace(/<script>[\s\S]*<\/script>/, '');
let ViaReport;
const windows = [];
beforeAll(async () => { await import('../../via/data/report/report.js'); ViaReport = window.ViaReport; });
afterEach(() => windows.splice(0).forEach(win => win.close()));
const metric = (before, after) => ({ before, after, delta: after - before });
const aggregate = dur => ({ total_dur: dur, slow_dur: 0, flagged_count: 1, total_tests: 5 });

function payload() {
  const data = mixed();
  data.coverage.comparison = {
    total_dur: metric(4, 1.5), slow_dur: metric(1, 0), flagged_count: metric(3, 1),
    cov_pct: metric(90, 91.2), covered_symbols: metric(3, 4), file_deltas: [], prev_scatter: [],
    source_scope: null, by_lang: {},
  };
  data.coverage.history = { previous_retained: true, runs: [
    { ...aggregate(10), recorded_at: '2026-12-18T10:00:00Z', source_scope: { python: 'old', javascript: 'src' },
      scatter_points: [['tests/test_app.py::old baseline', 2, 8, 'slow-low'], ['tests/js/m.test.js::old baseline', 1, 7, 'ok']],
      by_lang: { python: aggregate(6), javascript: aggregate(4) } },
    { ...aggregate(4), recorded_at: '2026-12-19T10:00:00Z', scatter_points: [['tests/test_app.py::previous', 0.8, 3, 'ok']],
      by_lang: { python: aggregate(3), javascript: aggregate(1) } },
    { ...aggregate(1.5), recorded_at: '2026-12-20T10:00:00Z', source_scope: data.source_scope,
      by_lang: { python: aggregate(1), javascript: aggregate(0.5) } },
  ] };
  return data;
}

function mount(data = payload()) {
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html' });
  windows.push(dom.window);
  const doc = dom.window.document;
  const report = ViaReport.initReport(data, doc, dom.window);
  const select = index => {
    doc.querySelector('#history-baseline').value = String(index);
    doc.querySelector('#history-baseline').dispatchEvent(new dom.window.Event('change', { bubbles: true }));
  };
  const cells = label => [...doc.querySelectorAll('#ba-metrics-tbody tr')]
    .find(tr => tr.firstElementChild.textContent === label)?.textContent;
  return { doc, report, select, cells };
}

describe('older baseline versus latest comparison', () => {
  it('selects the oldest baseline against latest and restores the immediate previous comparison', () => {
    const { doc, select, cells } = mount();
    const control = doc.querySelector('#history-baseline');
    expect(doc.querySelector('label[for="history-baseline"]').textContent).toContain('Before');
    expect(control.tagName).toBe('SELECT');
    expect(control.value).toBe('1');
    const latestTests = doc.querySelector('#tests-tbody').textContent;
    const latestKpis = doc.querySelector('#kpi-grid').textContent;
    expect(doc.querySelectorAll('#history-baseline')).toHaveLength(1);
    expect(doc.querySelector('#history-controls').compareDocumentPosition(doc.querySelector('#scatter-box')) & 4).toBe(4);
    select(0);
    expect(cells('Total Test Duration')).toContain('10s1.5s-8.5s');
    expect(doc.querySelector('#history-after').textContent).toContain('Latest');
    expect(doc.querySelector('#ba-meta').textContent).toContain('source scope changed');
    expect(doc.querySelector('#ba-files-panel').hidden).toBe(true);
    expect(doc.querySelector('#tests-tbody').textContent).toBe(latestTests);
    expect(doc.querySelector('#kpi-grid').textContent).toBe(latestKpis);
    expect(doc.querySelector('#scatter-mode-toggle [data-mode="before"]').classList.contains('active')).toBe(true);
    const visible = () => [...doc.querySelectorAll('#scatter-box circle')].filter(circle => Number(circle.getAttribute('r')) > 0);
    expect(visible()).toHaveLength(2);
    visible()[0].dispatchEvent(new doc.defaultView.MouseEvent('mouseenter', { clientX: 5, clientY: 5 }));
    expect(doc.querySelector('#scatter-tip').textContent).toContain('old baseline');
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('2026-12-18');
    select(1);
    expect(cells('Total Test Duration')).toContain('4s1.5s-2.5s');
    expect(doc.querySelector('#ba-files-panel').hidden).toBe(false);
    expect(visible()).toHaveLength(1);
  });

  it('follows the language filter and leaves missing older metrics unavailable', () => {
    const data = payload();
    delete data.coverage.history.runs[0].by_lang.javascript;
    const { doc, report, select, cells } = mount(data);
    select(0);
    report.setLang('javascript');
    expect(cells('JavaScript duration')).toContain('—0.5s—');
    expect(doc.querySelector('#ba-metrics-tbody').textContent).not.toContain('91.2%');
    expect(doc.querySelector('#history-trend-data').textContent).toContain('Unavailable');
    expect(doc.querySelectorAll('#history-trend-chart circle')).toHaveLength(2);
    expect(doc.querySelectorAll('#tests-tbody tr[data-lang="python"]')).toHaveLength(0);
    expect(doc.querySelector('#scatter-mode-toggle [data-mode="before"]').classList.contains('active')).toBe(true);
    expect([...doc.querySelectorAll('#scatter-box circle')].filter(circle => Number(circle.getAttribute('r')) > 0)).toHaveLength(1);
    delete data.coverage.history.runs[1].scatter_points;
    select(1);
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('unavailable');
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('latest');
    expect(doc.querySelector('#scatter-mode-toggle').style.display).toBe('inline-flex');
    data.coverage.comparison.prev_scatter = [['tests/js/m.test.js::legacy previous', 0.8, 3, 'ok']];
    select(1);
    expect(doc.querySelector('#scatter-mode-toggle [data-mode="before"]').classList.contains('active')).toBe(true);
    expect(doc.querySelector('#scatter-baseline-status').textContent).not.toContain('unavailable');
    delete data.coverage.history.runs[0].scatter_points;
    select(0);
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('unavailable');
    expect(doc.querySelector('#scatter-mode-toggle').style.display).toBe('inline-flex');
  });

  it('shows retained duration trend data and labels an undated legacy baseline honestly', () => {
    const data = payload();
    data.coverage.history.runs[0].recorded_at = null;
    const { doc, select } = mount(data);
    expect(doc.querySelector('#history-baseline option').textContent).toContain('date not recorded');
    expect(doc.querySelectorAll('#history-trend-data tr')).toHaveLength(3);
    expect(doc.querySelector('#history-trend-chart svg').getAttribute('role')).toBe('img');
    select(0);
    expect(doc.querySelector('#history-trend-chart circle[data-baseline="true"]')).not.toBeNull();
    expect(doc.querySelector('#history-caveat').textContent).toContain('source scopes');
  });

  it('keeps controls hidden for legacy/no-history payloads', () => {
    const { doc } = mount(mixed());
    expect(doc.querySelector('#history-controls').hidden).toBe(true);
  });

  it('defaults to checked-in baseline without inserting it into rolling history', () => {
    const data = payload();
    data.coverage.baseline = { snapshot: {
      ...aggregate(12), recorded_at: '2026-12-17T21:34:00Z',
      scatter_points: [['tests/test_app.py::checked-in reference', 2, 5, 'ok']],
      source_scope: { python: 'old baseline scope' },
    }, current: data.coverage.history.runs.at(-1) };
    const { doc, select, cells } = mount(data);
    expect(doc.querySelector('#history-baseline').value).toBe('baseline');
    expect(doc.querySelector('#history-baseline option').textContent).toContain('Checked-in baseline');
    expect(cells('Total Test Duration')).toContain('12s1.5s-10.5s');
    expect(doc.querySelector('#ba-files-panel').hidden).toBe(true);
    expect(doc.querySelectorAll('#history-trend-data tr')).toHaveLength(3);
    expect(doc.querySelector('#history-trend-chart [data-reference="baseline"]')).not.toBeNull();
    doc.querySelector('#scatter-mode-toggle [data-mode="before"]').click();
    expect([...doc.querySelectorAll('#scatter-box circle')].filter(point => Number(point.getAttribute('r')) > 0)).toHaveLength(1);
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('Checked-in baseline');
    select(1);
    expect(cells('Total Test Duration')).toContain('4s1.5s-2.5s');
    expect(doc.querySelector('#ba-files-panel').hidden).toBe(false);
    select('baseline');
    expect(cells('Total Test Duration')).toContain('12s1.5s-10.5s');
  });

  it('supports a pinned baseline on the first rolling capture and explains invalid references', () => {
    const data = mixed();
    data.coverage.baseline = { snapshot: aggregate(12), current: { ...aggregate(1.5), recorded_at: '2026-12-20T10:00:00Z' } };
    const { doc, cells } = mount(data);
    expect(doc.querySelector('#history-controls').hidden).toBe(false);
    expect(doc.querySelectorAll('#history-baseline option')).toHaveLength(1);
    expect(cells('Total Test Duration')).toContain('12s1.5s-10.5s');
    expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('unavailable');
    expect(doc.querySelector('#history-trend-chart').innerHTML).not.toMatch(/NaN|Infinity/);
    const invalid = mixed();
    invalid.coverage.baseline_notice = 'Checked-in baseline unavailable: invalid version; using rolling history.';
    expect(mount(invalid).doc.querySelector('#baseline-notice').textContent).toContain('using rolling history');
  });

  it('never presents previous JavaScript coverage as current Python coverage', () => {
    const data = payload();
    data.coverage.history.runs[1].coverage_by_lang = { javascript: { kind: 'symbol', cov_pct: 77 } };
    data.coverage.history.runs[2].coverage_by_lang = { python: { kind: 'module', cov_pct: 91.2 } };
    const { doc, report, cells } = mount(data);
    report.setLang('python');
    expect(cells('Python coverage (Stmt + Branch)')).toContain('—91.2%—');
    expect(doc.querySelector('#ba-metrics-tbody').textContent).not.toContain('77%');
    expect([...doc.querySelectorAll('#ba-metrics-tbody tr')].find(tr => tr.firstElementChild.textContent === 'Python tests')
      .querySelector('.badge').classList.contains('b-neutral')).toBe(true);
  });

  it('plots very large finite durations without non-finite SVG coordinates or deltas', () => {
    const data = payload();
    data.coverage.history.runs[0].total_dur = 1e308;
    const { doc, select } = mount(data);
    select(0);
    expect(doc.querySelector('#history-trend-chart').innerHTML).not.toMatch(/NaN|Infinity/);
    expect(doc.querySelector('#ba-metrics-tbody').textContent).not.toMatch(/NaN|Infinity/);
  });

  it('withholds a coverage delta when the recorded coverage kind changed', () => {
    const data = payload();
    data.coverage.history.runs[0].coverage_by_lang = { python: { kind: 'symbol', cov_pct: 80 } };
    data.coverage.history.runs[2].coverage_by_lang = { python: { kind: 'module', cov_pct: 91.2 } };
    const { report, select, cells } = mount(data);
    select(0);
    report.setLang('python');
    expect(cells('Python coverage (Stmt + Branch)')).toContain('—91.2%—');
  });

  it('copies SUB decisions and both language-specific playbook sections', async () => {
    const { doc } = mount(mixed());
    const win = doc.defaultView;
    let copied;
    Object.defineProperty(win.navigator, 'clipboard', { value: { writeText: async text => { copied = text; } } });
    doc.querySelector('#copy-playbook-btn').click();
    await Promise.resolve();
    expect(copied).toContain('Merge Test Method');
    expect(copied).toContain('Never rely on SUB alone');
    expect(copied).toContain('Python (pytest)');
    expect(copied).toContain('JavaScript/TypeScript (Vitest)');
    expect(copied).toContain('npx vitest run');
    expect(copied).toContain('patch = ["subprocess"]');
  });
});
