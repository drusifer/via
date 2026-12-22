import { createHash } from 'node:crypto';
import { writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { coveredLines, lineStartsOf } from '../../via/data/js/via_v8_ranges.mjs';

const APP_URL = 'http://localhost:18765/static/app.js';
const PILOT_CASES = new Map([
  ['Query Flow\0glob query returns matching result card', 'query'],
  ['Status Bar\0loads and shows indexed directory info', 'status'],
]);

function isAppModule(event) {
  return event.url === APP_URL && event.isModule === true && event.startLine === 0 && event.startColumn === 0
    && !event.hasSourceURL && !event.sourceMapURL && !event.isLiveEdit;
}

function validRanges(functions, sourceLength) {
  let count = 0;
  for (const fn of functions) {
    count += fn.ranges.length;
    if (count > 10_000 || fn.ranges.some(range =>
      !Number.isSafeInteger(range.startOffset) || !Number.isSafeInteger(range.endOffset)
      || !Number.isSafeInteger(range.count) || range.count < 0 || range.startOffset < 0
      || range.endOffset <= range.startOffset || range.endOffset > sourceLength)) return false;
  }
  return count > 0;
}

async function startCapture(page) {
  const session = await page.context().newCDPSession(page);
  const scripts = new Map();
  const sources = [];
  let loaded = false;
  let unavailable = false;
  const onResponse = response => {
    if (response.url() === APP_URL && response.ok() && response.request().resourceType() === 'script') loaded = true;
  };
  page.on('response', onResponse);
  session.on('Debugger.scriptParsed', event => {
    if (!isAppModule(event)) return;
    if (scripts.size >= 8) { unavailable = true; return; }
    scripts.set(event.scriptId, session.send('Debugger.getScriptSource', { scriptId: event.scriptId })
      .then(result => result.scriptSource, () => null));
  });
  try {
    await session.send('Debugger.enable');
    await session.send('Profiler.enable');
    await session.send('Profiler.startPreciseCoverage', { callCount: true, detailed: true });
  } catch (error) {
    page.off('response', onResponse);
    await session.detach().catch(() => {});
    throw error;
  }

  async function checkpoint() {
    try {
      const { result } = await session.send('Profiler.takePreciseCoverage');
      for (const script of result) {
        if (script.url !== APP_URL || !loaded || !scripts.has(script.scriptId)) continue;
        const source = await scripts.get(script.scriptId);
        if (sources.length >= 8 || typeof source !== 'string' || Buffer.byteLength(source) > 256 * 1024
            || !validRanges(script.functions, source.length)) {
          unavailable = true;
          continue;
        }
        const sha256 = createHash('sha256').update(source, 'utf8').digest('hex');
        const lines = coveredLines(script.functions, { source, lineStarts: lineStartsOf(source), wrap: 0 });
        sources.push({ url: APP_URL, sha256, lines });
      }
    } catch {
      unavailable = true;
    }
  }

  async function finish() {
    try {
      await checkpoint();
      await session.send('Profiler.stopPreciseCoverage');
    } finally {
      page.off('response', onResponse);
      await session.detach().catch(() => {});
    }
    return unavailable ? [] : sources;
  }
  return { checkpoint, finish };
}

export async function browserCoverageFixture({ page, browserName }, use, info) {
  const directory = process.env.VIA_PLAYWRIGHT_JS_DIR;
  const capture = process.env.VIA_PLAYWRIGHT_JS_RUN;
  const name = PILOT_CASES.get(info.titlePath.slice(-2).join('\0'));
  const eligible = directory && capture && browserName === 'chromium' && info.project.name === 'chromium'
    && info.repeatEachIndex === 0 && info.retry === 0 && name;
  const collector = eligible ? await startCapture(page).catch(() => null) : null;
  try {
    await use(collector?.checkpoint);
  } finally {
    if (collector) {
      const sources = await collector.finish().catch(() => []);
      // One fresh artifact per selected case. The managed parent chooses and owns the directory.
      await writeFile(join(directory, `${name}.json`), JSON.stringify({ version: 1, capture, sources }),
        { flag: 'wx', mode: 0o600 }).catch(() => {});
    }
  }
}
