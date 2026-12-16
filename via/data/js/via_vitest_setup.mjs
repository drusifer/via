// via per-test coverage capture (Sprint 29, ADR-29-1/-2). Injected by vitest.via.config.mjs.
// Static file: no generated content. Reads only VIA_JS_OUT and VIA_JS_ROOTS from the environment.
// Writes only inside VIA_JS_OUT/cov, atomically (<pid>-<hex>.json.tmp renamed to <pid>-<hex>.json).
import inspector from 'node:inspector';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { beforeAll, beforeEach, afterEach, afterAll } from 'vitest';

const OUT = process.env.VIA_JS_OUT ? fs.realpathSync(process.env.VIA_JS_OUT) : '';
// VIA_JS_OUT is `<project>/.via/js`; the project root (not vitest's cwd, which may be a subdirectory such
// as web/) is the base for every recorded path, matching the index's project-relative paths.
const ROOT = OUT ? fs.realpathSync(path.resolve(OUT, '..', '..')) : fs.realpathSync(process.cwd());
const COV_DIR = OUT ? path.join(OUT, 'cov') : '';
// Never recorded, even under an explicit --js-source root.
const ALWAYS_EXCLUDED = new Set(['node_modules', '.via', '.git']);
// The single exclusion list lives in via (source_roots.JS_NON_SOURCE_DIRS) and arrives in config.json.
function readExcludedSegments() {
  try {
    const parsed = JSON.parse(fs.readFileSync(path.join(OUT, 'config.json'), 'utf8'));
    const list = Array.isArray(parsed.excluded_segments) ? parsed.excluded_segments : [];
    return new Set(list.filter((v) => typeof v === 'string').slice(0, 256));
  } catch {
    return new Set();
  }
}
const TEST_FILE = /\.(test|spec)\.[cm]?[jt]sx?$/;
const MAX_LINES_PER_TEST = 200000;

function parseRoots() {
  const raw = process.env.VIA_JS_ROOTS;
  if (!raw) return null;
  try {
    const value = JSON.parse(raw);
    if (!Array.isArray(value)) return null;
    return value.filter((v) => typeof v === 'string' && v.length > 0 && v.length <= 1024).slice(0, 64);
  } catch {
    return null;
  }
}
const ROOTS = parseRoots();
const EXCLUDED_SEGMENTS = OUT ? readExcludedSegments() : new Set();

const toPosix = (p) => p.split(path.sep).join('/');
const insideRoot = (real) => real === ROOT || real.startsWith(ROOT + path.sep);

const session = new inspector.Session();
session.connect();
const post = (method, params) =>
  new Promise((resolve, reject) => session.post(method, params, (err, res) => (err ? reject(err) : resolve(res))));

const scripts = new Map(); // scriptId -> {url, sourceMapURL}
session.on('Debugger.scriptParsed', (e) => scripts.set(e.params.scriptId, e.params));
// Enabling the Debugger domain replays every loaded script (about 1000 with jsdom, ~0.2 s per worker), so it is
// only enabled if a module cannot be read from Vitest's own module records.
let debuggerEnabled = false;
async function enableDebugger() {
  if (debuggerEnabled) return;
  debuggerEnabled = true;
  await post('Debugger.enable');
}

const pathCache = new Map(); // url -> rel posix path or null
function relativeSource(url) {
  if (pathCache.has(url)) return pathCache.get(url);
  let result = null;
  try {
    if (url.startsWith('file://')) {
      const real = fs.realpathSync(fileURLToPath(url.split('?')[0]));
      if (insideRoot(real)) {
        const rel = toPosix(path.relative(ROOT, real));
        const parts = rel.split('/');
        const dirs = parts.slice(0, -1);
        const inRoots = !ROOTS || ROOTS.some((r) => rel === r || rel.startsWith(r.replace(/\/+$/, '') + '/'));
        // An explicit root (VIA_JS_ROOTS) overrides the directory rules (build, dist, tests, hidden dirs).
        const soft = !ROOTS && dirs.some((s) => EXCLUDED_SEGMENTS.has(s) || (s.startsWith('.') && s.length > 1));
        const hard = TEST_FILE.test(rel) || parts.some((s) => ALWAYS_EXCLUDED.has(s));
        if (!hard && !soft && inRoots) result = rel;
      }
    }
  } catch {
    result = null;
  }
  pathCache.set(url, result);
  return result;
}

