import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { entries, mixed, row } from './report_payload.js';

const DIR = resolve(import.meta.dirname, '../../via/data/report');
const MARKUP = readFileSync(resolve(DIR, 'template.html'), 'utf8').replace(/<script>[\s\S]*<\/script>/, '');
let ViaReport;
const windows = [];
beforeAll(async () => { await import('../../via/data/report/report.js'); ViaReport = window.ViaReport; });
afterEach(() => windows.splice(0).forEach(win => win.close()));

function fixture(lang = 'python') {
  const tests = [
    row('z narrow', lang, { dur: 4 }), row('a narrow', lang, { dur: 8 }),
    row('middle', lang, { dur: 0.5 }), row('broad', lang, { dur: 0.1 }),
  ];
  const symbols = Array.from({ length: 30 }, (_, index) => [
    'src/' + Math.floor(index / 10) + '.py:f' + index, 'function', [], ...(lang === 'python' ? [] : [lang]),
  ]);
  symbols[0][2] = [0, 1];
  for (const index of [0, 1, 10, 11]) symbols[index][2].push(2);
  for (const index of [0, 1, 2, 3, 10, 11, 12, 13, 20, 21, 22, 23]) symbols[index][2].push(3);
  return { tests, symbols, languages: entries() };
}
const forLanguage = (data, lang = 'python') => ViaReport.buildCoverageSpectrum(data).find(panel => panel.lang === lang);

describe('continuous coverage breadth', () => {
  it('uses the complete symbol/file inventory, sorts every test deterministically, and does not mutate input', () => {
    const data = fixture();
    const before = JSON.stringify(data);
    const result = forLanguage(data);
    expect(result.ranked.map(test => test.testId)).toEqual(['a narrow', 'z narrow', 'middle', 'broad']);
    expect(result.productionSymbols).toBe(30);
    expect(result.productionFiles).toBe(3);
    expect(result.ranked[0].score).toBeCloseTo(100 * Math.sqrt((1 / 30) * (1 / 3)));
    expect(result.ranked[3]).toMatchObject({ symbols: 12, files: 3 });
    expect(result.ranked[3].score).toBeCloseTo(100 * Math.sqrt(12 / 30));
    expect(JSON.stringify(data)).toBe(before);
  });

  it('bins exact five-point boundaries and preserves missing versus zero durations', () => {
    const bins = ViaReport.buildCoverageHistogram([
      { score: 0, duration: 0 }, { score: 4.999, duration: 2 },
      { score: 5, duration: null }, { score: 10, duration: 0.5 },
      { score: 95, duration: 1 }, { score: 100, duration: 3 },
    ]);
    expect(bins).toHaveLength(20);
    expect(bins[0]).toMatchObject({ lower: 0, upper: 5, count: 2, duration: 2, knownDurations: 2, missingDurations: 0, firstRank: 0 });
    expect(bins[1]).toMatchObject({ count: 1, duration: 0, knownDurations: 0, missingDurations: 1, firstRank: 2 });
    expect(bins[2]).toMatchObject({ count: 1, duration: 0.5 });
    expect(bins[19]).toMatchObject({ lower: 95, upper: 100, count: 2, duration: 4, firstRank: 4 });
    expect(bins.reduce((sum, bin) => sum + bin.count, 0)).toBe(6);
    expect(ViaReport.buildCoverageHistogram([{ score: 10, duration: 1e308 }, { score: 10, duration: 1e308 }])[2])
      .toMatchObject({ count: 2, knownDurations: 2, duration: null });
  });

  it('deduplicates symbol links and rejects fractional, out-of-range and cross-language indices', () => {
    const data = fixture();
    data.tests.push(row('js', 'javascript'));
    data.tests.push({ ...row('invalid identifier', 'python'), test_id: { invalid: 'identifier' } });
    data.symbols[0][2].push(0, 0, 0, 0, 0, 0, 0.5, '0', -1, 999, 4, 5);
    data.symbols.push([...data.symbols[0]]);
    const result = forLanguage(data);
    expect(result.productionSymbols).toBe(30);
    expect(result.ranked.find(test => test.testId === 'z narrow').symbols).toBe(1);
    expect(result.unclassified.reasons.identifier).toBe(1);
    expect(forLanguage(data, 'javascript').ranked).toHaveLength(0);
  });

  it('keeps bookkeeping-only, no-link, skipped and nonpassing examples separate from ranked tests', () => {
    const data = fixture();
    const add = (id, extra) => { const index = data.tests.length; data.tests.push(row(id, 'python', extra)); return index; };
    const bookkeeping = add('bookkeeping only');
    add('no links'); add('also no links'); add('yet more no links');
    const skipped = add('skip', { status: 'skip', skipped: true });
    const failed = add('fail', { status: 'fail', failed: true });
    const outcome = add('unknown outcome', { status: 'error' });
    data.symbols[0][2].push(skipped, failed, outcome);
    data.symbols.push(['via/pytest_plugin.py:instrumentation', 'function', [bookkeeping, 0, 1, 2, 3]]);
    const result = forLanguage(data);
    expect(result.ranked).toHaveLength(4);
    expect(result.excludedInstrumentation).toBe(1);
    expect(result.unclassified.count).toBe(7);
    expect(result.unclassified.samples).toHaveLength(5);
    expect(new Set(result.unclassified.samples.map(test => test.reason))).toEqual(new Set(['bookkeeping-only', 'no-links', 'skipped', 'failed', 'outcome']));
    expect(result.productionFiles).toBe(3);
    data.languages[0] = { ...data.languages[0], ran: false, status: 'stale' };
    const stale = forLanguage(data);
    expect(stale.ranked).toHaveLength(0);
    expect(stale.unclassified.count).toBe(data.tests.length);
    expect(stale.unclassified.samples.every(test => test.reason === 'not-current')).toBe(true);
  });
});

