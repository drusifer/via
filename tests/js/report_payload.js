/** Payload fixtures shaped like the Python builder's output; shared by the jsdom unit tests and the Playwright spec. */
export const PY = 'tests/test_app.py::';
export const JS = 'tests/js/m.test.js::';

export function row(id, lang, over = {}) {
  return {
    test_id: id, file: id.split('::')[0], status: 'pass', dur: 0.2, asserts: lang === 'python' ? 2 : null,
    smells: [], smell_detail: '', shared_fixture: null, mocks_only: null, flag: 'ok', lang, failed: false, skipped: false,
    ...over,
  };
}

/** One projected selection: every listed test measured with one covered symbol, a breadth histogram and a scatter. */
export function selection(key, indices, targets, over = {}) {
  return {
    comparison: key, availability: 'measured', targets, measured_targets: targets, covered_targets: targets,
    covered: targets.length, eligible: targets.length, measured: targets.length, percentage: 100,
    scopes: [{ runner: 'all', roots: ['.'], status: 'measured', threshold: 0.5 }],
    totals: { tests: indices.length, duration: 1, measured_tests: indices.length, flagged: 0 },
    tests: indices.map(index => ({ index, covered: 1, coverage_status: 'measured', flag: 'ok' })),
    scatter: indices.map(index => ({ index, flag: index === 1 ? 'slow-low' : 'ok', covered: 1, duration: 0.2 })),
    breadth: Array.from({ length: 20 }, (_, i) => i === 19 ? [indices.length, 0.2, 1] : [0, 0, 0]), files: [],
    ...over,
  };
}

export function testRows() {
  return [
    row(PY + 'test_slow', 'python', { flag: 'slow-low', dur: 0.9, asserts: 1, smells: ['no-asserts'] }),
    row(PY + 'test_ok', 'python', { dur: 0.01 }),
    row(JS + 'fast add', 'javascript', { dur: 0.01 }),
    row(JS + 'fails sub', 'javascript', { status: 'fail', failed: true, flag: 'failed' }),
    row(JS + 'skipped', 'javascript', { status: 'skip', skipped: true, flag: 'skipped', dur: 0 }),
    row(JS + 'slow add', 'javascript', { dur: 0.3, flag: 'slow-low' }),
  ];
}

const RUNNER_OF = index => (index < 2 ? 'pytest' : 'vitest');
const LANGUAGE_OF = index => (index < 2 ? 'python' : 'javascript');
const TARGET_OF = { 1: 0, 2: 1 }; // the two measured tests and the symbol each covers

/** A selection for every runner and language, as the Python builder emits, so any filter click has a view. */
function everySelection() {
  const selections = {};
  for (const runner of ['all', 'pytest', 'vitest']) {
    for (const language of ['all', 'python', 'javascript']) {
      const indices = [1, 2].filter(i => (runner === 'all' || RUNNER_OF(i) === runner)
        && (language === 'all' || LANGUAGE_OF(i) === language));
      selections[`symbols|${runner}|${language}|captured`] = selection(`${runner}-${language}`, indices,
        indices.map(i => TARGET_OF[i]), { scopes: [{ runner, roots: ['.'], status: 'measured', threshold: runner === 'vitest' ? 0.1 : 0.5 }] });
    }
  }
  return selections;
}

/**
 * A complete report payload: six tests (two pytest, four vitest), two symbol targets, and the projection the
 * report renders. `over` is merged into the payload; `over.projection` into the projection model.
 */
export function projectedPayload(over = {}) {
  const tests = testRows();
  tests.forEach((test, i) => { test.runner = RUNNER_OF(i); });
  const model = {
    version: 1, languages: ['python', 'javascript'], runners: ['pytest', 'vitest'],
    low_coverage: { symbols: 15, per_second: 25 },
    sources: [{ id: 'captured', label: 'Collector scopes' }],
    targets: {
      symbols: [
        { key: 'a', label: 'alpha', path: 'app.py', tests: [1] },
        { key: 'b', label: 'add <img>', path: 'src/m.js', tests: [2] },
      ],
    },
    selections: {
      ...everySelection(),
      'symbols|all|all|captured': selection('all', [1, 2], [0, 1], {
        tests: [{ index: 1, covered: 1, coverage_status: 'measured', flag: 'ok' },
          { index: 2, covered: 1, coverage_status: 'measured', flag: 'ok' },
          { index: 0, covered: null, coverage_status: 'not-collected' }],
      }),
      'symbols|vitest|all|captured': selection('vitest', [2], [1], {
        scopes: [{ runner: 'vitest', roots: ['src'], status: 'measured', threshold: 0.1 }],
      }),
    },
    ...over.projection,
  };
  const { projection, ...payload } = over;
  return { generated_at: '2026-12-16 10:00 UTC', tests, coverage: {}, coverage_projection: model, ...payload };
}