// --- Source maps -------------------------------------------------------------------------------
// Vitest's SSR transform hoists `export` bindings onto extra leading lines and wraps the module in a
// function on line 1, so V8 line numbers do not equal source lines. The per-module source map that the
// worker keeps (or an inline data: map) translates them back. Decoded here (base64 VLQ) so no extra
// package is needed and nothing is ever required from the project's node_modules.
const B64 = new Map([...'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'].map((c, i) => [c, i]));
function decodeMappings(mappings) {
  const lines = [];
  let srcIdx = 0, origLine = 0, origCol = 0;
  for (const lineText of String(mappings).split(';')) {
    const segs = [];
    let genCol = 0;
    for (const segText of lineText.split(',')) {
      if (!segText) continue;
      const nums = [];
      let value = 0, shift = 0;
      for (const ch of segText) {
        const digit = B64.get(ch);
        if (digit === undefined) { nums.length = 0; break; }
        value += (digit & 31) * 2 ** shift;
        if (digit & 32) { shift += 5; continue; }
        nums.push(value % 2 ? -Math.floor(value / 2) : Math.floor(value / 2));
        value = 0; shift = 0;
      }
      if (!nums.length) continue;
      genCol += nums[0];
      if (nums.length >= 4) {
        srcIdx += nums[1]; origLine += nums[2]; origCol += nums[3];
        if (srcIdx === 0) segs.push([genCol, origLine]);
      }
    }
    lines.push(segs);
  }
  return lines;
}
function originalLine(decoded, genLine, genCol) {
  const segs = decoded[genLine];
  if (!segs || !segs.length) return 0;
  let best = null;
  for (const seg of segs) { if (seg[0] <= genCol) best = seg; else break; }
  return (best ?? segs[0])[1] + 1;
}
function mapFor(scriptId, url) {
  const raw = scripts.get(scriptId)?.sourceMapURL || '';
  try {
    if (raw.startsWith('data:')) {
      return decodeMappings(JSON.parse(Buffer.from(raw.split(',')[1], 'base64').toString('utf8')).mappings);
    }
    const worker = globalThis.__vitest_worker__;
    const id = fileURLToPath(url.split('?')[0]);
    const found = worker?.evaluatedModules?.getModuleSourceMapById?.(id);
    const body = found?.map ?? found;
    if (body && typeof body.mappings === 'string') return decodeMappings(body.mappings);
    if (body && typeof body._encoded === 'string') return decodeMappings(body._encoded);
  } catch { /* fall through: no map, V8 lines are used as they are */ }
  return null;
}

const unmappedFiles = new Set(); // transformed modules whose lines could not be mapped back to source
const scriptInfo = new Map(); // scriptId -> {source, lineStarts, decoded, wrap}
function lineStartsOf(text) {
  const starts = [0];
  for (let i = 0; i < text.length; i++) if (text.charCodeAt(i) === 10) starts.push(i + 1);
  return starts;
}

// Fast path: the transformed code, its wrapper length and its source map are in Vitest's own module records,
// so no round trip to the inspector is needed. V8 offsets include the wrapper, which is stood in by spaces.
function infoFromVitest(url) {
  try {
    const worker = globalThis.__vitest_worker__;
    const id = fileURLToPath(url.split('?')[0]);
    const code = worker?.evaluatedModules?.idToModuleMap?.get(id)?.meta?.code;
    const wrap = worker?.moduleExecutionInfo?.get(id)?.startOffset;
    if (typeof code !== 'string' || !Number.isInteger(wrap) || wrap < 0) return null;
    const source = ' '.repeat(wrap) + code;
    return { source, lineStarts: lineStartsOf(source), decoded: mapFor('', url), wrap };
  } catch {
    return null;
  }
}

