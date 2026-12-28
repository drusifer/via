/**
 * Playwright checks for the test-quality report that jsdom cannot do (Smith R3, Switch C10/C11): real Tab order
 * and Space/Enter on the language filter, hash restore on reload, focus in a real browser, the slow + low zone
 * painted behind the dots, and a hostile payload parsed by a real HTML parser.
 * Everything deterministic is unit-tested in tests/js/report.test.js.
 */
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { expect, test } from '@playwright/test';
import { JS, projectedPayload } from '../js/report_payload.js';

const DIR = mkdtempSync(join(tmpdir(), 'via-report-'));
const RENDER = resolve(import.meta.dirname, 'render_report.py');

function page_for(name, payload) {
  const json = join(DIR, `${name}.json`);
  const html = join(DIR, `${name}.html`);
  writeFileSync(json, JSON.stringify(payload));
  execFileSync(process.env.VIA_PYTHON || 'python', [RENDER, json, html]);
  return `file://${html}`;
}

const filter = page => page.getByRole('group', { name: 'Filter by language' });
const button = (page, name) => filter(page).getByRole('button', { name });

test.describe('language filter in a real browser', () => {
  test('draws the keyboard focus ring inside the toggle, in a colour that contrasts with the button fill (D1)', async ({ page }) => {
    await page.goto(page_for('projected', projectedPayload()));
    for (const name of [/^All \(/, /^Python \(/, /^JavaScript \(/]) {
      const btn = button(page, name);
      await btn.focus();
      const ring = await btn.evaluate(el => {
        const s = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        const box = el.parentElement.getBoundingClientRect();
        const off = parseFloat(s.outlineOffset);
        const w = parseFloat(s.outlineWidth);
        return {
          inside: r.left - off - w >= box.left && r.right + off + w <= box.right && r.top - off - w >= box.top && r.bottom + off + w <= box.bottom,
          visible: s.outlineStyle !== 'none' && w > 0,
          contrasts: s.outlineColor !== s.backgroundColor,
        };
      });
      expect(ring).toEqual({ inside: true, visible: true, contrasts: true });
    }
  });

  test('is reachable by Tab and operable by Space and Enter, and the hash survives a reload', async ({ page }) => {
    await page.goto(page_for('projected', projectedPayload()));
    await button(page, /^All \(/).focus();
    await page.keyboard.press('Tab');
    await expect(button(page, /^Python \(/)).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(button(page, /^JavaScript \(/)).toBeFocused();

    await page.keyboard.press('Space');
    await expect(button(page, /^JavaScript \(/)).toHaveAttribute('aria-pressed', 'true');
    await expect(button(page, /^All \(/)).toHaveAttribute('aria-pressed', 'false');
    expect(page.url()).toContain('lang=javascript');

    await button(page, /^Python \(/).focus();
    await page.keyboard.press('Enter');
    await expect(button(page, /^Python \(/)).toHaveAttribute('aria-pressed', 'true');

    await button(page, /^JavaScript \(/).click();
    await page.reload();
    await expect(button(page, /^JavaScript \(/)).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('#tests-tbody tr').first()).toHaveAttribute('data-lang', 'javascript');
  });
});

test.describe('slow + low coverage zone in a real browser', () => {
  test('paints a visible zone behind the dots and uses no network', async ({ page }) => {
    const requests = [];
    page.on('request', r => requests.push(r.url()));
    await page.goto(page_for('zone', projectedPayload()));

    const zone = page.locator('#scatter-box polygon[data-zone]').first();
    await expect(zone).toBeVisible();
    const box = await zone.boundingBox();
    expect(box.width).toBeGreaterThan(40);
    expect(box.height).toBeGreaterThan(0);
    expect(requests.every(u => u.startsWith('file:'))).toBe(true);
  });
});

test.describe('hostile payload in a real browser', () => {
  const EVIL = '</script><img src=x onerror="window.__pwn=1"><!--<script>window.__pwn=2</script>';

  test('titles, paths, roots and a hostile hash stay inert text', async ({ page }) => {
    const dialogs = [];
    page.on('dialog', d => { dialogs.push(d.message()); d.dismiss(); });
    const payload = projectedPayload();
    payload.tests[2].test_id = `${JS}${EVIL}     "'\`\${x}`;
    payload.coverage_projection.notes = [EVIL];
    const url = page_for('evil', payload);

    await page.goto(`${url}#lang=%3Cimg%20src%3Dx%20onerror%3D%22window.__pwn%3D3%22%3E`);
    await page.locator('.chip[data-filter="all"]').click();

    expect(await page.evaluate(() => window.__pwn)).toBeUndefined();
    expect(dialogs).toEqual([]);
    await expect(page.locator('img, [onerror]')).toHaveCount(0);
    await expect(page.locator('script')).toHaveCount(1);
    await expect(page.locator('#tests-tbody')).toContainText(EVIL);
    await expect(page.locator('#parse-warnings')).toContainText(EVIL);
    await expect(button(page, /^All \(/)).toHaveAttribute('aria-pressed', 'true');
  });
});

test.describe('page margins', () => {
  for (const width of [420, 900, 1400]) {
    test(`keeps a gutter between the content and the window edge at ${width}px wide`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(page_for(`margins-${width}`, projectedPayload()));
      const edges = await page.locator('.wrap').evaluate(el => {
        const rects = [...el.children].filter(child => child.offsetParent !== null).map(child => child.getBoundingClientRect());
        return { left: Math.min(...rects.map(r => r.left)),
          right: document.documentElement.clientWidth - Math.max(...rects.map(r => r.right)),
          top: Math.min(...rects.map(r => r.top)),
          scrollsSideways: document.documentElement.scrollWidth > document.documentElement.clientWidth };
      });

      expect(edges.left).toBeGreaterThanOrEqual(16);
      expect(edges.right).toBeGreaterThanOrEqual(16);
      expect(edges.top).toBeGreaterThanOrEqual(8);
      expect(edges.scrollsSideways).toBe(false);
    });
  }
});