function mount(data, opts) {
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html' });
  windows.push(dom.window);
  const doc = dom.window.document;
  const api = ViaReport.initReport(data, doc, dom.window, opts);
  return { doc, api, bin: index => doc.querySelector('.spectrum-bin[data-bin="' + index + '"]'),
    before: () => doc.querySelector('#scatter-mode-toggle [data-mode="before"]').click(),
    after: () => doc.querySelector('#scatter-mode-toggle [data-mode="after"]').click() };
}
function compact(index, count, seconds = count, missing = 0) {
  return Array.from({ length: 20 }, (_, i) => i === index ? [count, seconds, missing] : [0, 0, 0]);
}
function combinedFixture() {
  const py = fixture(), js = fixture('javascript'), data = mixed();
  data.tests = py.tests.concat(js.tests);
  data.symbols = py.symbols.concat(js.symbols.map(symbol => [symbol[0], symbol[1], symbol[2].map(index => index + py.tests.length), 'javascript']));
  data.tests.push(row('only bookkeeping', 'python'));
  data.symbols.push(['via/pytest_plugin.py:instrumentation', 'function', [data.tests.length - 1]]);
  return data;
}

it('renders one noninteractive centered histogram, combining languages and keeping latest examples', () => {
  const { doc, api, bin } = mount(combinedFixture());
  expect(doc.querySelectorAll('.spectrum-histogram')).toHaveLength(1);
  expect(doc.querySelector('#coverage-spectrum #scatter-mode-toggle')).toBeNull();
  expect(doc.querySelector('#graph-view-controls').compareDocumentPosition(doc.querySelector('#coverage-spectrum')) & 4).toBe(4);
  expect(doc.querySelector('#history-controls').compareDocumentPosition(doc.querySelector('#coverage-spectrum')) & 4).toBe(4);
  expect(doc.querySelector('#coverage-spectrum').compareDocumentPosition(doc.querySelector('#scatter-box')) & 4).toBe(4);
  expect(doc.querySelector('#coverage-spectrum').textContent).toContain('Playwright');
  const bins = [...doc.querySelectorAll('.spectrum-bin')];
  expect(bins).toHaveLength(20);
  expect(bins[0].dataset.bin).toBe('19');
  expect(bins[19].dataset.bin).toBe('0');
  expect(bin(2).textContent).toContain('4 tests');
  expect(bin(2).querySelector('.spectrum-bin-bar').style.width).toBe('100%');
  expect(bin(2).querySelector('.spectrum-bin-bar').style.margin).toBe('0px auto');
  expect(bin(12).querySelector('.spectrum-bin-bar').style.width).toBe('50%');
  expect(doc.querySelectorAll('#coverage-spectrum input[type="range"], #coverage-spectrum button.spectrum-bin')).toHaveLength(0);
  expect(doc.querySelector('.spectrum-unknown').textContent).toContain('Latest unclassified');
  expect(doc.querySelectorAll('.spectrum-unknown-samples li')).toHaveLength(1);
  doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(parseFloat(bin(5).querySelector('.spectrum-bin-bar').style.width)).toBeCloseTo(100 * 1 / 24);
  api.setLang('javascript');
  expect(doc.querySelectorAll('.spectrum-histogram')).toHaveLength(1);
  expect(bin(2).title).toContain('2 tests');
});