async function infoFor(scriptId, url) {
  if (scriptInfo.has(scriptId)) return scriptInfo.get(scriptId);
  let info = infoFromVitest(url);
  if (!info) {
    await enableDebugger();
    const { scriptSource } = await post('Debugger.getScriptSource', { scriptId });
    const startColumn = scripts.get(scriptId)?.startColumn ?? 0;
    info = { source: scriptSource, lineStarts: lineStartsOf(scriptSource), decoded: mapFor(scriptId, url), wrap: startColumn < 0 ? -startColumn : 0 };
  }
  scriptInfo.set(scriptId, info);
  return info;
}

// A line is covered iff the innermost V8 range at its first non-blank character has count > 0.
function coveredLines(functions, info) {
  const ranges = [];
  for (const fn of functions) for (const r of fn.ranges) ranges.push(r);
  if (!ranges.some((r) => r.count > 0)) return [];
  const order = ranges.map((r, i) => [r, i]).sort((a, b) =>
    a[0].startOffset - b[0].startOffset || b[0].endOffset - a[0].endOffset || a[1] - b[1]);
  const stack = [];
  let next = 0;
  const lines = new Set();
  const src = info.source;
  for (let i = 0; i < info.lineStarts.length; i++) {
    const start = info.lineStarts[i];
    let off = start + (i === 0 ? info.wrap : 0); // line 1 starts with the module wrapper, skip it
    while (off < src.length && (src[off] === ' ' || src[off] === '\t')) off++;
    if (off >= src.length || src[off] === '\n' || src[off] === '\r') continue;
    while (next < order.length && order[next][0].startOffset <= off) stack.push(order[next++][0]);
    let top = null;
    for (let k = stack.length - 1; k >= 0; k--) {
      if (stack[k].endOffset > off) { top = stack[k]; break; }
    }
    if (!top || top.count <= 0) continue;
    const column = off - start - (i === 0 ? info.wrap : 0);
    const line = info.decoded ? originalLine(info.decoded, i, column) : i + 1;
    if (line > 0) lines.add(line);
  }
  addMidLineFunctions(functions, info, lines);
  return [...lines].sort((a, b) => a - b);
}

// A function that starts after the first non-blank character of its line (`const f = x => x + 1;`) is invisible
// to the first-character rule above, so its starting line counts when the function ran in this test.
function lineIndexOf(starts, off) {
  let lo = 0;
  let hi = starts.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (starts[mid] <= off) lo = mid; else hi = mid - 1;
  }
  return lo;
}

// Vite's SSR transform appends one getter thunk per export (`() => { try { return add } catch {} }`) to the
// module's first lines; those are not user code and run whenever a test reads the export.
const EXPORT_GETTER = /^\(\) => \{ try \{ return [\w$.]+ \} catch \{\} \}/;

function addMidLineFunctions(functions, info, lines) {
  for (const fn of functions) {
    const range = fn.ranges[0];
    if (!range || range.count <= 0) continue;
    const i = lineIndexOf(info.lineStarts, range.startOffset);
    const base = i === 0 ? info.wrap : 0;
    let first = info.lineStarts[i] + base;
    while (first < info.source.length && (info.source[first] === ' ' || info.source[first] === '\t')) first++;
    if (range.startOffset <= first) continue; // the first-character rule already decided this line
    if (EXPORT_GETTER.test(info.source.slice(range.startOffset, range.startOffset + 80))) continue;
    const column = range.startOffset - info.lineStarts[i] - base;
    const line = info.decoded ? originalLine(info.decoded, i, column) : i + 1;
    if (line > 0) lines.add(line);
  }
}

function writeAtomic(name, data) {
  if (!COV_DIR) return;
  const final = path.join(COV_DIR, name);
  const tmp = final + '.tmp';
  const fd = fs.openSync(tmp, fs.constants.O_WRONLY | fs.constants.O_CREAT | fs.constants.O_EXCL | (fs.constants.O_NOFOLLOW || 0), 0o600);
  try {
    fs.writeSync(fd, data);
  } finally {
    fs.closeSync(fd);
  }
  fs.renameSync(tmp, final);
}

