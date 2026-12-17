/**
 * Playwright checks for the test-quality report that jsdom cannot do (Task 4.3, Smith R3, Switch C10/C11):
 * real Tab order and Space/Enter on the language filter, hash restore on reload, focus in a real browser,
 * banner visibility above the fold, and a hostile payload parsed by a real HTML parser.
 * Everything deterministic is unit-tested in tests/js/report.test.js.
 */
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { expect, test } from '@playwright/test';
import { JS, entries, mixed, pythonOnly } from '../js/report_payload.js';

// Built from a variable: eslint's no-script-url flags any literal that starts with "javascript:", banner text included.
const JS_NAME = 'JavaScript';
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
    await page.goto(page_for('mixed', mixed()));
    for (const name of [/^All \(/, /^Python \(/, /^JS \(/]) {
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
    await page.goto(page_for('mixed', mixed()));
    await button(page, /^All \(/).focus();
    await page.keyboard.press('Tab');
    await expect(button(page, /^Python \(/)).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(button(page, /^JS \(/)).toBeFocused();

    await page.keyboard.press('Space');
    await expect(button(page, /^JS \(/)).toHaveAttribute('aria-pressed', 'true');
    await expect(button(page, /^All \(/)).toHaveAttribute('aria-pressed', 'false');
    expect(page.url()).toContain('#lang=javascript');

    await button(page, /^Python \(/).focus();
    await page.keyboard.press('Enter');
    await expect(button(page, /^Python \(/)).toHaveAttribute('aria-pressed', 'true');

    await button(page, /^JS \(/).click();
    await page.reload();
    await expect(button(page, /^JS \(/)).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('.lang-kpis')).toHaveCount(1);
    await expect(page.locator('#tests-tbody tr').first()).toHaveAttribute('data-lang', 'javascript');
  });

  test('announces the count change and moves focus to the empty state', async ({ page }) => {
    await page.goto(page_for('mixed', mixed()));
    await button(page, /^Python \(/).click();
    await expect(page.locator('#filter-live')).toHaveText('Showing 2 tests: Python');

    await page.locator('.chip[data-filter="slow-0uniq"]').click();
    await expect(page.locator('#empty-state')).toBeFocused();
    await expect(page.locator('#empty-state')).toHaveText('No tests match the current filters. Clear filters to see all 6 tests.');
  });

  test('puts the not-run banner above the KPI cards on the first screen, with no network use', async ({ page }) => {
    const requests = [];
    page.on('request', r => requests.push(r.url()));
    const payload = mixed({ languages: { javascript: { ran: false, status: 'stale', reason: 'disabled', detail: 'disabled by --no-js' } } });
    await page.goto(page_for('nojs', payload));

    const banner = page.getByRole('status').filter({ hasText: `${JS_NAME}: not run (disabled by --no-js) - showing results from` });
    await expect(banner).toBeVisible();
    const box = await banner.boundingBox();
    const kpi = await page.locator('#kpi-grid').boundingBox();
    expect(box.y).toBeLessThan(kpi.y);
    expect(box.y + box.height).toBeLessThan(page.viewportSize().height);
    expect(requests.every(u => u.startsWith('file:'))).toBe(true);
  });

  test('a Python-only report has no filter and no banner', async ({ page }) => {
    await page.goto(page_for('py', pythonOnly()));

    await expect(page.locator('#lang-filter-row')).toBeHidden();
    await expect(page.locator('.lang-banner')).toHaveCount(0);
  });

  test('a healthy Python-only report describes the empty Flagged view and offers no Clear filters button (N1)', async ({ page }) => {
    const healthy = pythonOnly();
    healthy.tests = healthy.tests.map(t => ({ ...t, flag: 'ok', failed: false }));
    await page.goto(page_for('healthy', healthy));

    await expect(page.locator('#empty-state')).toHaveText('No tests flagged. Select All Tests to see all 2 tests.');
    await expect(page.getByRole('button', { name: 'Clear filters' })).toHaveCount(0);
  });
});

test.describe('hostile payload in a real browser', () => {
  const EVIL = '</script><img src=x onerror="window.__pwn=1"><!--<script>window.__pwn=2</script>';

  test('titles, paths, roots and a hostile hash stay inert text', async ({ page }) => {
    const dialogs = [];
    page.on('dialog', d => { dialogs.push(d.message()); d.dismiss(); });
    const payload = mixed({ languages: { javascript: { source_scope: EVIL } }, payload: { source_scope: { python: EVIL, javascript: EVIL } } });
    payload.tests[2].test_id = `${JS}${EVIL}     "'\`\${x}`;
    payload.files[1].file = EVIL;
    const url = page_for('evil', payload);

    await page.goto(`${url}#lang=%3Cimg%20src%3Dx%20onerror%3D%22window.__pwn%3D3%22%3E`);
    await page.locator('.chip[data-filter="all"]').click();

    expect(await page.evaluate(() => window.__pwn)).toBeUndefined();
    expect(dialogs).toEqual([]);
    await expect(page.locator('img, [onerror]')).toHaveCount(0);
    await expect(page.locator('script')).toHaveCount(1);
    await expect(page.locator('#tests-tbody')).toContainText(EVIL);
    await expect(page.locator('#scope-note')).toContainText(EVIL);
    await expect(button(page, /^All \(/)).toHaveAttribute('aria-pressed', 'true');
  });
});
