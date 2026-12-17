/** Payload fixtures shaped like the Python builder's output; shared by the jsdom unit tests and the Playwright spec. */
export const PY = 'tests/test_app.py::';
export const JS = 'tests/js/m.test.js::';

export function kpis(over = {}) {
  return {
    total_tests: 2, total_dur: 1.0, slow_threshold: 0.5, slow_count: 0, slow_dur: 0.0, slow_pct_time: 0.0,
    slow_zero_count: 0, slow_zero_dur: 0, slow_low_count: 0, slow_low_dur: 0, slow_overlap_count: 0,
    slow_overlap_dur: 0, slow_0uniq_count: 0, slow_0uniq_dur: 0, mocks_only_count: 0, smelly_flag_count: 0,
    flagged_count: 0, failed_count: 0, skipped_count: 0, smelly_count: 0, smell_counts: {}, ...over,
  };
}

export function row(id, lang, over = {}) {
  return {
    test_id: id, file: id.split('::')[0], status: 'pass', dur: 0.2, cov: 3, imp: null, uniq: 1, sps: 15, asserts: lang === 'python' ? 2 : null,
    smells: [], smell_detail: '', shared_fixture: null, mocks: null, mocks_only: null, overlap_pct: 0, subsumed: false,
    peer: null, flag: 'ok', lang, failed: false, skipped: false, ...over,
  };
}

const JS_NOTE = { symbols: ['function', 'class'], not_symbols: ['callbacks', 'nested functions'], understated: true };

export function entries(over = {}) {
  return [
    {
      id: 'python', name: 'Python', label: 'Python (pytest)', tests: 2, ran: true, status: 'ran', reason: null, detail: null,
      fix: null, tool_version: 'pytest 8.3.1, coverage 7.6.0, python 3.13.5', slow_threshold: 0.5, last_run: '2026-12-01T00:00:00',
      include: null, source_scope: 'via, app', assertion_note: null, safety_net_note: null, ...(over.python || {}),
    },
    {
      id: 'javascript', name: 'JavaScript', label: 'JavaScript (vitest)', tests: 4, ran: true, status: 'ran', reason: null, detail: null,
      fix: null, tool_version: 'vitest 4.0.1, node v22.1.0', slow_threshold: 0.1, last_run: '2026-12-01T00:00:00',
      include: '**/*.test.js', source_scope: 'src', assertion_note: 'assertion analysis: not available for JS',
      safety_net_note: JS_NOTE, ...(over.javascript || {}),
    },
  ];
}

export function mixed(over = {}) {
  const tests = [
    row(PY + 'test_slow', 'python', { flag: 'slow-low', dur: 0.9, asserts: 1, smells: ['no-asserts'] }),
    row(PY + 'test_ok', 'python', { dur: 0.01 }),
    row(JS + 'fast add', 'javascript', { dur: 0.01 }),
    row(JS + 'fails sub', 'javascript', { status: 'fail', failed: true, flag: 'failed' }),
    row(JS + 'skipped', 'javascript', { status: 'skip', skipped: true, flag: 'skipped', dur: 0, cov: 0, uniq: 0, sps: null }),
    row(JS + 'slow add', 'javascript', { dur: 0.3, flag: 'slow-low', peer: JS + 'fast add', overlap_pct: 100, subsumed: true }),
  ];
  return {
    generated_at: '2026-12-16 10:00 UTC', overlap_mode: 'branches', overlap_modes: { python: 'branches', javascript: 'symbols' },
    kpis: kpis({ total_tests: 5, total_dur: 1.5, flagged_count: 3 }), // 6 rows: the skipped JS test is outside the total (All filter = total + 1)
    kpis_by_lang: {
      python: kpis({ flagged_count: 1, smelly_count: 1, smelly_flag_count: 0 }),
      javascript: kpis({ total_tests: 3, slow_threshold: 0.1, slow_count: 1, slow_dur: 0.3, flagged_count: 2, failed_count: 1, skipped_count: 1 }),
    },
    coverage: {
      cov_pct: 91.2, stmts: 100, miss_stmts: 9, branches: 10, miss_branches: 1, total_symbols: 5, covered_symbols: 4, uncovered_symbols: 1,
      low_modules: [{ file: 'via/low.py', cover_pct: 50, stmts: 10, miss_stmts: 5, branches: 2, miss_branches: 1 }],
      uncovered_top: [{ symbol: 'via/x.py:lonely', type: 'function', loc: 12 }], has_previous: false, newly_uncovered: [], comparison: null,
    },
    coverage_by_lang: {
      python: {
        kind: 'module', cov_pct: 91.2, stmts: 100, miss_stmts: 9, branches: 10, miss_branches: 1, total_symbols: 5, covered_symbols: 4,
        uncovered_symbols: 1, low_modules: [{ file: 'via/low.py', cover_pct: 50, stmts: 10, miss_stmts: 5, branches: 2, miss_branches: 1 }],
        uncovered_top: [{ symbol: 'via/x.py:lonely', type: 'function', loc: 12 }],
      },
      javascript: {
        kind: 'symbol', cov_pct: 66.7, stmts: null, miss_stmts: null, branches: null, miss_branches: null, total_symbols: 3, covered_symbols: 2,
        uncovered_symbols: 1, low_modules: [], uncovered_top: [{ symbol: 'src/m.js:sub', type: 'function', loc: 3 }],
      },
    },
    tests,
    files: [
      { file: 'tests/test_app.py', tests: 2, dur: 0.91, cov_sum: 6, unique_sum: 2, zero_cov: 0, slow_low: 1, avg_cov: 3, lang: 'python' },
      { file: 'tests/js/m.test.js', tests: 3, dur: 0.5, cov_sum: 6, unique_sum: 2, zero_cov: 0, slow_low: 1, avg_cov: 2, lang: 'javascript' },
    ],
    symbols: [['app.py:alpha', 'function', [0, 1]], ['src/m.js:add', 'function', [2, 5], 'javascript']],
    lang: 'python', languages: entries(over.languages || {}), source_scope: { python: 'via, app', javascript: 'src' },
    parse_warnings: 0, import_notes: [], ...over.payload,
  };
}

/** JS tests the analyzer resolved (asserts counts); `fails sub` stays unresolved (null) to prove the row-level hint is independent. */
export function analyzedJs() {
  const p = mixed();
  const counts = { 'fast add': 2, 'slow add': 1 };
  return { ...p, tests: p.tests.map(t => (t.lang === 'javascript' && counts[t.test_id.split('::')[1]] != null ? { ...t, asserts: counts[t.test_id.split('::')[1]] } : t)) };
}

export function pythonOnly() {
  const p = mixed();
  return {
    ...p, tests: p.tests.filter(t => t.lang === 'python'), files: p.files.slice(0, 1), languages: [entries().find(e => e.id === 'python')],
    kpis: kpis(), kpis_by_lang: { python: kpis() }, coverage_by_lang: { python: p.coverage_by_lang.python },
    symbols: [p.symbols[0]], source_scope: { python: 'via, app' }, overlap_modes: { python: 'branches' },
  };
}

