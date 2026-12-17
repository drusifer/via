import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { beforeAll, describe, expect, it } from 'vitest';
import { mixed } from './report_payload.js';

const DIR = resolve(import.meta.dirname, '../../via/data/report');
const MARKUP = readFileSync(resolve(DIR, 'template.html'), 'utf8').replace(/<script>[\s\S]*<\/script>/, '');
let ViaReport;

beforeAll(async () => {
  await import('../../via/data/report/report.js');
  ViaReport = window.ViaReport;
});

function mount(opts) {
  const dom = new JSDOM(MARKUP, { url: 'http://localhost/report.html#lang=javascript' });
  const report = ViaReport.initReport(mixed(), dom.window.document, dom.window, opts);
  return { dom, report, doc: dom.window.document };
}

describe('report construction seam', () => {
  it('defers rendering but retains hash state and input listeners', () => {
    const { dom, report, doc } = mount({ deferRender: true });
    expect(report.state.lang).toBe('javascript');
    expect(doc.querySelector('#tests-tbody').children).toHaveLength(0);
    expect(doc.querySelector('#scatter-box circle')).toBeNull();

    report.state.flag = 'all';
    const search = doc.querySelector('#search-input');
    search.value = 'add';
    search.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    expect(report.state.q).toBe('add');
    expect(doc.querySelector('#tests-tbody').children.length).toBeGreaterThan(0);
    expect(doc.querySelector('#scatter-box circle')).toBeNull();
    dom.window.close();
  });

  it('renders only the selected unit until a full render is requested', () => {
    const { dom, report, doc } = mount({ deferRender: true });
    report.units.renderKpis();
    expect(doc.querySelectorAll('.lang-kpis')).toHaveLength(1);
    expect(doc.querySelector('#scatter-box circle')).toBeNull();
    report.renderAll();
    expect(doc.querySelectorAll('#scatter-box circle')).toHaveLength(4);
    dom.window.close();
  });

  it('renders immediately unless deferRender is exactly true', () => {
    for (const opts of [undefined, {}, { deferRender: false }, { deferRender: 'true' }]) {
      const { dom, doc } = mount(opts);
      expect(doc.querySelectorAll('.lang-kpis')).toHaveLength(1);
      expect(doc.querySelectorAll('#scatter-box circle')).toHaveLength(4);
      dom.window.close();
    }
  });
});