// Test ids: `<posix file>::<suite > ... > title>`; duplicates get `#2`, `#3` in declaration order.
const idCache = new WeakMap(); // file task -> Map(task.id -> test id)
function idsFor(file) {
  if (idCache.has(file)) return idCache.get(file);
  const rel = toPosix(path.relative(ROOT, file.filepath));
  const ids = new Map();
  const seen = new Map();
  const stack = [[file, []]];
  const order = [];
  while (stack.length) {
    const [node, trail] = stack.pop();
    const kids = node.tasks || [];
    for (let i = kids.length - 1; i >= 0; i--) {
      const kid = kids[i];
      if (kid.type === 'suite') stack.push([kid, [...trail, kid.name]]);
      else if (kid.type === 'test') stack.push([kid, [...trail, kid.name]]);
    }
    if (node.type === 'test') order.push([node, trail]);
  }
  for (const [test, trail] of order) {
    const base = `${rel}::${trail.join(' > ')}`;
    const n = (seen.get(base) || 0) + 1;
    seen.set(base, n);
    ids.set(test.id, n === 1 ? base : `${base}#${n}`);
  }
  idCache.set(file, ids);
  return ids;
}

const records = new Map(); // task.id -> record
let currentFile = null;
let started = 0;

beforeAll(async ({}, suite) => {
  currentFile = suite?.file ?? suite;
  if (!COV_DIR) return;
  await post('Profiler.enable');
  await post('Profiler.startPreciseCoverage', { callCount: true, detailed: true });
  await post('Profiler.takePreciseCoverage'); // discard import-time baseline
});

beforeEach(() => {
  started = performance.now();
});

afterEach(async (ctx) => {
  if (!COV_DIR) return;
  const duration = (performance.now() - started) / 1000;
  const taken = await post('Profiler.takePreciseCoverage');
  const lines = Object.create(null);
  let total = 0;
  for (const entry of taken.result) {
    const rel = relativeSource(entry.url);
    if (!rel) continue;
    const info = await infoFor(entry.scriptId, entry.url);
    const covered = coveredLines(entry.functions, info);
    if (!covered.length) continue;
    if (!info.decoded && info.wrap > 0) unmappedFiles.add(rel);
    const bounded = covered.slice(0, Math.max(0, MAX_LINES_PER_TEST - total));
    total += bounded.length;
    lines[rel] = [...new Set([...(lines[rel] || []), ...bounded])].sort((a, b) => a - b);
  }
  const file = ctx.task.file;
  const state = ctx.task.result?.state;
  const status = state === 'fail' ? 'fail' : ctx.task.mode === 'skip' || state === 'skip' ? 'skip' : ctx.task.mode === 'todo' || state === 'todo' ? 'todo' : 'pass';
  records.set(ctx.task.id, { test_id: idsFor(file).get(ctx.task.id), status, duration, lines });
});

afterAll(async () => {
  if (!COV_DIR || !currentFile) return;
  const out = [];
  const ids = idsFor(currentFile);
  const stack = [currentFile];
  while (stack.length) {
    const node = stack.pop();
    for (const kid of [...(node.tasks || [])].reverse()) {
      if (kid.type === 'suite') stack.push(kid);
    }
    for (const kid of node.tasks || []) {
      if (kid.type !== 'test') continue;
      const rec = records.get(kid.id);
      if (rec) out.push(rec);
      else {
        const status = kid.mode === 'todo' ? 'todo' : 'skip';
        out.push({ test_id: ids.get(kid.id), status, duration: 0, lines: {} });
      }
    }
  }
  try { await post('Profiler.stopPreciseCoverage'); } catch { /* ignore */ }
  writeAtomic(`${process.pid}-${crypto.randomBytes(6).toString('hex')}.json`, JSON.stringify({ version: 1, unmapped_files: unmappedFiles.size, tests: out }));
});
