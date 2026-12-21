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

it('renders centered broad-to-narrow bins with count/time widths, rank selection and language filtering', () => {
  const py = fixture(), js = fixture('javascript');
  const data = mixed();
  data.tests = py.tests.concat(js.tests);
  data.symbols = py.symbols.concat(js.symbols.map(symbol => [symbol[0], symbol[1], symbol[2].map(index => index + py.tests.length), 'javascript']));
  data.tests.push(row('only bookkeeping', 'python'));
  data.symbols.push(['via/pytest_plugin.py:instrumentation', 'function', [data.tests.length - 1]]);
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html' });
  windows.push(dom.window);
  const doc = dom.window.document;
  const api = ViaReport.initReport(data, doc, dom.window, { deferRender: true });
  api.units.renderSpectrum();
  expect(doc.querySelectorAll('.spectrum-panel')).toHaveLength(2);
  expect(doc.querySelector('#coverage-spectrum').textContent).toContain('Playwright');
  const panel = doc.querySelector('.spectrum-panel[data-lang="python"]');
  const range = panel.querySelector('input[type="range"]');
  const bins = [...panel.querySelectorAll('.spectrum-bin')];
  expect(bins).toHaveLength(20);
  expect(bins[0].dataset.bin).toBe('19');
  expect(bins[19].dataset.bin).toBe('0');
  expect(panel.querySelector('.spectrum-histogram').textContent).toContain('Broader');
  const narrow = panel.querySelector('.spectrum-bin[data-bin="2"]');
  expect(narrow.querySelector('.spectrum-bin-bar').style.width).toBe('100%');
  expect(narrow.querySelector('.spectrum-bin-bar').style.margin).toBe('0px auto');
  expect(panel.querySelector('.spectrum-bin[data-bin="12"] .spectrum-bin-bar').style.width).toBe('50%');
  expect(panel.querySelector('.spectrum-detail').textContent).toContain('a narrow');
  expect(panel.querySelectorAll('.spectrum-unknown-samples li')).toHaveLength(1);
  expect(panel.querySelector('.spectrum-unknown').textContent).toContain('bookkeeping');
  panel.querySelector('.spectrum-bin[data-bin="12"]').click();
  expect(range.value).toBe('3');
  narrow.click();
  expect(range.value).toBe('0');
  range.value = '3';
  range.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
  expect(panel.querySelector('.spectrum-detail').textContent).toContain('broad');
  expect(panel.querySelector('.spectrum-detail').textContent).toContain('Symbols: 12/30');
  doc.querySelector('[data-spectrum-mode="time"]').click();
  expect(doc.querySelector('.spectrum-panel[data-lang="python"] input').value).toBe('3');
  expect(parseFloat(doc.querySelector('.spectrum-panel[data-lang="python"] .spectrum-bin[data-bin="5"] .spectrum-bin-bar').style.width)).toBeCloseTo(100 * 0.5 / 12);
  expect(doc.querySelector('.spectrum-panel[data-lang="python"] .spectrum-detail').textContent).toContain('0.100s per test');
  api.setLang('javascript');
  expect(doc.querySelectorAll('.spectrum-panel')).toHaveLength(1);
  expect(doc.querySelector('.spectrum-panel').dataset.lang).toBe('javascript');
});

it('keeps only twenty displayed bins for large ranks while summing all recorded time', () => {
  const data = mixed();
  data.tests = Array.from({ length: 5000 }, (_, index) => row('test' + String(index).padStart(5, '0'), 'python', { dur: index === 2417 ? 1000 : 1 }));
  data.symbols = [['src/a.py:f', 'function', data.tests.map((_, index) => index)]];
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html' });
  windows.push(dom.window);
  const doc = dom.window.document;
  const api = ViaReport.initReport(data, doc, dom.window, { deferRender: true });
  api.units.renderSpectrum();
  doc.querySelector('[data-spectrum-mode="time"]').click();
  const panel = doc.querySelector('.spectrum-panel[data-lang="python"]');
  expect(panel.querySelectorAll('.spectrum-bin')).toHaveLength(20);
  expect(panel.querySelector('.spectrum-bin[data-bin="19"]').textContent).toContain('5999.000s');
  expect(panel.querySelector('input').max).toBe('4999');
});

it('distinguishes missing duration bins from known zero and labels unknown capture provenance', () => {
  const data = mixed(), source = fixture();
  data.tests = source.tests;
  data.symbols = source.symbols;
  data.tests[0].dur = 0;
  data.tests[1].dur = null;
  data.tests[2].dur = null;
  data.tests[3].dur = 0.4;
  data.source_scope = null;
  data.languages = entries().map(entry => ({ ...entry, source_scope: null }));
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html' });
  windows.push(dom.window);
  const doc = dom.window.document;
  const api = ViaReport.initReport(data, doc, dom.window, { deferRender: true });
  api.units.renderSpectrum();
  doc.querySelector('[data-spectrum-mode="time"]').click();
  const panel = doc.querySelector('.spectrum-panel[data-lang="python"]');
  expect(panel.querySelector('.spectrum-bin[data-bin="2"]').textContent).toContain('0.000s');
  expect(panel.querySelector('.spectrum-bin[data-bin="2"]').textContent).toContain('1 missing');
  expect(panel.querySelector('.spectrum-bin[data-bin="5"]').textContent).toContain('Duration missing');
  expect(panel.querySelector('.spectrum-provenance').textContent).toContain('run freshness are unverified');
  expect(panel.textContent).toContain('available coverage');
});
