// Shared V8 coverage semantics for the Vitest transform and exact Chromium sources.
export function lineStartsOf(text) {
  const starts = [0];
  for (let i = 0; i < text.length; i++) if (text.charCodeAt(i) === 10) starts.push(i + 1);
  return starts;
}

// A line is covered when the innermost V8 range at its first non-blank character has count > 0.
export function coveredLines(functions, info, mapLine = (line) => line + 1) {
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
    const base = i === 0 ? info.wrap : 0;
    let off = start + base;
    while (off < src.length && (src[off] === ' ' || src[off] === '\t')) off++;
    if (off >= src.length || src[off] === '\n' || src[off] === '\r') continue;
    while (next < order.length && order[next][0].startOffset <= off) stack.push(order[next++][0]);
    while (stack.length && stack[stack.length - 1].endOffset <= off) stack.pop();
    if (!stack.length || stack[stack.length - 1].count <= 0) continue;
    const line = mapLine(i, off - start - base);
    if (line > 0) lines.add(line);
  }
  addMidLineFunctions(functions, info, lines, mapLine);
  return [...lines].sort((a, b) => a - b);
}

function lineIndexOf(starts, off) {
  let lo = 0;
  let hi = starts.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (starts[mid] <= off) lo = mid; else hi = mid - 1;
  }
  return lo;
}

// The Vitest transform appends getter thunks that execute when a test reads an export.
const EXPORT_GETTER = /^\(\) => \{ try \{ return [\w$.]+ \} catch \{\} \}/;

function addMidLineFunctions(functions, info, lines, mapLine) {
  for (const fn of functions) {
    const range = fn.ranges[0];
    if (!range || range.count <= 0) continue;
    const i = lineIndexOf(info.lineStarts, range.startOffset);
    const base = i === 0 ? info.wrap : 0;
    let first = info.lineStarts[i] + base;
    while (first < info.source.length && (info.source[first] === ' ' || info.source[first] === '\t')) first++;
    if (range.startOffset <= first) continue;
    if (EXPORT_GETTER.test(info.source.slice(range.startOffset, range.startOffset + 80))) continue;
    const line = mapLine(i, range.startOffset - info.lineStarts[i] - base);
    if (line > 0) lines.add(line);
  }
}
