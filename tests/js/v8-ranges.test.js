import { expect, test } from 'vitest';
import { coveredLines, lineStartsOf } from '../../via/data/js/via_v8_ranges.mjs';

test('V8 UTF-16 offsets and nested zero-count ranges survive an executed module', () => {
  const source = '// 🧪\nfunction outer() {\n  call();\n  function nested() {\n    skipped();\n  }\n}\n';
  const starts = lineStartsOf(source);
  const functions = [{ ranges: [{ startOffset: 0, endOffset: source.length, count: 1 }] },
    { ranges: [{ startOffset: starts[3] + 2, endOffset: starts[6], count: 0 }] }];
  expect(starts[1]).toBe(6);
  expect(coveredLines(functions, { source, lineStarts: starts, wrap: 0 })).toEqual([1, 2, 3, 7]);
  expect(coveredLines(functions, { source, lineStarts: starts, wrap: 0 }, line => line + 20))
    .toEqual([20, 21, 22, 26]);
});