it('shares requested Before/After with scatter even when baseline points are absent, on a fixed comparison scale', () => {
  const data = combinedFixture();
  data.breadth_by_lang = { python: compact(2, 4, 8), javascript: compact(2, 2, 4) };
  data.coverage.baseline = { snapshot: { total_dur: 8, recorded_at: '2026-12-18',
    breadth_by_lang: { python: compact(2, 10, 20), javascript: compact(12, 2, 4) } }, current: { total_dur: 2 } };
  const { doc, api, bin, before, after } = mount(data);
  expect(doc.querySelector('#spectrum-status').textContent).toContain('After');
  expect(parseFloat(bin(2).querySelector('.spectrum-bin-bar').style.width)).toBeCloseTo(60);
  expect(doc.querySelector('#scatter-mode-toggle').style.display).toBe('inline-flex');
  before();
  expect(doc.querySelector('#spectrum-status').textContent).toContain('Before');
  expect(doc.querySelector('#spectrum-status').textContent).toContain('Checked-in baseline');
  expect(doc.querySelector('.spectrum-unknown')).toBeNull();
  expect(bin(2).textContent).toContain('10 tests');
  expect(bin(2).querySelector('.spectrum-bin-bar').style.width).toBe('100%');
  expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('showing latest');
  expect(doc.querySelector('#scatter-mode-toggle [data-mode="before"]').getAttribute('aria-pressed')).toBe('true');
  api.setLang('javascript');
  expect(bin(12).textContent).toContain('2 tests');
  doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(bin(12).textContent).toContain('4.000s');
  after();
  expect(bin(2).title).toContain('2 tests');
  expect(doc.querySelector('#spectrum-status').textContent).toContain('After');
  expect(doc.querySelector('.spectrum-unknown')).toBeNull();
  api.setLang('all');
  expect(doc.querySelector('.spectrum-unknown').textContent).toContain('only bookkeeping');
});

it('selects rolling Before bins and reports missing or partial language data without using scatter coverage', () => {
  const data = combinedFixture();
  data.coverage.history = { previous_retained: true, runs: [
    { total_dur: 8, recorded_at: 'oldest', scatter_points: [['tests/js/m.test.js::old', 1, 40, 'ok']] },
    { total_dur: 5, recorded_at: 'previous', breadth_by_lang: { python: compact(1, 3) } },
    { total_dur: 2 },
  ] };
  const { doc, api, bin } = mount(data);
  const select = index => { const picker = doc.querySelector('#history-baseline'); picker.value = String(index); picker.dispatchEvent(new doc.defaultView.Event('change')); };
  select(1);
  expect(doc.querySelector('#spectrum-status').textContent).toContain('Before');
  expect(bin(1).textContent).toContain('3 tests');
  expect(doc.querySelector('#spectrum-status').textContent).toContain('JavaScript');
  expect(doc.querySelector('#spectrum-status').textContent).toContain('unavailable');
  api.setLang('javascript');
  expect(doc.querySelector('.spectrum-histogram')).toBeNull();
  expect(doc.querySelector('#spectrum-status').textContent).toContain('unavailable');
  select(0);
  expect(doc.querySelector('.spectrum-histogram')).toBeNull();
  expect(doc.querySelector('#spectrum-status').textContent).toContain('unavailable');
  expect(doc.querySelector('#scatter-baseline-status').textContent).toContain('Before');
});

it('uses valid immediate-previous breadth fallback and rejects malformed compact histograms', () => {
  const data = combinedFixture();
  const metric = { before: 1, after: 1, delta: 0 };
  data.coverage.comparison = { prev_scatter: [], prev_breadth_by_lang: { python: compact(0, 7, 0, 7) },
    total_dur: metric, slow_dur: metric, flagged_count: metric, covered_symbols: metric, cov_pct: metric,
    file_deltas: [], source_scope: null, by_lang: {} };
  const { doc, bin, before } = mount(data);
  before();
  expect(bin(0).textContent).toContain('7 tests');
  doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(bin(0).textContent).toContain('Duration missing');
  const invalid = combinedFixture();
  invalid.coverage.baseline = { snapshot: { total_dur: 3, breadth_by_lang: { python: compact(1, 1) } }, current: { total_dur: 2 } };
  invalid.coverage.baseline.snapshot.breadth_by_lang.python[1] = [1, 0, 2];
  const mounted = mount(invalid);
  mounted.before();
  expect(mounted.doc.querySelector('#spectrum-status').textContent).toContain('unavailable');
  expect(mounted.doc.querySelector('.spectrum-histogram')).toBeNull();
});

it('keeps twenty bins for large reports and distinguishes missing duration from known zero', () => {
  const data = mixed();
  data.tests = Array.from({ length: 5000 }, (_, index) => row('test' + index, 'python', { dur: index === 2417 ? 1000 : 1 }));
  data.symbols = [['src/a.py:f', 'function', data.tests.map((_, index) => index)]];
  const { doc, api, bin } = mount(data, { deferRender: true });
  api.units.renderSpectrum();
  doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(doc.querySelectorAll('.spectrum-bin')).toHaveLength(20);
  expect(bin(19).textContent).toContain('5999.000s');
  const zero = combinedFixture();
  zero.tests[0].dur = 0; zero.tests[1].dur = null; zero.tests[2].dur = null;
  zero.languages = entries().map(entry => ({ ...entry, source_scope: null }));
  zero.source_scope = null;
  const mounted = mount(zero);
  mounted.api.setLang('python');
  mounted.doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(mounted.bin(2).textContent).toContain('0.000s');
  expect(mounted.bin(2).textContent).toContain('1 missing');
  expect(mounted.bin(5).textContent).toContain('Duration missing');
  expect(mounted.doc.querySelector('.spectrum-provenance').textContent).toContain('run freshness are unverified');
});
