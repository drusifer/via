/*
 * Front end of the VIA test-quality report (Sprint 29, Task 4.3).
 *
 * This file is inlined into the generated, self-contained HTML (no network, no
 * CDN) and is also loaded by tests/js/report.test.js under jsdom. It builds the
 * page from the embedded payload with DOM APIs only: text goes through
 * textContent / createTextNode and attributes through setAttribute, so test
 * titles, paths, roots and reasons are never parsed as HTML (Switch C11).
 * `lang` values and the URL hash are checked against an allow-list before use.
 */
(function (root) {
  'use strict';

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const LANGS = ['python', 'javascript'];
  const LANG_BADGE = { python: 'PY', javascript: 'JS' };
  const LANG_NAME = { python: 'Python', javascript: 'JavaScript' };
  const FILTER_LABEL = { all: 'All', python: 'Python', javascript: 'JS' };
  const SLOW_FLAG = { python: '--slow-threshold', javascript: '--slow-threshold-js' };
  const REASON_LABEL = {
    disabled: 'disabled',
    'not-installed': 'tool not installed',
    'not-runnable': 'not runnable',
    'run-failed': 'run failed',
    'no-tests': 'no tests found',
    'not-detected': 'not detected in this run',
    unknown: 'reason unknown',
  };
  const JS_NO_DENOMINATOR = 'stmts/branches: n/a (JS) - V8 provides no executable-line denominator';
  const JS_NO_ASSERTS = 'assertion analysis: not available for JS';
  const JS_OVERLAP_NOTE = 'JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.';
  const OVERLAP_NOTE = 'Overlap is computed within each language only; a Python test and a JS test never overlap.';
  const LIMIT_ROWS = 250;

  const FLAG_META = {
    failed: { label: 'FAILED', cls: 'b-zero', color: '#dc2626', rank: -1 },
    'slow-zero': { label: 'SLOW + 0 COV', cls: 'b-zero', color: '#ef4444', rank: 0 },
    'slow-low': { label: 'SLOW + LOW', cls: 'b-low', color: '#f97316', rank: 1 },
    'slow-overlap': { label: 'SLOW + OVERLAP', cls: 'b-ov', color: '#a855f7', rank: 2 },
    'slow-0uniq': { label: 'SLOW + 0 UNIQ', cls: 'b-red', color: '#eab308', rank: 3 },
    'mocks-only': { label: 'MOCKS ONLY', cls: 'b-low', color: '#f97316', rank: 4 },
    'smelly-assert': { label: 'SMELLY ASSERT', cls: 'b-smell', color: '#ec4899', rank: 5 },
    ok: { label: 'OK', cls: 'b-ok', color: '#3b82f6', rank: 6 },
    skipped: { label: 'SKIPPED', cls: 'b-neutral', color: '#94a3b8', rank: 7 },
  };
  const SMELL_META = {
    tautology: { label: 'TAUTOLOGY', cls: 'b-zero', rank: 0 },
    'swallowed-assert': { label: 'SWALLOWED', cls: 'b-zero', rank: 1 },
    'broad-raises': { label: 'BROAD RAISES', cls: 'b-low', rank: 2 },
    'no-asserts': { label: 'NO ASSERTS', cls: 'b-low', rank: 3 },
    'conditional-only': { label: 'LOOP/IF ONLY', cls: 'b-red', rank: 4 },
    'mock-only-asserts': { label: 'MOCK ASSERTS', cls: 'b-smell', rank: 5 },
    'no-matcher': { label: 'NO MATCHER', cls: 'b-low', rank: 3 },
    'not-throw-only': { label: 'NOT-THROW ONLY', cls: 'b-low', rank: 5 },
  };

  // ---- pure helpers (unit-tested) ------------------------------------------------------------

  /** Own-property lookup: a payload string such as `constructor` must not reach an inherited member. */
  const own = (table, key) => (table && typeof key === 'string' && Object.hasOwn(table, key) ? table[key] : undefined);

  /** A language id from the payload, or 'python' when it is not on the allow-list. */
  const safeLang = v => (LANGS.indexOf(v) >= 0 ? v : 'python');

  /** `#lang=<all|python|javascript>` and nothing else; a language that is not in this report falls back to All. */
  function parseHash(hash, available) {
    const m = /^#lang=(all|python|javascript)$/.exec(typeof hash === 'string' ? hash : '');
    if (!m) return 'all';
    return m[1] === 'all' || (available || []).indexOf(m[1]) >= 0 ? m[1] : 'all';
  }

  const hashFor = lang => (lang === 'all' ? '' : '#lang=' + safeLang(lang));

  const reasonText = entry => (entry && (entry.detail || REASON_LABEL[entry.reason])) || REASON_LABEL.unknown;

  /** The three banner forms of ADR-29-5; null for a language that ran. */
  function bannerText(entry) {
    if (!entry || entry.ran) return null;
    const base = `${entry.name || LANG_NAME[entry.id] || 'Language'}: not run (${reasonText(entry)})`;
    if (entry.status === 'no-data') return `${base} - no data`;
    if (entry.status === 'stale' && entry.last_run) return `${base} - showing results from ${entry.last_run}`;
    return base;
  }

  /** The empty-state copy for a language with no tests, or null when it has tests. */
  function languageEmptyText(entry) {
    if (!entry || entry.tests > 0) return null;
    const name = entry.name || LANG_NAME[entry.id] || 'Language';
    if (!entry.ran) {
      return `No ${name} results: ${name} was not run (${reasonText(entry)}). Fix: ${entry.fix || 'via coverage run'}.`;
    }
    const include = entry.include ? ` (include: ${entry.include})` : '';
    return `No ${name} tests were found. ${name} ran and discovered 0 tests${include}.`;
  }

  const noMatchText = total => `No tests match the current filters. Clear filters to see all ${total} tests.`;

  /** The default Flagged view with nothing flagged: describes the state instead of offering a filter to clear. */
  const noFlaggedText = (label, n) => {
    const scope = label ? `${label} tests` : 'tests';
    const all = n === 1 ? `the 1 ${label ? `${label} test` : 'test'}` : `all ${n} ${scope}`;
    return `No ${scope} flagged. Select All Tests to see ${all}.`;
  };

  const scopeLine = text => `Source scope: ${text || 'not recorded'}`;

  const num = (v, d) => (Number.isFinite(Number(v)) && v !== null ? Number(v).toFixed(d) : '—');
  const signed = (n, unit) => `${n > 0 ? '+' : ''}${n}${unit || ''}`;
  /** The one flagged rule (server: `_counts_as_flagged`): a failed test or any quality flag, never a skipped test. */
  const resultOnly = t => t && ['not-collected', 'unavailable'].includes(t.coverage_status);
  const isFlagged = t => t.runner !== 'playwright' && !resultOnly(t) && !t.skipped
    && (Boolean(t.failed) || (t.flag !== 'ok' && t.flag !== 'skipped'));
  const RUNNER_LABELS = { all: 'All runners', pytest: 'pytest', vitest: 'Vitest', playwright: 'Playwright' };
  const PLAYWRIGHT_REASONS = {
    'tool-unavailable': 'Local Playwright or Node is unavailable',
    'browser-unavailable': 'The configured browser is unavailable',
    'server-setup': 'The Playwright web server could not start',
    'run-timeout': 'The Playwright run timed out',
    'unsupported-platform': 'Playwright coverage collection requires Linux with procfs',
    'ambiguous-repeat': 'Repeated cases need authoritative repeat indices',
  };
  const REQUIREMENT_STATUS = {
    'missing-test': ['Missing test', 'b-neutral'],
    'not-run': ['Not run', 'b-neutral'],
    failed: ['Failed', 'b-zero'],
    verified: ['Verified', 'b-ok'],
  };

  function browserOutcome(t) {
    if (t.final_status === 'interrupted') return 'Interrupted';
    if (t.outcome === 'flaky') return 'Flaky';
    if (t.outcome === 'skipped') return 'Skipped';
    if (t.outcome === 'expected') return t.expected_status === 'failed' ? 'Expected failure' : 'Passed';
    if (t.final_status === 'timedOut') return 'Timed out';
    if (t.final_status === 'passed') return 'Unexpected pass';
    return 'Failed';
  }
  /** Languages whose skipped tests are left out of the totals (the server's `_STATUS_AWARE`). */
  const SKIPPED_NOT_COUNTED = ['javascript'];

  function langOfId(id, known) {
    if (known && known.has(id)) return known.get(id);
    return /\.[cm]?[jt]sx?::/.test(String(id)) ? 'javascript' : 'python';
  }

  const spectrumLang = value => value === undefined ? 'python' : LANGS.includes(value) ? value : null;
  const spectrumIdOrder = (left, right) => left.testId < right.testId ? -1 : left.testId > right.testId ? 1 : 0;

  /** Rank available captured breadth once; local fractions are not a test-type or quality score. */
  function buildCoverageSpectrum(data) {
    const tests = Array.isArray(data.tests) ? data.tests : [];
    const manifest = Array.isArray(data.languages) ? data.languages : [{ id: 'python', ran: true, status: 'ran' }];
    const statuses = new Map(manifest.filter(entry => entry && LANGS.includes(entry.id)).map(entry => [entry.id, entry]));
    const pools = new Map(LANGS.map(lang => {
      const entry = statuses.get(lang);
      return [lang, {
        lang, measured: Boolean(entry && entry.ran === true && (entry.status == null || entry.status === 'ran')),
        totalTests: 0, eligible: 0, symbols: new Map(), files: new Set(), instrumentation: new Set(),
        ranked: [], unknown: [], reasonCounts: new Map(),
      }];
    }));
    const records = tests.map(test => ({
      test, lang: test && typeof test === 'object' && !resultOnly(test) ? spectrumLang(test.lang) : null,
      covered: 0, files: new Set(), bookkeeping: false,
    }));
    for (const row of Array.isArray(data.symbols) ? data.symbols : []) {
      if (!Array.isArray(row) || typeof row[0] !== 'string' || !['function', 'class', 'method'].includes(row[1]) || !Array.isArray(row[2])) continue;
      const colon = row[0].indexOf(':');
      const pool = pools.get(spectrumLang(row[3]));
      if (!pool || colon < 1 || colon === row[0].length - 1) continue;
      const file = row[0].slice(0, colon).replace(/\\/g, '/').replace(/^\.\//, '');
      const key = file + ':' + row[0].slice(colon + 1);
      const bookkeeping = pool.lang === 'python' && file === 'via/pytest_plugin.py';
      if (bookkeeping) pool.instrumentation.add(key);
      else if (!pool.symbols.has(key)) { pool.symbols.set(key, new Set()); pool.files.add(file); }
      const links = bookkeeping ? new Set() : pool.symbols.get(key);
      for (const index of row[2]) {
        if (!Number.isInteger(index) || index < 0 || index >= records.length) continue;
        const record = records[index];
        if (record.lang !== pool.lang || links.has(index)) continue;
        links.add(index);
        if (bookkeeping) record.bookkeeping = true;
        else { record.covered += 1; record.files.add(file); }
      }
    }
    for (const record of records) {
      const pool = pools.get(record.lang);
      if (!pool) continue;
      const test = record.test;
      pool.totalTests += 1;
      const duration = typeof test.dur === 'number' && Number.isFinite(test.dur) && test.dur >= 0 ? test.dur : null;
      const named = typeof test.test_id === 'string' && test.test_id.length > 0;
      const pass = named && test.status === 'pass' && !test.failed && !test.skipped && test.flag !== 'failed' && test.flag !== 'skipped';
      if (pool.measured && pass) pool.eligible += 1;
      const reason = !pool.measured ? 'not-current'
        : !named ? 'identifier' : test.skipped || test.status === 'skip' || test.flag === 'skipped' ? 'skipped'
          : test.failed || test.status === 'fail' || test.flag === 'failed' ? 'failed'
            : !pass ? 'outcome'
              : !record.covered ? record.bookkeeping ? 'bookkeeping-only' : 'no-links' : null;
      const entry = { testId: named ? test.test_id : '(invalid test identifier)', duration };
      if (reason) {
        pool.reasonCounts.set(reason, (pool.reasonCounts.get(reason) || 0) + 1);
        pool.unknown.push({ ...entry, reason });
        continue;
      }
      const symbolFraction = record.covered / pool.symbols.size;
      const fileFraction = record.files.size / pool.files.size;
      pool.ranked.push({
        ...entry, symbols: record.covered, files: record.files.size,
        symbolFraction, fileFraction, score: 100 * Math.sqrt(symbolFraction * fileFraction),
      });
    }
    return [...pools.values()].map(pool => {
      pool.ranked.sort((left, right) => left.score - right.score || spectrumIdOrder(left, right));
      pool.unknown.sort(spectrumIdOrder);
      const representative = new Map();
      for (const entry of pool.unknown) if (!representative.has(entry.reason)) representative.set(entry.reason, entry);
      const examples = [...representative.values()].slice(0, 5);
      const ids = new Set(examples.map(entry => entry.testId));
      const exampleFiles = new Set(examples.map(entry => entry.testId.split('::')[0]));
      const files = new Map();
      for (const entry of pool.unknown) {
        const file = entry.testId.split('::')[0];
        const group = files.get(file) || { count: 0, entry };
        group.count += 1;
        files.set(file, group);
      }
      const diverse = [...files.values()].sort((left, right) => right.count - left.count || spectrumIdOrder(left.entry, right.entry));
      for (const group of diverse) {
        if (examples.length >= 5) break;
        const file = group.entry.testId.split('::')[0];
        if (!exampleFiles.has(file) && !ids.has(group.entry.testId)) {
          examples.push(group.entry); ids.add(group.entry.testId); exampleFiles.add(file);
        }
      }
      for (const entry of pool.unknown) {
        if (examples.length >= 5) break;
        if (!ids.has(entry.testId)) { examples.push(entry); ids.add(entry.testId); }
      }
      return {
        lang: pool.lang, measured: pool.measured, eligible: pool.eligible, totalTests: pool.totalTests,
        productionSymbols: pool.symbols.size, productionFiles: pool.files.size, excludedInstrumentation: pool.instrumentation.size,
        ranked: pool.ranked, bins: buildCoverageHistogram(pool.ranked),
        unclassified: { count: pool.unknown.length, reasons: Object.fromEntries(pool.reasonCounts), samples: examples },
      };
    });
  }

  /** Fixed five-point bands retain full rank membership and distinguish absent from zero duration. */
  function buildCoverageHistogram(ranked) {
    const bins = Array.from({ length: 20 }, (_, index) => ({
      index, lower: index * 5, upper: (index + 1) * 5, count: 0,
      duration: 0, knownDurations: 0, missingDurations: 0, firstRank: null,
    }));
    ranked.forEach((test, rank) => {
      if (!test || !Number.isFinite(test.score) || test.score < 0 || test.score > 100) return;
      const bin = bins[Math.min(19, Math.floor(test.score / 5))];
      bin.count += 1;
      if (bin.firstRank == null) bin.firstRank = rank;
      if (typeof test.duration !== 'number' || !Number.isFinite(test.duration) || test.duration < 0) {
        bin.missingDurations += 1;
      } else {
        bin.knownDurations += 1;
        if (bin.duration != null) {
          const sum = bin.duration + test.duration;
          bin.duration = Number.isFinite(sum) ? sum : null;
        }
      }
    });
    return bins;
  }

  // ---- DOM construction ----------------------------------------------------------------------

  function builders(doc) {
    const kids = (node, children) => {
      for (const c of children) {
        if (c == null || c === false) continue;
        if (Array.isArray(c)) kids(node, c);
        else node.appendChild(typeof c === 'object' ? c : doc.createTextNode(String(c)));
      }
      return node;
    };
    const el = (tag, attrs, ...children) => {
      const node = doc.createElement(tag);
      for (const [k, v] of Object.entries(attrs || {})) {
        if (v == null || v === false) continue;
        if (k === 'text') node.textContent = String(v);
        else node.setAttribute(k, v === true ? '' : String(v));
      }
      return kids(node, children);
    };
    const svg = (tag, attrs, ...children) => {
      const node = doc.createElementNS(SVG_NS, tag);
      for (const [k, v] of Object.entries(attrs || {})) {
        if (v != null) node.setAttribute(k, String(v));
      }
      return kids(node, children);
    };
    const badge = (text, cls, extra) => el('span', { class: `badge ${cls}`, ...extra }, text);
    return { el, svg, badge };
  }

  // ---- the report ----------------------------------------------------------------------------

  function initProjectedReport(DATA, doc, win, opts) {
    const { el, svg, badge } = builders(doc);
    const $ = id => doc.getElementById(id);
    const model = DATA.coverage_projection;
    const tests = (DATA.tests || []).map((test, i) => {
      const normalized = model.cases?.[i];
      return normalized ? { ...test, runner: normalized[0], outcome_label: normalized[1] } : test;
    });
    const targets = model.targets;
    const table = $('tests-tbody');
    const facets = model.facets || {};
    const kindNames = { symbols: 'Symbols', elements: 'DOM elements', requirements: 'Requirements' };
    const kind = $('coverage-kind');
    const runner = $('runner-filter');
    const source = $('coverage-source');
    const legacyRecorded = el('section', { id: 'legacy-recorded-values', 'aria-label': 'Recorded legacy values', hidden: true });
    const caseLabel = test => test.title || test.test_id;
    const text = (id, value) => { $(id).textContent = value; };
    const option = (id, label) => el('option', { value: id, text: label });
    const cells = (values, attributes = {}) => el('tr', attributes,
      ...values.map(value => typeof value === 'object' && value !== null
        ? el('td', {}, value) : el('td', { text: value ?? '—' })));
    const historicalName = id => {
      try {
        const pair = JSON.parse(id);
        if (Array.isArray(pair) && typeof pair[1] === 'string') return pair[1];
      } catch { /* A prior point may use a plain test ID. */ }
      return id;
    };
    const state = { kind: 'symbols', runner: 'all', lang: 'all', source: 'captured', mode: 'coverage',
      q: '', flag: 'all', maxRows: 80, baseline: null, graph: 'after', sort: 'dur', reverse: true,
      target: null, targetCase: null };
    const scopes = () => state.kind === 'symbols' ? model.sources : facets[state.kind] || [];
    const selections = model.selections;
    const decoded = new Map();
    const runs = (DATA.coverage?.history?.runs || []).slice(0, -1);
    const pinned = DATA.coverage?.baseline?.snapshot;
    const current = () => {
      const choice = [state.kind, state.runner, state.kind === 'symbols' ? state.lang : 'all', state.source].join('|');
      let view = own(selections, choice);
      if (view && model.test_columns) {
        if (!decoded.has(choice)) {
          const metrics = model.test_metrics[view.test_metrics].map(row =>
            Object.fromEntries(model.test_columns.map((column, i) => [column, row[i]])));
          const scatter = metrics.filter(row => row.covered != null && Number.isFinite(tests[row.index].dur))
            .map(row => ({ index: row.index, duration: tests[row.index].dur, covered: row.covered, flag: row.flag }));
          decoded.set(choice, { ...view, tests: metrics, scatter });
        }
        view = decoded.get(choice);
      }
      return { choice, view };
    };

    function readHash() {
      const params = new win.URLSearchParams(win.location.hash.slice(1));
      state.target = null;
      state.targetCase = null;
      const requested = params.get('target');
      state.kind = requested === 'symbols' || own(facets, requested) ? requested : 'symbols';
      state.runner = model.runners.includes(params.get('runner')) ? params.get('runner') : 'all';
      state.lang = model.languages.includes(params.get('lang')) ? params.get('lang') : 'all';
      state.source = scopes().some(item => item.id === params.get('source')) ? params.get('source') : scopes()[0]?.id;
    }

    function writeSelection() {
      const params = new win.URLSearchParams();
      if (state.kind !== 'symbols') params.set('target', state.kind);
      if (state.runner !== 'all') params.set('runner', state.runner);
      if (state.lang !== 'all') params.set('lang', state.lang);
      if (state.source !== scopes()[0]?.id) params.set('source', state.source);
      const hash = params.toString();
      try {
        win.history.replaceState(null, '', win.location.pathname + win.location.search + (hash ? `#${hash}` : ''));
      } catch {
        try { win.location.hash = hash; } catch { /* Selection remains usable without history access. */ }
      }
    }

    function selectedText(view) {
      const name = state.kind === 'symbols' ? 'covered' : state.kind === 'elements' ? 'asserted' : 'verified';
      if (view.availability === 'empty') return 'No eligible targets';
      if (view.percentage == null) return `${view.eligible} eligible · ${view.availability === 'stale' ? 'Stale capture' : 'Coverage unavailable'}`;
      const unavailable = view.eligible - view.measured;
      return `${view.covered} of ${view.measured} ${name} (${view.percentage}%)`
        + (unavailable ? ` · ${unavailable} eligible targets unavailable` : '');
    }

    function jump(index) {
      if (!tests[index]) return;
      state.q = tests[index].test_id;
      state.flag = 'all';
      $('search-input').value = state.q;
      renderAudit();
      const row = $(`test-result-${index}`);
      if (row) {
        row.tabIndex = -1;
        row.focus({ preventScroll: true });
        row.scrollIntoView?.({ block: 'center' });
      }
    }

    function testLink(index, title) {
      if (!Number.isInteger(index) || !tests[index]) return el('span', { text: title || 'Test unavailable' });
      const link = el('a', { href: `#test-result-${index}`, text: title || caseLabel(tests[index]) });
      link.addEventListener('click', event => { event.preventDefault(); jump(index); });
      return link;
    }

    function renderTargets(view) {
      const inventory = targets[state.kind] || [];
      const measured = new Set(view.measured_targets);
      const covered = new Set(view.covered_targets);
      const search = $('sym-search').value.trim().toLowerCase();
      const caseMap = new Map(view.tests.map(row => [row.index, row]));
      const mode = $('coverage-target-status').value;
      const observations = (view.evidence || []).filter(item => state.targetCase == null || item.index === state.targetCase);
      const assertedByTest = new Set(observations.map(item => item.target));
      const details = $('coverage-test-lookup');
      details.hidden = state.targetCase == null;
      text('coverage-test-label', state.targetCase == null ? '' : `Targets for ${caseLabel(tests[state.targetCase])}`);
      const matches = view.targets.filter(index => {
        const row = inventory[index];
        if (!row || !`${row.path}:${row.label}`.toLowerCase().includes(search)) return false;
        if (state.targetCase != null) {
          const linked = state.kind === 'symbols' ? row.tests.includes(state.targetCase) : assertedByTest.has(index);
          if (!linked) return false;
        }
        return mode === 'all' || (mode === 'covered' ? covered.has(index) : measured.has(index) && !covered.has(index));
      });
      if (!matches.includes(state.target)) state.target = matches[0];
      text('sym-match-meta', `${matches.length} of ${view.eligible} targets · showing up to 20`);
      $('sym-pills').replaceChildren(...matches.slice(0, 20).map(index => {
        const item = inventory[index];
        const status = covered.has(index) ? 'Covered' : measured.has(index) ? 'Uncovered' : 'Unavailable';
        const b = el('button', { type: 'button', class: 'sym-pill' + (index === state.target ? ' active' : ''),
          title: `${item.path}:${item.label}`, 'aria-pressed': String(index === state.target) }, item.label,
        badge(status, covered.has(index) ? 'b-ok' : 'b-neutral'));
        b.addEventListener('click', () => {
          state.target = index;
          renderTargets(view);
          $('sym-pills').querySelector('[aria-pressed="true"]')?.focus();
        });
        return b;
      }));
      const target = inventory[state.target];
      const headers = $('sym-tests-tbody').closest('table').querySelectorAll('th');
      const headings = state.kind === 'symbols' ? ['Runner', 'Test', 'Seconds', 'Symbols', 'Assertions']
        : ['Evidence', 'Test', 'Source', 'Line', 'Selector'];
      headers.forEach((cell, i) => { cell.textContent = headings[i]; });
      text('sym-summary', target ? `${target.path}${target.line ? ':' + target.line : ''} · ${target.label}` : 'No matching targets');
      const rows = [];
      if (target && state.kind === 'symbols') {
        for (const index of target.tests) {
          if (state.targetCase != null && index !== state.targetCase) continue;
          const observation = caseMap.get(index);
          if (!observation || observation.coverage_status !== 'measured') continue;
          rows.push(cells([tests[index].runner, testLink(index), tests[index].dur, observation.covered, tests[index].asserts]));
        }
      } else if (state.kind !== 'symbols') {
        for (const item of observations) {
          if (item.target !== state.target && item.target != null) continue;
          rows.push(cells([item.status, testLink(item.index, item.title), item.path, item.line, item.selector]));
        }
      }
      $('sym-tests-tbody').replaceChildren(...(rows.length ? rows : [cells(['No qualifying evidence'])]));
    }

    function renderAudit() {
      const { view } = current();
      if (!view) return;
      doc.querySelectorAll('#test-audit-card .chip').forEach(chip => {
        const selected = chip.dataset.filter === state.flag;
        chip.classList.toggle('active', selected);
        chip.setAttribute('aria-pressed', String(selected));
      });
      const query = state.q.toLowerCase();
      const byFlag = flag => view.tests.filter(row => flag === 'flagged' ? !['ok', 'skipped'].includes(row.flag)
        : flag === 'slow-all' ? row.slow : flag === 'smelly' ? tests[row.index].smells?.length : row.flag === flag).length;
      const keys = { 'c-flagged': 'flagged', 'c-smell': 'smelly', 'c-sl': 'slow-low',
        'c-so': 'slow-overlap', 'c-su': 'slow-0uniq', 'c-sa': 'slow-all' };
      Object.entries(keys).forEach(([id, flag]) => text(id, byFlag(flag)));
      text('c-all', view.tests.length);
      const rows = view.tests.filter(row => {
        const test = tests[row.index];
        if (!`${caseLabel(test)} ${test.test_id} ${test.file}`.toLowerCase().includes(query)) return false;
        if (state.flag === 'flagged') return !['ok', 'skipped'].includes(row.flag);
        if (state.flag === 'slow-all') return row.slow;
        if (state.flag === 'smelly') return test.smells?.length;
        return state.flag === 'all' || row.flag === state.flag;
      });
      const metric = own({ cov: 'covered', uniq: 'unique', sps: 'efficiency', overlap_pct: 'overlap' }, state.sort);
      rows.sort((a, b) => {
        const left = metric ? a[metric] : a[state.sort] ?? tests[a.index][state.sort];
        const right = metric ? b[metric] : b[state.sort] ?? tests[b.index][state.sort];
        if (metric && (!Number.isFinite(left) || !Number.isFinite(right))) {
          return Number(!Number.isFinite(left)) - Number(!Number.isFinite(right)) || a.index - b.index;
        }
        const order = typeof left === 'number' && typeof right === 'number' ? left - right
          : String(left ?? '').localeCompare(String(right ?? ''));
        return (state.reverse ? -order : order) || a.index - b.index;
      });
      const shown = rows.slice(0, state.maxRows);
      const observedCases = new Set((view.evidence || []).map(item => item.index));
      table.replaceChildren(...shown.map(row => {
        const test = tests[row.index];
        const flag = own(FLAG_META, row.flag);
        const status = row.coverage_status === 'measured' ? flag?.label || test.outcome_label || test.status
          : test.outcome_label || test.status;
        const name = el('div', {}, el('span', { class: 'mono', text: caseLabel(test) }),
          el('div', { class: 'peer-hint', text: `${test.runner} · ${test.file}`
            + (row.coverage_status && row.coverage_status !== 'measured' ? ` · Coverage ${row.coverage_status}` : '') }),
          row.peer != null ? el('div', {}, 'Faster peer: ', testLink(row.peer)) : null);
        if (row.covered || observedCases.has(row.index)) {
          const link = el('button', { type: 'button', class: 'copy-btn', text: 'Find targets',
            'aria-label': `Find targets for ${caseLabel(test)}` });
          link.addEventListener('click', () => {
            state.targetCase = row.index;
            state.target = null;
            $('coverage-target-status').value = 'all';
            const search = $('sym-search');
            search.value = '';
            renderTargets(view);
            search.focus({ preventScroll: true });
            search.scrollIntoView?.({ block: 'center' });
          });
          name.appendChild(link);
        }
        return cells([badge(status, flag?.cls || 'b-neutral'), test.lang, name, test.dur,
          row.covered, row.unique, row.efficiency, test.asserts,
          row.overlap == null ? '—' : `${row.overlap}%${row.contained ? ' · contained' : ''}`],
        { id: `test-result-${row.index}`, 'data-runner': test.runner, 'data-lang': test.lang });
      }));
      const shownLabel = $('shown-count');
      shownLabel.replaceChildren(doc.createTextNode(`${shown.length} of ${rows.length} matching tests `));
      if (shown.length < rows.length) {
        const more = el('button', { type: 'button', text: 'Show more' });
        more.addEventListener('click', () => { state.maxRows += 80; renderAudit(); });
        shownLabel.appendChild(more);
      }
    }

    function historical(choice, view) {
      if (state.baseline === 'baseline') return pinned;
      if (state.baseline != null) return runs[Number(state.baseline)];
      return [...runs].reverse().find(run => own(run.projection?.selections, choice)?.key === view.key) || runs.at(-1);
    }

    function renderLegacyRecorded(snapshot) {
      legacyRecorded.hidden = !snapshot || Boolean(snapshot.projection);
      if (legacyRecorded.hidden) return;
      const native = Object.entries(snapshot.coverage_by_lang || {}).flatMap(([language, entry]) => {
        if (!Number.isFinite(entry?.cov_pct)) return [];
        const unit = { module: 'statement/branch coverage', symbol: 'covered production symbols' }[entry.kind];
        return unit ? [`${LANG_NAME[language] || language} ${unit}: ${num(entry.cov_pct, 1)}%`] : [];
      });
      if (!native.length && Number.isFinite(snapshot.cov_pct)) {
        native.push(`Recorded coverage: ${num(snapshot.cov_pct, 1)}% (unit not recorded)`);
      }
      if (Number.isFinite(snapshot.total_tests)) native.push(`Recorded tests: ${snapshot.total_tests}`);
      if (Number.isFinite(snapshot.total_dur)) native.push(`Recorded duration: ${num(snapshot.total_dur, 2)}s`);
      const scopes = Object.entries(snapshot.source_scope || {}).map(([language, value]) =>
        `${LANG_NAME[language] || language}: ${value}`).join(' · ');
      legacyRecorded.replaceChildren(el('h3', { text: 'Recorded legacy values' }),
        native.length ? el('ul', {}, ...native.map(value => el('li', { text: value })))
          : el('p', { class: 'meta', text: 'No legacy values were retained.' }),
        el('p', { class: 'note', text: scopes ? `Recorded source scope: ${scopes}` : 'Legacy source scope not recorded.' }));
    }

    function renderComparison(choice, view) {
      const previous = historical(choice, view);
      const before = own(previous?.projection?.selections, choice);
      const compatible = before?.key === view.key;
      const beforeControl = $('history-baseline');
      const selectedIndex = runs.indexOf(previous);
      beforeControl.replaceChildren(...(pinned ? [option('baseline', 'Checked-in baseline')] : []),
        ...runs.map((run, index) => option(String(index), run.recorded_at || `Retained run ${index + 1}`)));
      if (previous) beforeControl.value = previous === pinned ? 'baseline' : String(selectedIndex);
      const hasHistory = Boolean(pinned || runs.length);
      $('history-controls').hidden = !hasHistory;
      beforeControl.parentElement.hidden = !hasHistory;
      text('history-after', `After: ${DATA.generated_at || 'Latest capture'}`);
      text('history-caveat', 'Comparison uses the selected target kind, source scope, runners and metric policy.');
      text('ba-meta', compatible ? 'Comparable scope' : previous
        ? previous.projection ? 'Before unavailable for this selection or measurement policy' : 'Legacy baseline uses different coverage units'
        : 'First capture for this selection');
      renderLegacyRecorded(previous);
      $('before-after-card').style.display = '';
      const fields = [['Coverage (%)', before?.percentage, view.percentage], ['Covered targets', before?.covered, view.covered],
        ['Eligible targets', before?.eligible, view.eligible], ['Tests', before?.totals?.tests, view.totals.tests],
        ['Duration (s)', before?.totals?.duration, view.totals.duration]];
      if (state.kind === 'symbols') fields.push(['Flagged', before?.totals?.flagged, view.totals.flagged]);
      $('ba-metrics-tbody').replaceChildren(...fields.map(([label, oldValue, value]) => cells([
        label, compatible ? oldValue : null, value,
        compatible && Number.isFinite(oldValue) && Number.isFinite(value) ? signed(Number((value - oldValue).toFixed(2)), '') : null,
      ])));
      const trend = [...runs.map(run => ({ date: run.recorded_at, value: own(run.projection?.selections, choice) })),
        { date: DATA.generated_at, value: view }].filter(row => row.value?.key === view.key);
      $('history-trend').hidden = !trend.length;
      text('history-trend-title', 'Duration across comparable captures');
      $('history-trend-data').replaceChildren(...trend.map(row => cells([
        row.date, row.value.totals?.duration, (row.value.scopes || []).map(scope => scope.roots.join(', ')).join(' / '),
      ])));
      const trendChart = svg('svg', { viewBox: '0 0 500 105', width: '100%', height: 105,
        role: 'img', 'aria-label': 'Recorded duration across comparable captures' });
      const maximum = Math.max(1, ...trend.map(row => row.value.totals?.duration || 0));
      const series = trend.map((row, i) => [20 + 460 * i / Math.max(1, trend.length - 1),
        90 - 74 * (row.value.totals?.duration || 0) / maximum]);
      trendChart.appendChild(svg('polyline', { points: series.map(point => point.join(',')).join(' '),
        fill: 'none', stroke: 'currentColor' }));
      series.forEach(([cx, cy]) => trendChart.appendChild(svg('circle', { cx, cy, r: 4, fill: 'currentColor' })));
      $('history-trend-chart').replaceChildren(trendChart);
      $('ba-files-panel').hidden = state.kind !== 'symbols';
      const immediate = own(runs.at(-1)?.projection?.selections, choice);
      const beforeFiles = immediate?.key === view.key && immediate.files;
      const fileDeltas = beforeFiles ? (view.files || []).filter(row => Object.hasOwn(beforeFiles, row.path)).map(row =>
        [row.path, beforeFiles[row.path], row.dur, Number((row.dur - beforeFiles[row.path]).toFixed(2))]) : [];
      fileDeltas.sort((a, b) => Math.abs(b[3]) - Math.abs(a[3]));
      $('ba-files-tbody').replaceChildren(...(fileDeltas.length ? fileDeltas.slice(0, 12).map(row => cells(row))
        : [cells([beforeFiles ? 'No shared test files' : 'Comparable per-file history unavailable'])]));
      const inventory = targets[state.kind] || [];
      const afterCovered = new Set(view.covered_targets.map(index => inventory[index].key));
      const currentTargets = new Set(view.measured_targets.map(index => inventory[index].key));
      const earlierCovered = new Set(Array.isArray(immediate?.covered_targets) ? immediate.covered_targets : []);
      const earlierTargets = new Set(Array.isArray(immediate?.targets) ? immediate.targets : []);
      const graph = immediate?.key === view.key && Array.isArray(immediate.targets) && Array.isArray(immediate.covered_targets)
        && earlierTargets.size === immediate.measured && earlierCovered.size === immediate.covered
        && earlierTargets.size === immediate.targets.length && earlierCovered.size === immediate.covered_targets.length
        && [...earlierCovered].every(key => earlierTargets.has(key));
      const regressions = graph ? view.measured_targets.map(index => inventory[index]).filter(row =>
        earlierCovered.has(row.key) && !afterCovered.has(row.key)) : [];
      const removed = graph ? [...earlierTargets].filter(key => !currentTargets.has(key)).length : 0;
      const added = graph ? [...currentTargets].filter(key => !earlierTargets.has(key)).length : 0;
      $('reg-banner').style.display = regressions.length || added || removed ? '' : 'none';
      text('reg-title', `${regressions.length} newly uncovered · ${added} added · ${removed} removed`);
      $('reg-list').replaceChildren(...regressions.slice(0, 20).map(row => el('li', { text: `${row.path}:${row.label}` })));
      return compatible ? before : null;
    }

    function scatterHover(graph, box, tip, locations) {
      const hitRadius = 10;
      let inspected;
      const hide = () => {
        inspected = null;
        tip.style.display = 'none';
      };
      hide();
      graph.addEventListener('pointerleave', hide);
      graph.addEventListener('pointermove', event => {
        const matrix = graph.getScreenCTM();
        if (!matrix) { hide(); return; }
        let nearest;
        let bestDistance = hitRadius * hitRadius;
        for (const point of locations) {
          const dx = matrix.a * point.x + matrix.c * point.y + matrix.e - event.clientX;
          const dy = matrix.b * point.x + matrix.d * point.y + matrix.f - event.clientY;
          const distance = dx * dx + dy * dy;
          if (distance <= bestDistance) {
            nearest = point;
            bestDistance = distance;
          }
        }
        if (!nearest) { hide(); return; }
        if (nearest !== inspected) {
          tip.replaceChildren(el('strong', { text: nearest.label }),
            el('div', { text: `Duration: ${nearest.duration}s · Symbols covered: ${nearest.covered} · ${nearest.signal}` }));
          inspected = nearest;
          tip.style.display = 'block';
        }
        const rect = box.getBoundingClientRect();
        const clamp = (coordinate, length, tipLength) => Math.max(0, Math.min(coordinate, length - tipLength));
        tip.style.left = `${clamp(event.clientX - rect.left + 12, rect.width, tip.offsetWidth)}px`;
        tip.style.top = `${clamp(event.clientY - rect.top + 12, rect.height, tip.offsetHeight)}px`;
      });
    }

    function renderGraphs(view, earlier) {
      const previous = state.graph === 'before';
      const bands = previous && earlier?.breadth ? earlier.breadth : view.breadth;
      const historyPoints = previous && earlier?.scatter;
      const points = historyPoints || view.scatter;
      const missing = bands.reduce((count, band) => count + band[2], 0);
      const breadthStatus = previous && !earlier?.breadth ? 'Before breadth unavailable. Showing After.'
        : view.scopes.map(scope => scope.roots.join(', ')).join(' / ');
      text('spectrum-status', [breadthStatus, missing ? `${missing} ${missing === 1 ? 'test' : 'tests'} without recorded duration` : '']
        .filter(Boolean).join(' · '));
      text('scatter-baseline-status', previous && !historyPoints ? 'Before scatter unavailable. Showing After.'
        : `${previous ? 'Before' : 'After'} · ${points.length} timed measured tests`);
      const time = state.mode === 'time';
      const values = bands.map(row => time ? row[1] || 0 : row[0]);
      const peak = Math.max(0, ...[...view.breadth, ...(earlier?.breadth || [])].map(row => time ? row[1] || 0 : row[0]));
      const step = time ? (peak || 1) / 4 : Math.max(1, Math.ceil(peak / 4));
      const max = step * 4;
      const center = 300, halfWidth = 226, axisY = 320;
      const pyramid = svg('svg', { viewBox: '0 0 740 354', width: '100%', height: 354,
        class: 'spectrum-histogram', role: 'img',
        'aria-label': `Test Pyramid, breadth score and ${time ? 'recorded seconds' : 'test count'} per band` });
      const rule = (x1, y1, x2, y2, color) =>
        svg('line', { x1, y1, x2, y2, stroke: color });
      const scaleText = (x, y, label) => svg('text', {
        x, y, 'text-anchor': 'middle', 'font-size': 11, fill: 'currentColor',
      }, label);
      pyramid.appendChild(rule(center - halfWidth, axisY, center + halfWidth, axisY, 'currentColor'));
      for (let tick = -4; tick <= 4; tick++) {
        const x = center + halfWidth * tick / 4;
        const value = Math.abs(tick) * step;
        pyramid.appendChild(rule(x, 17, x, axisY - 1, 'var(--border, #cbd5e1)'));
        pyramid.appendChild(rule(x, axisY, x, axisY + 5, 'currentColor'));
        pyramid.appendChild(scaleText(x, axisY + 17, time ? num(value, 2) : value));
      }
      pyramid.appendChild(scaleText(center, axisY + 31, time ? 'Recorded seconds per band' : 'Tests per band'));
      pyramid.appendChild(scaleText(34, 11, 'Breadth'));
      [...bands].reverse().forEach(([count, seconds, unrecorded], index) => {
        const amount = values[values.length - 1 - index];
        const width = 2 * halfWidth * amount / max;
        const y = 17 + 15 * index;
        const bandLabel = `${95 - 5 * index}–${100 - 5 * index}`;
        const metric = time ? (seconds == null ? 'Duration unavailable' : `${num(amount, 3)}s`) : `${count} tests`;
        const label = metric + (unrecorded ? ` · ${unrecorded} without duration` : '');
        pyramid.appendChild(scaleText(34, y + 10, bandLabel));
        const rectangle = svg('rect', { x: center - width / 2, y, width, height: 12, fill: '#3571b8' },
          svg('title', {}, `${bandLabel}: ${label}`));
        pyramid.appendChild(rectangle);
        if (amount || unrecorded || time && seconds == null) pyramid.appendChild(svg('text', {
          x: center + halfWidth + 12, y: y + 10, 'font-size': 10, fill: 'currentColor',
        }, label));
      });
      $('spectrum-content').replaceChildren(pyramid);
      const graph = svg('svg', { viewBox: '0 0 720 280', width: '100%', height: 280, role: 'img',
        'aria-label': 'Duration versus distinct covered production symbols' });
      const maxDuration = Math.log1p(1000 * Math.max(0.01, ...view.scatter.map(p => p.duration),
        ...(earlier?.scatter || []).map(p => p[1])));
      const maxCovered = Math.max(1, ...view.scatter.map(p => p.covered), ...(earlier?.scatter || []).map(p => p[2]));
      graph.appendChild(svg('path', { d: 'M48 18V236H690', stroke: 'currentColor', fill: 'none' }));
      graph.appendChild(svg('text', { x: 390, y: 261, 'text-anchor': 'middle', fill: 'currentColor' }, 'Recorded duration (log scale)'));
      graph.appendChild(svg('text', { x: 14, y: 26, fill: 'currentColor' }, maxCovered));
      graph.appendChild(svg('text', { x: 21, y: 236, fill: 'currentColor' }, '0'));
      const locations = [];
      for (const point of points) {
        const duration = historyPoints ? point[1] : point.duration;
        const covered = historyPoints ? point[2] : point.covered;
        const flag = historyPoints ? point[3] : point.flag;
        const label = historyPoints ? historicalName(point[0]) : caseLabel(tests[point.index]);
        const style = own(FLAG_META, flag) || FLAG_META.ok;
        const x = 48 + 624 * Math.log1p(1000 * duration) / maxDuration;
        const y = 236 - 208 * covered / maxCovered;
        locations.push({ x, y, label, duration, covered, signal: style.label });
        const dot = svg('circle', { cx: x, cy: y, r: 2.6, fill: style.color,
          stroke: flag === 'failed' ? '#111827' : null });
        if (!historyPoints) dot.addEventListener('click', () => jump(point.index));
        graph.appendChild(dot);
      }
      const box = $('scatter-box');
      const tip = $('scatter-tip');
      tip.setAttribute('role', 'tooltip');
      box.replaceChildren(graph, tip);
      scatterHover(graph, box, tip, locations);
      const present = new Set(points.map(point => historyPoints ? point[3] : point.flag));
      const legend = box.parentElement.querySelector('.legend');
      legend.replaceChildren(...Object.entries(FLAG_META).filter(([flag]) => present.has(flag)).map(([flag, style]) =>
        el('span', { class: 'legend-item' }, el('span', { class: 'dot', 'aria-hidden': 'true',
          style: `background:${style.color}${flag === 'failed' ? ';box-shadow:0 0 0 1px #111827' : ''}` }), style.label)));
    }

    function renderToolFooter(view) {
      const selected = new Set(view.tests.map(row => tests[row.index].runner));
      view.scopes.forEach(scope => { if (scope.runner !== 'all') selected.add(scope.runner); });
      const tools = [...selected].map(id => {
        const recorded = (DATA.languages || []).find(entry => entry.runner === id
          || entry.label?.toLowerCase().endsWith(`(${id.toLowerCase()})`));
        return `${RUNNER_LABELS[id] || id} (${recorded?.tool_version || 'version not recorded'})`;
      });
      text('tool-footer', `Tools for this selection: ${tools.join(' · ') || 'none recorded'}`);
    }

    function renderAll() {
      const { choice, view } = current();
      if (!view) return;
      const code = state.kind === 'symbols';
      kind.value = state.kind;
      runner.value = state.runner;
      source.replaceChildren(...scopes().map(scope => option(scope.id, scope.label)));
      source.value = state.source;
      $('lang-filter-row').hidden = !code || model.languages.length < 2;
      doc.querySelectorAll('#lang-filter [data-lang]').forEach(button => {
        const id = button.dataset.lang;
        const langView = selections[`symbols|${state.runner}|${id}|${state.source}`];
        button.hidden = !langView;
        button.setAttribute('aria-pressed', String(id === state.lang));
        button.textContent = `${LANG_NAME[id] || (id === 'all' ? 'All' : id)} (${langView?.totals.tests || 0})`;
      });
      text('filter-live', `${view.totals.tests} tests in the selected cohort`);
      text('runner-totals', `${view.totals.tests} outcomes · ${num(view.totals.duration, 3)}s recorded`);
      const captureStates = (model.capture_notes || []).filter(note => state.runner === 'all' || note.runner === state.runner);
      $('coverage-capture-status').hidden = !captureStates.length;
      text('coverage-capture-status', captureStates.map(note => note.text).join(' · '));
      text('coverage-measurement', selectedText(view));
      const policies = new Set(view.scopes.map(scope => scope.threshold).filter(Number.isFinite));
      text('coverage-scope', `${scopes().find(scope => scope.id === state.source)?.label || ''} · `
        + view.scopes.map(scope => `${RUNNER_LABELS[scope.runner] || scope.runner}: ${scope.roots.join(', ')} (${scope.status})`).join(' · ')
        + (code && policies.size === 1 ? ` · Slow threshold ${[...policies][0]}s` : ''));
      doc.querySelectorAll('[data-code-coverage]').forEach(node => { node.hidden = !code; });
      $('symbol-lookup-card').hidden = false;
      $('coverage-safety-legacy').hidden = true;
      $('overlap-note').hidden = code;
      if (!code) text('overlap-note', 'Coverage, unique symbols, efficiency and overlap apply to Symbols.');
      doc.querySelectorAll('#test-audit-card .chip').forEach(chip => {
        chip.hidden = !code && !['flagged', 'all'].includes(chip.dataset.filter);
      });
      const previous = renderComparison(choice, view);
      $('graph-view-controls').hidden = !code;
      $('scatter-mode-toggle').style.display = code ? '' : 'none';
      $('spectrum-controls').hidden = !code;
      for (const [id, dimension, value] of [
        ['scatter-mode-toggle', 'mode', state.graph], ['spectrum-controls', 'spectrumMode', state.mode],
      ]) {
        $(id).querySelectorAll('button').forEach(button => {
          const selected = button.dataset[dimension] === value;
          button.classList.toggle('active', selected);
          button.setAttribute('aria-pressed', String(selected));
        });
      }
      if (code) {
        $('kpi-grid').replaceChildren(...[
          ['Outcomes', view.totals.tests], ['Measured tests', view.totals.measured_tests],
          ['Coverage', view.percentage == null ? '—' : `${view.percentage}%`],
          ['Recorded time', `${num(view.totals.duration, 2)}s`], ['Flagged', view.totals.flagged],
        ].map(([label, value]) => el('div', { class: 'kpi' }, el('div', { class: 'kpi-label', text: label }),
          el('div', { class: 'kpi-value', text: value }))));
        const diagnostics = (model.diagnostics || []).filter(diagnostic =>
          (state.runner === 'all' || state.runner === diagnostic.runner)
          && (state.lang === 'all' || state.lang === diagnostic.language));
        if (state.source === 'captured' && diagnostics.length) {
          $('overlap-note').hidden = false;
          text('overlap-note', diagnostics.map(diagnostic => `${diagnostic.label}: ${diagnostic.statements} statements, ${diagnostic.branches} branches, ${diagnostic.percentage}% recorded.`).join(' '));
        }
        $('files-tbody').replaceChildren(...view.files.slice(0, 25).map(row => cells([
          row.path, (row.languages || []).map(lang => LANG_NAME[lang] || lang).join(' / '), num(row.dur, 2),
          row.tests, row.measured ? num(row.cover_sum / row.measured, 1) : null,
          row.measured ? row.unique_sum : null, row.measured ? row.zero : null, row.flagged,
        ])));
        renderGraphs(view, previous);
      }
      renderTargets(view);
      renderAudit();
      renderToolFooter(view);
    }

    const coverageSection = $('coverage-section');
    const auditCard = $('test-audit-card');
    const lookup = $('symbol-lookup-card');
    const historyControls = $('history-controls');
    const graphControls = $('graph-view-controls');
    $('report-scope-filters').append($('lang-filter-row'), $('runner-filter-row'),
      coverageSection.querySelector('.controls'));
    $('report-chart-filters').append(graphControls, historyControls.querySelector('.controls'));
    graphControls.style.marginBottom = '';
    historyControls.classList.remove('card');
    $('before-after-card').querySelector('.section-head').after(historyControls);
    $('report-filters').hidden = false;
    coverageSection.hidden = false;
    auditCard.after(coverageSection);
    coverageSection.appendChild(lookup);
    lookup.querySelector('h2').hidden = true;
    $('runner-filter-row').hidden = false;
    text('lang-filter-label', 'Source language');
    const langFilter = $('lang-filter');
    for (const language of model.languages) {
      if (![...langFilter.querySelectorAll('[data-lang]')].some(button => button.dataset.lang === language)) {
        langFilter.appendChild(el('button', { type: 'button', class: 'seg-btn', 'data-lang': language }));
      }
    }
    text('gen-meta', DATA.generated_at || '');
    const notes = model.notes || [];
    $('parse-warnings').hidden = !notes.length;
    text('parse-warnings', notes.join(' · '));
    const scopeStatus = el('select', { id: 'coverage-target-status', 'aria-label': 'Filter targets by coverage status' },
      option('all', 'All targets'), option('covered', 'Covered targets'), option('gaps', 'Uncovered targets'));
    $('sym-search').after(scopeStatus);
    const clearCase = el('button', { type: 'button', class: 'copy-btn', text: 'Clear test lookup' });
    clearCase.addEventListener('click', () => {
      state.targetCase = null;
      renderTargets(current().view);
      $('sym-search').focus();
    });
    $('sym-pills').before(el('div', { id: 'coverage-test-lookup', class: 'controls', hidden: true },
      el('span', { id: 'coverage-test-label', class: 'meta', role: 'status' }), clearCase));
    $('sym-search').placeholder = 'Find a target by name or source path';
    const filesCard = $('files-tbody').closest('.card');
    filesCard.querySelector('h2').textContent = 'Test files by recorded duration and coverage';
    filesCard.querySelector('.section-head .meta').textContent = 'Top 25 files by summed per-test duration';
    text('ba-title', 'Before vs. After');
    $('ba-metrics-tbody').closest('.tbl-wrap').after(legacyRecorded);
    $('coverage-spectrum').querySelector('h2').textContent = 'Test Pyramid · Coverage breadth distribution';
    $('coverage-spectrum').querySelector('p.note').textContent = 'Passing measured tests in the selected cohort, grouped by breadth.';
    $('scatter-box').nextElementSibling.textContent = 'Duration uses a logarithmic scale. Before and After share the same bounds. Hover a point to inspect it, or select an After point to open its audit row.';
    const playbook = $('agent-instructions');
    playbook.querySelector('[data-legacy-overlap]').replaceChildren(el('strong', { text: 'Contained coverage' }),
      ' means the faster peer covered every selected symbol this test covered. The tests have comparable source inventories. Check their assertions before merging or deleting either test.');
    playbook.querySelector('[data-legacy-lookup]').textContent = 'target lookup in Coverage';
    playbook.querySelector('[data-legacy-duplicate]').textContent =
      'Matching symbol coverage supports the review. Verify that the tests make equivalent assertions.';
    const guidance = [...playbook.querySelectorAll('li')];
    const containedPair = guidance.find(item => item.textContent.startsWith('Apply Merge Test Method to a SUB pair:'));
    if (containedPair) containedPair.querySelector('strong').textContent = 'Apply Merge Test Method to a contained pair:';
    const zeroCoverage = guidance.find(item => item.textContent.includes('Confirm whether production code runs'));
    if (zeroCoverage) zeroCoverage.replaceChildren(el('strong', { text: 'SLOW + 0 COV' }),
      ' — Confirm the case has a measurement for the selected scope. Check process boundaries, source eligibility, and awaited work before changing assertions.');
    const verify = guidance.find(item => item.textContent.includes('At a verification checkpoint'));
    if (verify) verify.replaceChildren('At a verification checkpoint, run ', el('code', { text: 'via coverage run' }),
      ' for pytest and Vitest, or ', el('code', { text: 'via coverage run --playwright-js' }),
      ' to also collect managed Chromium results and the browser JavaScript pilot. Compare equivalent report scopes.');
    $('copy-playbook-btn').addEventListener('click', async event => {
      try {
        await win.navigator.clipboard.writeText(playbook.textContent);
        event.target.textContent = 'Copied!';
      } catch {
        event.target.textContent = 'Copy unavailable';
      }
    });
    kind.replaceChildren(...['symbols', ...Object.keys(facets)].map(id => option(id, kindNames[id] || id)));
    runner.replaceChildren(option('all', 'All runners'), ...model.runners.map(id => option(id, RUNNER_LABELS[id] || id)));
    if (pinned) state.baseline = 'baseline';
    const choose = fn => { fn(); state.target = null; state.targetCase = null; state.maxRows = 80; writeSelection(); renderAll(); };
    kind.addEventListener('change', () => choose(() => {
      state.kind = kind.value;
      state.source = scopes()[0]?.id;
      state.flag = 'all';
    }));
    runner.addEventListener('change', () => choose(() => { state.runner = runner.value; }));
    source.addEventListener('change', () => choose(() => { state.source = source.value; }));
    win.addEventListener('hashchange', () => { readHash(); renderAll(); });
    doc.querySelectorAll('#lang-filter [data-lang]').forEach(button => button.addEventListener('click', () =>
      choose(() => { state.lang = button.dataset.lang; })));
    $('sym-search').addEventListener('input', () => renderTargets(current().view));
    scopeStatus.addEventListener('change', () => renderTargets(current().view));
    $('search-input').addEventListener('input', event => { state.q = event.target.value; state.maxRows = 80; renderAudit(); });
    $('history-baseline').addEventListener('change', event => { state.baseline = event.target.value; renderAll(); });
    doc.querySelectorAll('#scatter-mode-toggle [data-mode]').forEach(button => button.addEventListener('click', () => {
      state.graph = button.dataset.mode;
      renderAll();
    }));
    doc.querySelectorAll('#spectrum-controls button').forEach(button => button.addEventListener('click', () => {
      state.mode = button.dataset.spectrumMode;
      renderAll();
    }));
    doc.querySelectorAll('.chip').forEach(chip => chip.addEventListener('click', () => {
      state.flag = chip.dataset.filter;
      renderAll();
    }));
    doc.querySelectorAll('th[data-sort]').forEach(header => header.addEventListener('click', () => {
      state.reverse = state.sort === header.dataset.sort ? !state.reverse : true;
      state.sort = header.dataset.sort;
      renderAudit();
    }));
    readHash();
    if (!(opts && opts.deferRender === true)) renderAll();
    return { state, renderAll, setLang: lang => choose(() => { state.lang = lang; }),
      units: { renderTests: renderAudit, renderLookup: () => renderTargets(current().view) } };
  }

  function initReport(DATA, doc, win, opts) {
    if (DATA.coverage_projection?.version === 1) return initProjectedReport(DATA, doc, win, opts);
    const { el, svg, badge } = builders(doc);
    const $ = id => doc.getElementById(id);
    const clear = node => { while (node.firstChild) node.removeChild(node.firstChild); return node; };
    const fill = (node, ...children) => {
      clear(node);
      children.forEach(c => c != null && node.appendChild(typeof c === 'object' ? c : doc.createTextNode(String(c))));
      return node;
    };

    const k0 = DATA.kpis || {};
    const tests = (DATA.tests || []).map(t => ({ ...t, lang: safeLang(t.lang) }));
    const testRowIds = new Map(tests.map((test, index) => [test.test_id, `test-result-${index}`]));
    const codeTests = tests.filter(t => !resultOnly(t));
    const codeAvailable = DATA.coverage_status !== 'not-collected';
    const runnerSummary = DATA.runner_summary || null;
    const browserCapture = runnerSummary && own(runnerSummary, 'playwright');
    const runnerFilter = $('runner-filter');
    const files = (DATA.files || []).map(f => ({ ...f, lang: safeLang(f.lang) }));
    const kpisByLang = DATA.kpis_by_lang || { python: k0 };
    const cov = DATA.coverage || {};
    const covByLang = DATA.coverage_by_lang || { python: { kind: 'module', ...cov } };
    const cmp = cov.comparison || null;
    const history = cov.history && Array.isArray(cov.history.runs)
      ? cov.history.runs.slice(-20).filter(r => r && typeof r === 'object' && Number.isFinite(r.total_dur)) : [];
    const pinned = cov.baseline && Number.isFinite((cov.baseline.snapshot || {}).total_dur)
      && Number.isFinite((cov.baseline.current || {}).total_dur) ? cov.baseline : null;
    let baselineIndex = pinned ? -1 : history.length - 2;
    const regs = cov.newly_uncovered || [];
    const languages = (Array.isArray(DATA.languages) && DATA.languages.length ? DATA.languages : [{
      id: 'python', name: 'Python', label: 'Python (pytest)', ran: true, status: 'ran', tests: tests.length,
      slow_threshold: k0.slow_threshold,
    }]).filter(l => LANGS.indexOf(l.id) >= 0);
    const entryOf = id => languages.find(l => l.id === id) || null;
    const available = [...new Set([...languages.map(l => l.id), ...tests.map(t => t.lang)])];
    const spectra = new Map(buildCoverageSpectrum(DATA).map(panel => [panel.lang, panel]));
    let spectrumMode = 'coverage';
    let comparisonView = 'after';
    const multi = languages.length > 1;
    const idToLang = new Map(tests.map(t => [t.test_id, t.lang]));
    const syms = (DATA.symbols || []).map(s => {
      const key = String(s[0]);
      const colon = key.indexOf(':');
      const shortName = colon >= 0 ? key.slice(colon + 1) : key;
      const leafName = shortName.includes('.') ? shortName.slice(shortName.lastIndexOf('.') + 1) : shortName;
      return {
        key, shortName, leafName, type: String(s[1]), testIds: s[2] || [], lang: safeLang(s[3]),
        lower: key.toLowerCase(), shortLower: shortName.toLowerCase(), leafLower: leafName.toLowerCase(),
      };
    });

    // Regression keys are `file:symbol`; the language comes from the symbol index, else from the file extension.
    const symLang = new Map(syms.map(s => [s.key, s.lang]));
    const regLang = key => symLang.get(key) || (/\.[cm]?[jt]sx?:/.test(key) ? 'javascript' : 'python');
    const regsFor = lang => regs.filter(r => regLang(r) === lang);
    const regsInView = () => regs.filter(r => state.lang === 'all' || regLang(r) === state.lang);

    const state = {
      lang: 'all', runner: 'all', flag: runnerSummary ? 'all' : 'flagged',
      q: '', sort: { col: 'dur', dir: -1 }, focusEmpty: false,
    };

    const inView = lang => state.lang === 'all' || state.lang === lang;
    const viewTests = () => tests.filter(t => inView(t.lang) && (state.runner === 'all' || state.runner === t.runner));
    /** `13 tests`, or `13 tests (1 skipped)` when skipped tests are outside the total so it still adds up to the All filter count. */
    const testsLabel = () => {
      const uncounted = codeTests.filter(t => t.skipped && SKIPPED_NOT_COUNTED.indexOf(t.lang) >= 0).length;
      const total = `${Number(k0.total_tests || 0).toLocaleString()} tests`;
      return uncounted ? `${total} (${uncounted} skipped)` : total;
    };
    const viewLangs = () => languages.filter(l => inView(l.id));
    const nameOf = id => (entryOf(id) && entryOf(id).name) || LANG_NAME[id];
    const langBadge = lang => el('span', { class: 'badge b-lang', title: nameOf(lang), 'aria-label': nameOf(lang), 'data-lang': lang }, LANG_BADGE[lang]);
    const isStale = lang => Boolean(entryOf(lang) && entryOf(lang).status === 'stale');
    const scopeOf = id => {
      const e = entryOf(id);
      return (e && e.source_scope) || (DATA.source_scope && DATA.source_scope[id]) || null;
    };

    // ---- header, banners, footer --------------------------------------------------------------

    function renderHeader() {
      const modes = DATA.overlap_modes && multi
        ? Object.entries(DATA.overlap_modes).map(([l, m]) => `${m} (${nameOf(safeLang(l))})`).join(', ')
        : DATA.overlap_mode;
      $('gen-meta').textContent = codeAvailable
        ? `Generated ${DATA.generated_at} • ${testsLabel()}${runnerSummary ? ' with code metrics' : ''} • ${k0.total_dur}s total • overlap: ${modes}`
        : `Generated ${DATA.generated_at} • Code coverage not collected`;
      const scope = DATA.source_scope && Object.keys(DATA.source_scope).length ? DATA.source_scope : null;
      let text = null;
      if (scope) {
        const ids = LANGS.filter(l => scope[l]);
        text = ids.length === 1 && !multi ? String(scope[ids[0]]) : ids.map(l => `${LANG_NAME[l]}: ${scope[l]}`).join('; ');
      }
      $('scope-note').textContent = scopeLine(text);
      const warnings = Number(DATA.parse_warnings || 0);
      const pw = $('parse-warnings');
      if (warnings > 0) {
        pw.hidden = false;
        pw.textContent = `Parse warnings: ${warnings} file(s) (run via index . to list them)`;
      } else {
        pw.hidden = true;
        pw.textContent = '';
      }
    }

    function renderBanners() {
      const box = $('lang-banners');
      clear(box);
      languages.forEach(l => {
        const text = bannerText(l);
        if (text) box.appendChild(el('div', { class: 'lang-banner', role: 'status', 'data-lang': l.id }, text));
      });
    }

    function renderFooter() {
      const foot = $('tool-footer');
      clear(foot);
      const parts = languages.filter(l => l.tool_version).map(l => `${l.name || LANG_NAME[l.id]} (${l.tool_version})`);
      foot.appendChild(doc.createTextNode(`Tool versions: ${parts.length ? parts.join('; ') : 'not recorded'}`));
      const notes = DATA.import_notes || [];
      if (notes.length) {
        foot.appendChild(el('ul', {}, ...notes.map(n => el('li', { text: n }))));
      }
    }

    // ---- language filter -----------------------------------------------------------------------

    function counts() {
      const c = { all: 0, python: 0, javascript: 0 };
      tests.forEach(t => {
        if (state.runner === 'all' || state.runner === t.runner) {
          c[t.lang] += 1;
          c.all += 1;
        }
      });
      return c;
    }

    function renderFilterButtons() {
      $('lang-filter-row').hidden = available.length < 2;
      const c = counts();
      doc.querySelectorAll('#lang-filter [data-lang]').forEach(btn => {
        const lang = btn.getAttribute('data-lang');
        const offered = lang === 'all' || available.indexOf(lang) >= 0;
        btn.hidden = !offered;
        btn.textContent = `${FILTER_LABEL[lang]} (${c[lang]})`;
        btn.setAttribute('aria-pressed', lang === state.lang ? 'true' : 'false');
      });
    }

    function announce() {
      const n = viewTests().length;
      $('filter-live').textContent = `Showing ${n} ${n === 1 ? 'test' : 'tests'}: ${FILTER_LABEL[state.lang]}`
        + (runnerSummary ? ` · ${RUNNER_LABELS[state.runner]}` : '');
    }

    function renderRunnerSummary() {
      if (!runnerSummary) return;
      const rows = viewTests();
      const outcomes = new Map();
      let seconds = 0;
      rows.forEach(t => {
        const outcome = t.runner === 'playwright' ? browserOutcome(t).toLowerCase() : ({ pass: 'passed', fail: 'failed', skip: 'skipped', error: 'error' })[t.status];
        if (outcome) outcomes.set(outcome, (outcomes.get(outcome) || 0) + 1);
        seconds += t.dur;
      });
      const counts = [...outcomes].map(([label, count]) => `${count} ${label}`);
      $('runner-totals').textContent = [`${rows.length} tests`, `${num(seconds, 3)}s recorded`, ...counts].join(' · ');
      const freshness = $('playwright-freshness');
      const showBrowser = browserCapture && inView('javascript') && ['all', 'playwright'].includes(state.runner);
      freshness.hidden = !showBrowser;
      if (showBrowser) {
        const { published, latest } = browserCapture;
        const parts = [published
          ? `Playwright last complete capture: ${published.tests} tests · ${published.started_at}`
          : 'Playwright has no complete capture'];
        if (latest && latest.status === 'partial') parts.push(`Latest partial capture: ${latest.selection} (${latest.tests} observed)`);
        if (latest && latest.status === 'rejected') parts.push(`Latest attempt: ${own(PLAYWRIGHT_REASONS, latest.reason) || 'No valid results'}`);
        freshness.textContent = parts.join('. ');
      }
      const comparison = cov.runner_comparison;
      const note = $('runner-history-note');
      note.hidden = !comparison || state.runner !== 'all' || state.lang !== 'all';
      if (!note.hidden) {
        note.textContent = comparison.status === 'comparable'
          ? `Compared with the previous result set: ${signed(comparison.test_count.delta, '')} tests · ${signed(comparison.duration.delta, 's')} recorded`
          : 'Result totals are not compared because the runner scope changed.';
      }
    }

    function openEvidenceTest(testId) {
      state.runner = 'all';
      if (runnerSummary) runnerFilter.value = 'all';
      state.q = testId;
      state.flag = 'all';
      $('search-input').value = testId;
      setLang('all');
      const row = $(testRowIds.get(testId));
      if (row) {
        row.tabIndex = -1;
        row.focus();
      }
    }

    function renderRequirements() {
      const data = DATA.requirements;
      if (!data || !Array.isArray(data.items) || !data.items.length) return;
      $('requirements-card').hidden = false;
      const body = clear($('requirements-tbody'));
      $('requirements-summary').textContent = `${Number((data.counts || {}).verified || 0)} of ${data.items.length} verified`;
      for (const requirement of data.items) {
        const [label, cls] = own(REQUIREMENT_STATUS, requirement.status) || REQUIREMENT_STATUS['not-run'];
        const evidence = (requirement.tests || []).map(test => {
          const rowId = testRowIds.get(test.test_id);
          const title = test.title || test.path;
          const link = rowId ? el('a', { href: '#' + rowId, text: title }) : el('span', { text: title });
          if (rowId) link.addEventListener('click', event => { event.preventDefault(); openEvidenceTest(test.test_id); });
          const [status] = own(REQUIREMENT_STATUS, test.status) || REQUIREMENT_STATUS['not-run'];
          const notes = [status, test.flaky ? 'Flaky' : null, test.stale ? 'Stale evidence' : null,
            test.status === 'failed' && test.assertion_result === 'unverified' ? 'Assertion outcome unverified' : null];
          return el('div', {},
            link,
            el('div', { class: 'peer-hint mono', text: `${test.path}:${test.line}` }),
            el('div', { class: 'peer-hint', text: [...notes.filter(Boolean), test.assertion].join(' · ') }));
        });
        body.appendChild(el('tr', {}, el('td', { text: requirement.title }), el('td', {}, badge(label, cls)),
          el('td', {}, ...(evidence.length ? evidence : [doc.createTextNode('No matching reviewed test')]))));
      }
    }

    function renderDomCoverage() {
      const pages = (DATA.dom_coverage || {}).pages;
      if (!Array.isArray(pages) || !pages.length) return;
      const select = $('dom-page');
      const controls = $('dom-controls');
      const statuses = { asserted: 'Asserted', interaction: 'Interaction', unmapped: 'Unmapped',
        stale: 'Stale evidence', unverified: 'Unverified' };
      $('dom-card').hidden = false;
      select.replaceChildren(...pages.map((page, index) => el('option', { value: String(index), text: page.title })));

      function update() {
        const page = pages[Number(select.value)] || pages[0];
        const filter = controls.checked;
        const body = clear($('dom-tbody'));
        const evidenceBody = clear($('dom-evidence-tbody'));
        const elements = (page.elements || []).filter(row => !filter || row.control);
        const keys = new Set(elements.map(row => row.target_key));
        const evidence = (page.evidence || []).filter(item => !filter || keys.has(item.target));
        const totals = filter ? page.controls : page;
        const message = page.status === 'unavailable' ? 'Source inventory unavailable. Run via index to refresh.'
          : !totals.eligible ? `No eligible ${filter ? 'controls' : 'elements'} in this source.`
          : `${totals.asserted} of ${totals.eligible} ${filter ? 'controls' : 'elements'} asserted`;
        $('dom-summary').textContent = message;
        $('dom-elements').hidden = !elements.length;
        $('dom-evidence').hidden = !evidence.length;
        for (const row of elements) {
          const tag = row.tag === row.name ? row.tag : `${row.tag} ${row.name}`;
          body.appendChild(el('tr', {}, el('td', { class: 'mono', text: tag }),
            el('td', { class: 'mono', text: `${page.path}:${row.line}` }),
            el('td', { text: row.asserted ? 'Asserted' : 'Uncovered' })));
        }
        for (const item of evidence) {
          const rowId = testRowIds.get(item.test_id);
          const test = rowId ? el('a', { href: '#' + rowId, text: item.title }) : el('span', { text: item.title });
          if (rowId) test.addEventListener('click', event => { event.preventDefault(); openEvidenceTest(item.test_id); });
          evidenceBody.appendChild(el('tr', {}, el('td', { class: 'mono', text: item.selector }),
            el('td', { text: own(statuses, item.status) || 'Unverified' }),
            el('td', {}, test, el('div', { class: 'peer-hint mono', text: `${item.path}:${item.line}` }))));
        }
      }

      select.addEventListener('change', update);
      controls.addEventListener('change', update);
      update();
    }

    function writeHash() {
      const hash = hashFor(state.lang);
      try {
        win.history.replaceState(null, '', win.location.pathname + win.location.search + hash);
      } catch (_) {
        win.location.hash = hash;
      }
    }

    function setLang(lang, opts) {
      const next = lang === 'all' || available.indexOf(lang) >= 0 ? lang : 'all';
      state.lang = next;
      state.focusEmpty = Boolean(opts && opts.focus);
      if (!opts || opts.hash !== false) writeHash();
      renderAll();
      if (!opts || opts.announce !== false) announce();
      state.focusEmpty = false;
    }

    // ---- KPI cards -----------------------------------------------------------------------------

    function card(spec) {
      return el('div', { class: 'card' },
        el('div', { class: 'kpi-label', text: spec.label }),
        el('div', { class: 'kpi-row' },
          el('div', { class: `kpi-val ${spec.cls || ''}`, text: spec.val }),
          spec.delta != null ? el('span', { class: `kpi-delta ${spec.deltaCls || ''}`, text: spec.delta }) : null),
        ...(spec.subs || []).map(s => el('div', { class: 'kpi-sub', text: s })),
        el('div', { class: 'kpi-sub kpi-scope', text: scopeLine(spec.scope) }));
    }

    const deltaClass = (d, lowerIsBetter) => (d == null ? 'b-neutral' : (lowerIsBetter ? (d < 0 ? 'b-ok' : d > 0 ? 'b-zero' : 'b-neutral') : (d > 0 ? 'b-ok' : d < 0 ? 'b-zero' : 'b-neutral')));

    function langCards(lang) {
      const k = kpisByLang[lang] || {};
      const rows = codeTests.filter(t => t.lang === lang);
      const entry = entryOf(lang) || {};
      const scope = scopeOf(lang);
      const by = cmp && cmp.by_lang && cmp.by_lang[lang];
      const useOverall = cmp && !multi;
      const dur = by ? by.total_dur : (useOverall ? cmp.total_dur : null);
      const slow = by ? by.slow_dur : (useOverall ? cmp.slow_dur : null);
      const flg = by ? by.flagged_count : (useOverall ? cmp.flagged_count : null);
      const hasDelta = o => o && o.delta != null;
      const flagged = rows.filter(isFlagged).length;
      const threshold = entry.slow_threshold != null ? entry.slow_threshold : k.slow_threshold;
      const stale = isStale(lang);
      const counted = k.total_tests != null ? k.total_tests : rows.length;
      const out = [];
      out.push({
        label: 'Suite Duration',
        val: `${k.total_dur != null ? k.total_dur : 0}s`,
        cls: hasDelta(dur) && dur.delta < 0 ? 'ok' : '',
        delta: hasDelta(dur) ? signed(dur.delta, 's') : null,
        deltaCls: hasDelta(dur) ? deltaClass(dur.delta, true) : '',
        subs: [`${Number(counted).toLocaleString()} tests${k.skipped_count ? ` • ${k.skipped_count} skipped${SKIPPED_NOT_COUNTED.indexOf(lang) >= 0 ? ' (not counted)' : ''}` : ''}${stale ? ' • stale' : ''}`],
        scope,
      });
      out.push({
        label: 'Slow Test Time',
        val: `${k.slow_dur != null ? k.slow_dur : 0}s`,
        cls: k.slow_count ? 'warn' : 'ok',
        delta: hasDelta(slow) ? signed(slow.delta, 's') : null,
        deltaCls: hasDelta(slow) ? deltaClass(slow.delta, true) : '',
        subs: [`${k.slow_pct_time || 0}% share • ${k.slow_count || 0} slow (≥${threshold}s, ${SLOW_FLAG[lang]})`],
        scope,
      });
      const subs = [`${k.slow_zero_count || 0} zero • ${k.slow_low_count || 0} low • ${k.slow_overlap_count || 0} overlap${k.smelly_count ? ` • ${k.smelly_count} smelly` : ''}`];
      if (k.failed_count) subs.push(`${k.failed_count} failed`);
      // The note is true only while no test was analyzed; per-row hints cover tests the analyzer could not resolve.
      if (entry.assertion_note && !rows.some(t => t.asserts != null)) subs.push(entry.assertion_note);
      out.push({
        label: 'Flagged Tests',
        val: `${flagged}`,
        cls: k.slow_zero_count || k.failed_count ? 'danger' : flagged ? 'warn' : 'ok',
        delta: hasDelta(flg) ? signed(flg.delta) : null,
        deltaCls: hasDelta(flg) ? deltaClass(flg.delta, true) : '',
        subs,
        scope,
      });
      const c = covByLang[lang] || {};
      if (lang === 'javascript' || c.kind === 'symbol') {
        out.push({
          label: 'Symbol Coverage',
          val: `${c.cov_pct != null ? c.cov_pct : 0}%`,
          cls: '',
          delta: null,
          subs: [
            `symbol coverage: ${c.covered_symbols || 0}/${c.total_symbols || 0} syms`,
            JS_NO_DENOMINATOR,
          ],
          scope,
        });
      } else {
        const cdelta = cmp && cmp.cov_pct;
        const symDelta = cmp ? ` (${signed(cmp.covered_symbols.delta)})` : '';
        const langRegs = regsFor(lang);
        const regText = langRegs.length ? `${langRegs.length} regressions` : (cov.has_previous ? '0 regressions' : 'baseline saved');
        out.push({
          label: 'Coverage Safety Net',
          val: `${c.cov_pct != null ? c.cov_pct : 0}%`,
          cls: langRegs.length ? 'danger' : 'ok',
          delta: cdelta ? signed(cdelta.delta, '%') : null,
          deltaCls: cdelta ? (langRegs.length > 0 || cdelta.delta < -0.5 ? 'b-zero' : cdelta.delta > 0 ? 'b-ok' : 'b-neutral') : '',
          subs: [`${c.covered_symbols || 0}/${c.total_symbols || 0} syms${symDelta} • ${regText}`],
          scope,
        });
      }
      return out;
    }

    function renderKpis() {
      const grid = $('kpi-grid');
      clear(grid);
      grid.classList.remove('kpis');
      if (!multi) {
        grid.classList.add('kpis');
        langCards(languages.length ? languages[0].id : 'python').forEach(spec => grid.appendChild(card(spec)));
        return;
      }
      viewLangs().forEach(l => {
        const stale = isStale(l.id);
        const head = el('h2', {}, `${l.name || LANG_NAME[l.id]}`, langBadge(l.id), stale ? badge('stale', 'b-stale') : null);
        const meta = el('div', { class: 'meta' },
          `slow threshold ${l.slow_threshold}s (${SLOW_FLAG[l.id]})${l.tool_version ? ` • ${l.tool_version}` : ''}`);
        const body = el('div', { class: 'kpis' });
        if (kpisByLang[l.id]) langCards(l.id).forEach(spec => body.appendChild(card(spec)));
        else body.appendChild(el('div', { class: 'meta', text: `No ${l.name || LANG_NAME[l.id]} results.` }));
        grid.appendChild(el('section', { class: 'lang-kpis', 'data-lang': l.id, 'aria-label': `${l.name} summary` }, head, meta, body));
      });
      if (state.lang === 'all') {
        const flagged = codeTests.filter(isFlagged).length;
        grid.appendChild(el('div', { class: 'kpi-blended', text: `All languages (blended): ${testsLabel()} • ${k0.total_dur}s total • ${flagged} flagged. Per-language cards above use each language's own slow threshold.` }));
      }
    }

    // Historical bins are compact evidence, never inferred from scatter symbol counts.
    function readBreadthBins(value) {
      if (!Array.isArray(value) || value.length !== 20) return null;
      const bins = [];
      for (let index = 0; index < 20; index++) {
        const tuple = value[index];
        if (!Array.isArray(tuple) || tuple.length !== 3) return null;
        const [count, duration, missing] = tuple;
        if (!Number.isSafeInteger(count) || count < 0 || !Number.isSafeInteger(missing) || missing < 0 || missing > count
            || !(duration === null || (Number.isFinite(duration) && duration >= 0))
            || (missing === count && duration !== 0)) return null;
        bins.push({ index, lower: index * 5, upper: (index + 1) * 5, count, duration,
          knownDurations: count - missing, missingDurations: missing });
      }
      return bins;
    }

    const latestBreadth = new Map(LANGS.map(id => [id, Object.prototype.hasOwnProperty.call(DATA, 'breadth_by_lang')
      ? readBreadthBins(own(DATA.breadth_by_lang || {}, id))
      : spectra.has(id) && spectra.get(id).measured ? spectra.get(id).bins : null]));

    function selectedBreadth() {
      if (isPinned()) return pinned.snapshot.breadth_by_lang || {};
      if (history.length < 2) return cmp && cmp.prev_breadth_by_lang || {};
      const selected = history[baselineIndex];
      if (selected.breadth_by_lang) return selected.breadth_by_lang;
      const immediate = baselineIndex === history.length - 2 && cov.history.previous_retained === true;
      return immediate && cmp && cmp.prev_breadth_by_lang || {};
    }

    function comparisonControls() {
      const legacy = cmp && ((Array.isArray(cmp.prev_scatter) && cmp.prev_scatter.length)
        || LANGS.some(id => readBreadthBins(own(cmp.prev_breadth_by_lang || {}, id))));
      const toggle = $('scatter-mode-toggle');
      const visible = Boolean(pinned || history.length > 1 || legacy);
      toggle.style.display = visible ? 'inline-flex' : 'none';
      $('graph-view-controls').hidden = !visible;
      toggle.querySelectorAll('[data-mode]').forEach(button => {
        const selected = button.dataset.mode === comparisonView;
        button.classList.toggle('active', selected);
        button.setAttribute('aria-pressed', String(selected));
      });
    }

    function renderSpectrum() {
      comparisonControls();
      doc.querySelectorAll('#spectrum-controls [data-spectrum-mode]').forEach(btn => {
        const selected = btn.dataset.spectrumMode === spectrumMode;
        btn.classList.toggle('active', selected);
        btn.setAttribute('aria-pressed', String(selected));
      });
      const panel = clear($('spectrum-content'));
      const ids = viewLangs().map(language => language.id);
      const before = new Map(ids.map(id => [id, readBreadthBins(own(selectedBreadth(), id))]));
      const aggregate = mapping => {
        const available = ids.filter(id => mapping.get(id));
        if (!available.length) return null;
        const bins = Array.from({ length: 20 }, (_, index) => ({ index, lower: index * 5, upper: (index + 1) * 5,
          count: 0, duration: 0, knownDurations: 0, missingDurations: 0 }));
        for (const id of available) {
          for (let i = 0; i < 20; i++) {
            const bin = bins[i], source = mapping.get(id)[i];
            const count = bin.count + source.count;
            if (!Number.isSafeInteger(count)) return null;
            bin.count = count;
            bin.missingDurations += source.missingDurations;
            bin.knownDurations = bin.count - bin.missingDurations;
            const duration = bin.duration === null || source.duration === null ? null : bin.duration + source.duration;
            bin.duration = Number.isFinite(duration) ? duration : null;
          }
        }
        return bins;
      };
      const latestBins = aggregate(latestBreadth), beforeBins = aggregate(before);
      const isBefore = comparisonView === 'before';
      const bins = isBefore ? beforeBins : latestBins;
      const missing = ids.filter(id => !(isBefore ? before : latestBreadth).get(id));
      const label = isBefore ? (pinned || history.length > 1 ? baselineLabel() : 'immediate previous run') : 'latest run';
      const status = [isBefore ? 'Before' : 'After', label];
      if (!bins) status.push('Breadth data unavailable for this language selection.');
      else if (missing.length) status.push('Partial histogram: ' + missing.map(nameOf).join(', ') + ' breadth data unavailable.');
      $('spectrum-status').textContent = status.join(' · ');
      panel.appendChild(el('p', { class: 'note', text: 'Breadth scores use each language’s recorded source scope. All adds per-language counts and recorded seconds; compare equivalent scopes across runs.' }));
      if (bins) {
        const time = spectrumMode === 'time';
        const valueOf = bin => time ? bin.duration : bin.count;
        const maximum = [latestBins, beforeBins].filter(Boolean).reduce((largest, group) => group.reduce((max, bin) => {
          const value = valueOf(bin);
          return Number.isFinite(value) ? Math.max(max, value) : max;
        }, largest), 0);
        const labelOf = bin => bin.lower + (bin.index === 19 ? '–' : '–<') + bin.upper;
        const durationOf = bin => !bin.count ? 'No tests'
          : !bin.knownDurations ? 'Duration missing'
            : bin.duration == null ? 'Total unavailable'
              : num(bin.duration, 3) + 's recorded' + (bin.missingDurations ? ' · ' + bin.missingDurations + ' missing' : '');
        const total = bins.reduce((sum, bin) => sum + bin.count, 0);
        panel.appendChild(el('p', { class: 'spectrum-summary', text: (Number.isSafeInteger(total) ? total : 'Total unavailable for') + ' passing tests with usable production coverage.' }));
        const histogram = el('div', { class: 'spectrum-histogram', role: 'group', 'aria-label': 'Centered coverage breadth histogram' });
        histogram.appendChild(el('div', { class: 'spectrum-axis', text: 'Broader ↑ · Breadth score 0–100 · Bar width shows ' + (time ? 'summed recorded seconds' : 'test count') }));
        histogram.appendChild(el('div', { class: 'meta', text: 'Shared Before/After width scale for this language selection: ' + (time ? num(maximum, 3) + 's recorded' : maximum + ' tests') + '. Narrower breadth is at the bottom.' }));
        [...bins].reverse().forEach(bin => {
          const value = valueOf(bin);
          const width = maximum > 0 && Number.isFinite(value) ? (value / maximum) * 100 : 0;
          const tooltip = 'Breadth ' + labelOf(bin) + ': ' + bin.count + ' tests; ' + durationOf(bin)
            + '; ' + bin.knownDurations + ' known and ' + bin.missingDurations + ' missing durations.';
          histogram.appendChild(el('div', { class: 'spectrum-bin', 'data-bin': bin.index, title: tooltip },
            el('span', { class: 'spectrum-bin-label', text: labelOf(bin) }),
            el('span', { class: 'spectrum-bin-track', 'aria-hidden': 'true' },
              el('span', { class: 'spectrum-bin-bar', style: 'width:' + width + '%;margin:0 auto;' + (width === 0 ? 'visibility:hidden' : '') })),
            el('span', { class: 'spectrum-bin-value', text: time ? durationOf(bin) : bin.count + ' tests' })));
        });
        histogram.appendChild(el('div', { class: 'meta', text: 'Narrower ↓ · Equal 5-point bands; the 95–100 band includes score 100.' }));
        panel.appendChild(histogram);
        if (time) panel.appendChild(el('p', { class: 'note', text: 'Time sums recorded test durations within each band. The chart reports missing durations separately.' }));
      }
      // The retained summaries contain only band totals. Test examples come from the latest capture.
      if (isBefore) return;
      const reasons = new Map([
        ['bookkeeping-only', 'Only known bookkeeping symbol links captured'],
        ['no-links', 'No in-scope production-symbol links captured'],
        ['skipped', 'Recorded skipped outcome'], ['failed', 'Recorded failed outcome'],
        ['outcome', 'Outcome not recorded as passing'], ['not-current', 'No current language measurement (cached/stale data excluded)'],
        ['identifier', 'No valid recorded test identifier'],
      ]);
      const examples = el('ul', { class: 'spectrum-unknown-samples' });
      let unknown = 0;
      ids.forEach(id => {
        const data = spectra.get(id);
        if (!data) return;
        unknown += data.unclassified.count;
        data.unclassified.samples.forEach(sample => examples.appendChild(el('li', {},
          el('div', { class: 'mono spectrum-test-id', text: nameOf(id) + ': ' + sample.testId }),
          el('div', { class: 'meta', text: reasons.get(sample.reason) || 'Coverage not measurable' }))));
        const captureScope = scopeOf(id);
        panel.appendChild(el('p', { class: 'meta', text: nameOf(id) + ': ' + data.productionSymbols + ' production symbols in ' + data.productionFiles + ' files • Source scope: ' + (captureScope || 'not recorded') }));
        if (!captureScope) panel.appendChild(el('p', { class: 'note spectrum-provenance', text: 'Stored results: original capture source scope and run freshness are unverified. Histogram uses available coverage links.' }));
        if (!data.measured) panel.appendChild(el('p', { class: 'note', text: nameOf(id) + ' coverage data for the current run is unavailable.' }));
      });
      if (unknown) panel.appendChild(el('details', { class: 'spectrum-unknown', open: true },
        el('summary', { text: 'Latest unclassified sample (' + examples.children.length + ' of ' + unknown + ')' }), examples));
    }

    // ---- audit table ---------------------------------------------------------------------------

    function filteredRows() {
      const q = state.q.toLowerCase();
      const rows = viewTests().filter(t => {
        if (q && ![t.title, t.file, t.test_id, t.smell_detail].some(value => String(value || '').toLowerCase().includes(q))) return false;
        if (t.runner === 'playwright' || resultOnly(t)) return state.flag === 'all';
        const thr = (entryOf(t.lang) || {}).slow_threshold;
        if (state.flag === 'flagged') return isFlagged(t);
        if (state.flag === 'smelly') return (t.smells || []).length > 0;
        if (state.flag === 'slow-all') return t.dur >= (thr != null ? thr : k0.slow_threshold);
        if (state.flag === 'all') return true;
        return t.flag === state.flag;
      });
      const s = state.sort;
      const rank = t => (own(FLAG_META, t.flag) || FLAG_META.ok).rank;
      const smellRank = t => ((t.smells || []).length ? Math.min(...t.smells.map(x => (own(SMELL_META, x) ? own(SMELL_META, x).rank : 9))) : 9);
      rows.sort((a, b) => {
        if (state.flag === 'smelly' && s.col === 'dur') return (smellRank(a) - smellRank(b)) || (b.dur - a.dur);
        if (s.col === 'flag') return (rank(a) - rank(b)) * s.dir || (b.dur - a.dur);
        const av = s.col === 'test_id' ? a.title || a.test_id : a[s.col];
        const bv = s.col === 'test_id' ? b.title || b.test_id : b[s.col];
        if (av == null && bv == null) return 0;
        if (av == null) return 1;
        if (bv == null) return -1;
        if (typeof av === 'string') return av.localeCompare(bv) * s.dir;
        return (av - bv) * s.dir;
      });
      return rows;
    }

    function signalBadges(t) {
      const smells = t.smells || [];
      const meta = t.failed ? FLAG_META.failed : (t.skipped ? FLAG_META.skipped : (own(FLAG_META, t.flag) || FLAG_META.ok));
      const statusBadge = t.failed || t.skipped;
      const primary = (!statusBadge && t.flag === 'smelly-assert' && smells.length) ? null : badge(meta.label, meta.cls);
      const out = [];
      if (primary) out.push(primary);
      // FAILED/SKIPPED does not hide why the test was also flagged (slow + 0 cov, mocks only, ...).
      const cause = own(FLAG_META, t.flag);
      if (statusBadge && cause && ['ok', 'failed', 'skipped', 'smelly-assert'].indexOf(t.flag) < 0) {
        out.push(el('div', { style: 'margin-top:3px' }, badge(cause.label, cause.cls)));
      }
      smells.forEach((sm, idx) => {
        const m = own(SMELL_META, sm) || { label: String(sm).toUpperCase(), cls: 'b-smell' };
        out.push(el('div', primary || out.length || idx > 0 ? { style: 'margin-top:3px' } : {}, badge(m.label, m.cls)));
      });
      if (isStale(t.lang)) out.push(el('div', { style: 'margin-top:3px' }, badge('stale', 'b-stale')));
      return out;
    }

    function testRow(t) {
      const attrs = { 'data-lang': t.lang };
      if (t.runner) attrs['data-runner'] = t.runner;
      if (DATA.requirements || DATA.dom_coverage) attrs.id = testRowIds.get(t.test_id);
      if (t.runner === 'playwright' || resultOnly(t)) {
        const outcome = browserOutcome(t);
        const attempts = t.attempts || [];
        return el('tr', attrs,
          el('td', {}, badge(outcome, 'b-neutral')),
          el('td', {}, langBadge(t.lang)),
          el('td', {}, el('div', { class: 'mono', text: t.title }),
            el('div', { class: 'peer-hint', text: `Playwright · ${t.project} · ${t.file}` + (t.repeat_index ? ` · Repeat ${t.repeat_index + 1}` : '') }),
            attempts.length ? el('details', {},
              el('summary', { text: `${attempts.length} ${attempts.length === 1 ? 'attempt' : 'attempts'} · Expected: ${t.expected_status}` }),
              el('ol', {}, ...attempts.map(a => el('li', { text: `${a.status} · ${num(a.duration_seconds, 3)}s` })))) : null),
          el('td', { class: 'num' }, el('strong', { text: num(t.dur, 3) })),
          ...(t.coverage_status === 'measured'
            ? [el('td', { class: 'num', text: t.cov }), el('td', { colspan: '4', text: 'Chromium JavaScript' })]
            : [el('td', { colspan: '5', text: t.coverage_status === 'unavailable'
              ? 'Browser code coverage unavailable' : 'Code coverage not collected' })]));
      }
      const ov = t.overlap_pct ? `${t.subsumed ? 'SUB ' : ''}${Math.round(t.overlap_pct)}%` : '—';
      const hints = [];
      if (t.failed || t.skipped) hints.push(el('div', { class: 'peer-hint', text: `status: ${t.status}` }));
      if (t.smell_detail) hints.push(el('div', { class: 'peer-hint', text: `smell: ${t.smell_detail}` }));
      if (t.shared_fixture) hints.push(el('div', { class: 'peer-hint', text: `${t.shared_fixture.startsWith('shared run') ? 'asserts on a' : 'cov via shared fixture:'} ${t.shared_fixture}` }));
      if (t.peer) hints.push(el('div', { class: 'peer-hint', text: `≈ ${t.peer}` }));
      const entry = entryOf(t.lang);
      if (t.asserts == null && entry && entry.assertion_note) hints.push(el('div', { class: 'peer-hint', text: entry.assertion_note }));
      return el('tr', attrs,
        el('td', {}, ...signalBadges(t)),
        el('td', {}, langBadge(t.lang)),
        el('td', {}, el('div', { class: 'mono', text: t.test_id }), ...hints),
        el('td', { class: 'num' }, el('strong', { text: num(t.dur, 3) })),
        el('td', { class: 'num', text: t.cov }),
        el('td', { class: 'num', text: t.uniq }),
        el('td', { class: 'num', text: t.sps == null ? '—' : num(t.sps, 1) }),
        el('td', { class: 'num', text: t.asserts == null ? '—' : t.asserts }),
        el('td', { class: 'num', text: ov }));
    }

    function emptyMessage() {
      if (state.lang !== 'all' && !state.q) {
        const text = languageEmptyText(entryOf(state.lang));
        if (text) return { text, clear: false };
      }
      if (!state.q && state.flag === 'all' && viewLangs().length === 1) {
        const text = languageEmptyText(viewLangs()[0]);
        if (text) return { text, clear: false };
      }
      if (!state.q && state.flag === 'flagged') {
        const label = state.lang === 'all' ? '' : FILTER_LABEL[state.lang];
        return { text: noFlaggedText(label, viewTests().length), clear: false };
      }
      return { text: noMatchText(tests.length), clear: true };
    }

    function clearFilters() {
      state.q = '';
      state.flag = 'all';
      state.runner = 'all';
      if (runnerSummary) runnerFilter.value = 'all';
      $('search-input').value = '';
      setLang('all', { focus: false });
    }

    function renderChips(rowsAll) {
      const flagged = rowsAll.filter(isFlagged).length;
      const thr = t => ((entryOf(t.lang) || {}).slow_threshold != null ? entryOf(t.lang).slow_threshold : k0.slow_threshold);
      const set = (id, n) => { $(id).textContent = n; };
      set('c-flagged', flagged);
      set('c-smell', rowsAll.filter(t => (t.smells || []).length > 0).length);
      set('c-sl', rowsAll.filter(t => t.flag === 'slow-low').length);
      set('c-so', rowsAll.filter(t => t.flag === 'slow-overlap').length);
      set('c-su', rowsAll.filter(t => t.flag === 'slow-0uniq').length);
      set('c-sa', rowsAll.filter(t => !resultOnly(t) && t.dur >= thr(t)).length);
      set('c-all', rowsAll.length);
      doc.querySelectorAll('.chip').forEach(b => b.classList.toggle('active', b.dataset.filter === state.flag));
    }

    function renderTests() {
      const view = viewTests();
      renderChips(view);
      const rows = filteredRows();
      $('shown-count').textContent = rows.length > LIMIT_ROWS
        ? `Showing top ${LIMIT_ROWS} of ${rows.length} matching tests`
        : `${rows.length} matching tests`;
      const body = clear($('tests-tbody'));
      if (!rows.length) {
        const msg = emptyMessage();
        const box = el('div', { id: 'empty-state', role: 'status', tabindex: '-1', text: msg.text });
        const cell = el('td', { colspan: '9' }, box);
        if (msg.clear) {
          const btn = el('button', { type: 'button', class: 'copy-btn empty-clear', text: 'Clear filters' });
          btn.addEventListener('click', clearFilters);
          cell.appendChild(btn);
        }
        body.appendChild(el('tr', {}, cell));
        if (state.focusEmpty) box.focus();
        return;
      }
      rows.slice(0, LIMIT_ROWS).forEach(t => body.appendChild(testRow(t)));
    }

    function renderOverlapNotes() {
      const langNote = $('overlap-lang-note');
      langNote.hidden = !multi;
      langNote.textContent = multi ? OVERLAP_NOTE : '';
      const mode = multi && DATA.overlap_modes
        ? Object.entries(DATA.overlap_modes).map(([l, m]) => `${m} for ${nameOf(safeLang(l))}`).join(', ')
        : DATA.overlap_mode;
      const jsNote = $('overlap-js-note');
      const jsInView = viewLangs().some(l => l.id === 'javascript' && l.status !== 'no-data');
      jsNote.hidden = !jsInView;
      jsNote.textContent = jsInView ? JS_OVERLAP_NOTE : '';
      fill($('overlap-note'),
        el('strong', { text: `Overlap (${mode})` }),
        ' = highest Jaccard similarity (or strict subset ',
        el('code', { text: 'SUB' }),
        ') against a ',
        el('em', { text: 'faster' }),
        ' test. Check ',
        el('strong', { text: 'Asserts' }),
        ' & the named faster neighbor before deleting — high overlap with distinct assertions is a fixture-sharing candidate.');
    }

    // ---- files, symbol lookup, safety net, comparison ----------------------------------------

    function renderFiles() {
      const body = clear($('files-tbody'));
      files.filter(f => inView(f.lang)).slice(0, 25).forEach(f => {
        body.appendChild(el('tr', { 'data-lang': f.lang },
          el('td', { class: 'mono', text: f.file }),
          el('td', {}, langBadge(f.lang)),
          el('td', { class: 'num' }, el('strong', { text: num(f.dur, 2) })),
          el('td', { class: 'num', text: f.tests }),
          el('td', { class: 'num', text: f.avg_cov }),
          el('td', { class: 'num', text: f.unique_sum }),
          el('td', { class: 'num' }, f.zero_cov > 0 ? badge(String(f.zero_cov), 'b-zero') : '0'),
          el('td', { class: 'num' }, f.slow_low > 0 ? badge(String(f.slow_low), 'b-low') : '0')));
      });
    }

    function renderSafetyNet() {
      const active = viewLangs().map(l => l.id).filter(id => covByLang[id]);
      const parts = active.map(id => {
        const c = covByLang[id];
        return id === 'javascript' || c.kind === 'symbol'
          ? `${nameOf(id)}: symbol coverage ${c.cov_pct}% (${c.covered_symbols}/${c.total_symbols} symbols)`
          : `${nameOf(id)}: ${c.stmts || 0} stmts (${c.miss_stmts || 0} missed) • ${c.branches || 0} branches (${c.miss_branches || 0} missed) • ${c.uncovered_symbols || 0} uncovered symbols`;
      });
      $('cov-net-meta').textContent = parts.join(' | ') || 'no coverage data';

      const note = $('safety-net-note');
      const jsNote = (entryOf('javascript') || {}).safety_net_note;
      if (active.indexOf('javascript') >= 0 && jsNote) {
        note.hidden = false;
        note.textContent = `JavaScript symbol coverage understates real coverage: it counts only ${(jsNote.symbols || []).join(', ')}. It does not see ${(jsNote.not_symbols || []).join(', ')}, so those are never reported as uncovered.`;
      } else {
        note.hidden = true;
        note.textContent = '';
      }

      const low = active.indexOf('python') >= 0 ? ((covByLang.python || {}).low_modules || []) : [];
      const lowBody = clear($('low-mods-tbody'));
      if (low.length) {
        low.forEach(m => lowBody.appendChild(el('tr', {},
          el('td', { class: 'mono', text: m.file }),
          el('td', { class: 'num' }, badge(`${m.cover_pct}%`, m.cover_pct < 60 ? 'b-zero' : 'b-low')),
          el('td', { class: 'num', text: m.miss_stmts }),
          el('td', { class: 'num', text: m.miss_branches }))));
      } else {
        const text = active.indexOf('python') >= 0 || !active.length
          ? 'All modules meet ≥85% statement + branch coverage.'
          : JS_NO_DENOMINATOR;
        lowBody.appendChild(el('tr', {}, el('td', { colspan: '4', text })));
      }

      const uncovered = [];
      active.forEach(id => ((covByLang[id] || {}).uncovered_top || []).forEach(u => uncovered.push({ ...u, lang: id })));
      uncovered.sort((a, b) => (b.loc - a.loc) || String(a.symbol).localeCompare(String(b.symbol)));
      const unBody = clear($('uncov-syms-tbody'));
      uncovered.slice(0, 15).forEach(u => {
        const tr = el('tr', { class: 'clickable-row', 'data-sym': u.symbol },
          el('td', { class: 'mono' }, multi ? langBadge(u.lang) : null, multi ? ' ' : null, u.symbol),
          el('td', {}, badge(u.type, 'b-ok')),
          el('td', { class: 'num', text: u.loc }));
        tr.addEventListener('click', () => lookup.search(u.symbol));
        unBody.appendChild(tr);
      });
      if (!uncovered.length) unBody.appendChild(el('tr', {}, el('td', { colspan: '3', text: 'No uncovered production symbols.' })));
    }

    function renderRegressions() {
      const banner = $('reg-banner');
      const shown = regsInView();
      if (!shown.length) { banner.style.display = 'none'; return; }
      banner.style.display = 'block';
      $('reg-title').textContent = `Coverage Regression Alert: ${shown.length} symbol${shown.length === 1 ? '' : 's'} lost coverage vs. previous run`;
      fill($('reg-list'), ...shown.map(r => el('li', { text: r })));
    }

    const recordedRun = (run, index) => `Run ${index + 1} — ${run.recorded_at || 'date not recorded'}`;
    const isPinned = () => pinned && baselineIndex === -1;
    const selectedBaseline = () => isPinned() ? pinned.snapshot : history[baselineIndex];
    const latestSummary = () => pinned ? pinned.current : history[history.length - 1];
    const baselineLabel = () => isPinned()
      ? `Checked-in baseline — ${pinned.snapshot.recorded_at || 'date not recorded'}`
      : recordedRun(history[baselineIndex], baselineIndex);
    const historyValue = (run, field) => {
      const source = state.lang === 'all' ? run : own(run.by_lang || {}, state.lang);
      const value = source && source[field];
      return Number.isFinite(value) && value >= 0 ? value : null;
    };
    const historyScope = run => {
      const scope = run.source_scope || {};
      const langs = state.lang === 'all' ? LANGS : [state.lang];
      return langs.filter(id => own(scope, id)).map(id => `${LANG_NAME[id]}: ${scope[id]}`).join('; ') || 'not recorded';
    };

    function renderHistory() {
      const notice = typeof cov.baseline_notice === 'string' ? cov.baseline_notice : '';
      $('baseline-notice').hidden = !notice;
      $('baseline-notice').textContent = notice;
      const controls = $('history-controls');
      controls.hidden = !pinned && history.length < 2;
      $('history-trend').hidden = controls.hidden;
      if (controls.hidden) return;
      const trend = history.length ? history : [latestSummary()];
      const latest = trend.length - 1;
      const select = $('history-baseline');
      if (!select.options.length) {
        if (pinned) select.appendChild(el('option', { value: 'baseline', text: `Checked-in baseline — ${pinned.snapshot.recorded_at || 'date not recorded'}` }));
        history.slice(0, -1).forEach((run, i) => select.appendChild(el('option', { value: i, text: recordedRun(run, i) })));
      }
      select.value = isPinned() ? 'baseline' : String(baselineIndex);
      $('history-after').textContent = `After: Latest — ${latestSummary().recorded_at || 'date not recorded'}`;
      $('ba-title').textContent = 'Before vs. After (Selected Run vs. Latest)';
      const label = state.lang === 'all' ? 'Total test duration' : `${nameOf(state.lang)} test duration`;
      $('history-trend-title').textContent = `${label} trend`;
      const values = trend.map(run => historyValue(run, 'total_dur'));
      const reference = isPinned() ? historyValue(pinned.snapshot, 'total_dur') : null;
      const max = Math.max(1, reference || 0, ...values.filter(v => v != null));
      const chart = svg('svg', { viewBox: '0 0 600 140', width: '100%', height: '140', role: 'img',
        'aria-label': `${label} across ${trend.length} retained runs. Selected baseline: ${baselineLabel()}. See Trend values for dates, durations and source scopes.` });
      const x = i => 36 + i * 528 / Math.max(1, latest);
      const y = value => 108 - (value / max) * 88;
      chart.appendChild(svg('line', { x1: 36, y1: 108, x2: 564, y2: 108, stroke: 'currentColor' }));
      if (reference != null) {
        chart.appendChild(svg('line', { x1: 36, y1: y(reference), x2: 564, y2: y(reference), stroke: '#a855f7', 'stroke-dasharray': '5,3', 'data-reference': 'baseline' }));
        chart.appendChild(svg('text', { x: 40, y: y(reference) - 4, fill: 'currentColor', 'font-size': 11 }, `Checked-in baseline: ${num(reference, 2)}s`));
      }
      values.forEach((value, i) => {
        if (value == null) return;
        if (i && values[i - 1] != null) chart.appendChild(svg('line', {
          x1: x(i - 1), y1: y(values[i - 1]), x2: x(i), y2: y(value), stroke: '#64748b', 'stroke-width': 2,
        }));
        chart.appendChild(svg('circle', { cx: x(i), cy: y(value), r: i === baselineIndex || i === latest ? 5 : 3,
          fill: i === baselineIndex ? '#a855f7' : '#3b82f6', 'data-baseline': String(i === baselineIndex) },
        svg('title', {}, `${recordedRun(trend[i], i)}: ${num(value, 2)}s${i === baselineIndex ? ' (selected baseline)' : i === latest ? ' (latest)' : ''}`)));
      });
      chart.appendChild(svg('text', { x: 36, y: 132, fill: 'currentColor', 'font-size': 11 }, 'Oldest retained'));
      chart.appendChild(svg('text', { x: 564, y: 132, fill: 'currentColor', 'text-anchor': 'end', 'font-size': 11 }, 'Latest'));
      fill($('history-trend-chart'), chart);
      const body = clear($('history-trend-data'));
      trend.forEach((run, i) => body.appendChild(el('tr', {},
        el('td', { text: recordedRun(run, i) + (i === baselineIndex ? ' (Before)' : i === latest ? ' (After: latest)' : '') }),
        el('td', { class: 'num', text: values[i] == null ? 'Unavailable' : `${num(values[i], 2)}s` }),
        el('td', { text: historyScope(run) }))));
    }

    function renderComparisonFiles(deltas) {
      const body = clear($('ba-files-tbody'));
      (deltas || []).forEach(f => body.appendChild(el('tr', {},
        el('td', { class: 'mono', text: f.file }),
        el('td', { class: 'num', text: `${num(f.before, 1)}s` }),
        el('td', { class: 'num' }, el('strong', { text: `${num(f.after, 1)}s` })),
        el('td', { class: 'num' }, badge(`${f.delta > 0 ? '+' : ''}${num(f.delta, 1)}s`, f.delta <= 0 ? 'b-ok' : 'b-zero')))));
      if (!(deltas || []).length) body.appendChild(el('tr', {}, el('td', { colspan: '4', text: 'No per-file duration changes ≥ 0.5s.' })));
    }

    function renderHistoryComparison() {
      const before = selectedBaseline(), after = latestSummary();
      const body = clear($('ba-metrics-tbody'));
      const only = state.lang !== 'all';
      const prefix = only ? nameOf(state.lang) : 'Total Test';
      const rows = [
        [`${prefix} Duration`, 'total_dur', 's'],
        [only ? `${nameOf(state.lang)} slow test time` : 'Slow Test Time', 'slow_dur', 's'],
        [only ? `${nameOf(state.lang)} flagged tests` : 'Flagged Tests', 'flagged_count', ''],
        [only ? `${nameOf(state.lang)} tests` : 'Tests', 'total_tests', ''],
      ];
      // Use the same visible language label as the immediate-previous comparison.
      if (only) rows[0][0] = `${nameOf(state.lang)} duration`;
      const append = (label, b, a, unit, higherIsBetter = false, neutral = false) => {
        const delta = b == null || a == null ? null : Number((a - b).toFixed(2));
        const good = delta != null && (higherIsBetter ? delta >= 0 : delta <= 0);
        body.appendChild(el('tr', {}, el('td', { text: label }),
          el('td', { class: 'num', text: b == null ? '—' : `${b}${unit}` }),
          el('td', { class: 'num' }, el('strong', { text: a == null ? '—' : `${a}${unit}` })),
          el('td', { class: 'num' }, delta == null ? '—' : badge(signed(delta, unit), neutral ? 'b-neutral' : good ? 'b-ok' : 'b-zero'))));
      };
      rows.forEach(([label, key, unit]) => append(label, historyValue(before, key), historyValue(after, key), unit, false, key === 'total_tests'));
      const active = only ? [state.lang] : viewLangs().map(l => l.id);
      active.forEach(id => {
        const b = own(before.coverage_by_lang || {}, id), a = own(after.coverage_by_lang || {}, id);
        const comparable = b && a && b.kind === a.kind;
        append(`${nameOf(id)} coverage${a && a.kind === 'symbol' ? ' (symbols)' : a && a.kind === 'module' ? ' (Stmt + Branch)' : ''}`,
          comparable && Number.isFinite(b.cov_pct) ? b.cov_pct : null, a && Number.isFinite(a.cov_pct) ? a.cov_pct : null, '%', true);
      });
      const was = historyScope(before), now = historyScope(after);
      const scope = was !== now ? `source scope changed (was ${was}, now ${now})` : `Source scope: ${now}`;
      const details = !isPinned() && baselineIndex === history.length - 2 && cmp && cov.history.previous_retained === true;
      $('ba-meta').textContent = `${baselineLabel()} → Latest. ${scope}. Unavailable metrics are shown as —.`
        + (details ? ` ${regsInView().length} coverage regressions vs. immediate previous run.` : ' Per-file details are not retained for this baseline.');
      body.appendChild(el('tr', {}, el('td', { colspan: '4', role: 'status', text: scope })));
      $('ba-files-panel').hidden = !details;
      if (details) renderComparisonFiles(cmp.file_deltas);
    }

    function renderComparison() {
      const card0 = $('before-after-card');
      renderHistory();
      if (pinned || history.length > 1) {
        card0.style.display = 'block';
        renderHistoryComparison();
        return;
      }
      $('ba-files-panel').hidden = false;
      if (!cmp) { card0.style.display = 'none'; return; }
      card0.style.display = 'block';
      const sc = cmp.source_scope;
      const scopeMsg = sc && sc.changed ? ` • ${sc.message}` : '';
      const only = state.lang !== 'all' && multi ? state.lang : null;
      const by = only && cmp.by_lang ? cmp.by_lang[only] : null;
      const primaryLang = DATA.lang === 'javascript' ? 'javascript' : 'python';
      const known = o => o && o.delta != null;
      // Rows are scoped to the language filter; a blended row never carries one language's threshold or coverage kind.
      let rowsOut = [];
      let headline;
      if (only) {
        const name = nameOf(only);
        const thr = (entryOf(only) || {}).slow_threshold;
        if (by && known(by.total_dur)) {
          rowsOut.push({ name: `${name} duration`, o: by.total_dur, u: 's', good: by.total_dur.delta <= 0 });
          if (known(by.slow_dur)) rowsOut.push({ name: `${name} slow test time (≥${thr}s)`, o: by.slow_dur, u: 's', good: by.slow_dur.delta <= 0 });
          if (known(by.flagged_count)) rowsOut.push({ name: `${name} flagged tests`, o: by.flagged_count, u: '', good: by.flagged_count.delta <= 0 });
          if (known(by.total_tests)) rowsOut.push({ name: `${name} tests`, o: by.total_tests, u: '', good: true });
        }
        if (only === primaryLang) {
          rowsOut.push(only === 'python'
            ? { name: 'Coverage (Stmt + Branch)', o: cmp.cov_pct, u: '%', good: cmp.cov_pct.delta >= -0.5 }
            : { name: 'Symbol coverage', o: cmp.cov_pct, u: '%', good: cmp.cov_pct.delta >= -0.5 });
        }
        headline = by && known(by.total_dur) ? by.total_dur : null;
      } else {
        rowsOut = [
          { name: 'Total Test Duration', o: cmp.total_dur, u: 's', good: cmp.total_dur.delta <= 0 },
          { name: multi ? 'Slow Test Time (each language at its own threshold)' : `Slow Test Time (≥${k0.slow_threshold}s)`, o: cmp.slow_dur, u: 's', good: cmp.slow_dur.delta <= 0 },
          { name: 'Flagged Tests', o: cmp.flagged_count, u: '', good: cmp.flagged_count.delta <= 0 },
          { name: primaryLang === 'python' ? 'Coverage (Stmt + Branch)' : 'Symbol coverage', o: cmp.cov_pct, u: '%', good: cmp.cov_pct.delta >= -0.5 },
          { name: 'Covered Symbols', o: cmp.covered_symbols, u: '', good: cmp.covered_symbols.delta >= 0 && regsInView().length === 0 },
        ];
        if (multi) {
          viewLangs().forEach(l => {
            const lb = cmp.by_lang && cmp.by_lang[l.id];
            if (!lb) return;
            if (known(lb.total_dur)) rowsOut.push({ name: `${l.name} duration`, o: lb.total_dur, u: 's', good: lb.total_dur.delta <= 0 });
            if (known(lb.flagged_count)) rowsOut.push({ name: `${l.name} flagged tests`, o: lb.flagged_count, u: '', good: lb.flagged_count.delta <= 0 });
          });
        }
        headline = cmp.total_dur;
      }
      if (headline) {
        const pctSaved = headline.before > 0 ? Math.round((-headline.delta / headline.before) * 100) : 0;
        $('ba-meta').textContent = (headline.delta < 0
          ? `${Math.abs(headline.delta)}s faster (${pctSaved}% reduction) • ${regsInView().length} coverage regressions`
          : `${headline.delta >= 0 ? '+' : ''}${headline.delta}s runtime change • ${regsInView().length} coverage regressions`) + scopeMsg;
      } else {
        $('ba-meta').textContent = `No previous ${nameOf(only)} results to compare${scopeMsg}`;
      }
      const body = clear($('ba-metrics-tbody'));
      rowsOut.forEach(r => body.appendChild(el('tr', {},
        el('td', { text: r.name }),
        el('td', { class: 'num', text: `${r.o.before}${r.u}` }),
        el('td', { class: 'num' }, el('strong', { text: `${r.o.after}${r.u}` })),
        el('td', { class: 'num' }, badge(signed(r.o.delta, r.u), r.good ? 'b-ok' : 'b-zero')))));
      if (!rowsOut.length) body.appendChild(el('tr', {}, el('td', { colspan: '4', text: `No previous ${nameOf(only)} results to compare.` })));
      if (sc && sc.changed) {
        body.appendChild(el('tr', {}, el('td', { colspan: '4', role: 'status', text: sc.message })));
      }
      renderComparisonFiles(cmp.file_deltas);
    }

    // ---- symbol lookup -------------------------------------------------------------------------

    const lookup = (function initSymbolLookup() {
      const searchEl = $('sym-search');
      const metaEl = $('sym-match-meta');
      const pillsEl = $('sym-pills');
      const sumEl = $('sym-summary');
      const tbodyEl = $('sym-tests-tbody');
      const copyBtn = $('copy-via-cmd-btn');
      let selected = null;

      const score = (s, q) => {
        if (!q) return 0;
        if (s.leafLower === q || s.shortLower === q) return 0;
        if (s.leafLower.startsWith(q) || s.shortLower.startsWith(q)) return 1;
        if (s.shortLower.includes(q)) return 2;
        return 3;
      };

      function renderSelected() {
        if (!selected) {
          copyBtn.style.display = 'none';
          fill(sumEl, el('span', { class: 'meta', text: 'No matching symbols.' }));
          fill(tbodyEl, el('tr', {}, el('td', { colspan: '5', text: 'No matching symbol selected.' })));
          return;
        }
        const covering = selected.testIds.map(i => tests[i]).filter(Boolean).sort((a, b) => a.dur - b.dur);
        const safeCmd = /^[A-Za-z0-9_$.\-]+$/.test(selected.leafName);
        copyBtn.style.display = safeCmd ? 'inline-block' : 'none';
        copyBtn.dataset.cmd = safeCmd ? `via -mg '*' --via covers -mg '${selected.leafName}' -n 0` : '';
        const count = covering.length
          ? badge(`${covering.length} test${covering.length === 1 ? '' : 's'}`, 'b-ok')
          : badge('0 tests (uncovered)', 'b-zero');
        fill(sumEl,
          el('div', {}, el('span', { class: 'mono' }, el('strong', { text: selected.key })), ' ', badge(selected.type, 'b-neutral'), ' ', langBadge(selected.lang)),
          el('div', {}, count, covering.length ? [' • fastest ', num(covering[0].dur, 3), 's • slowest ', num(covering[covering.length - 1].dur, 3), 's'].join('') : null));
        const body = clear(tbodyEl);
        covering.forEach(t => {
          const meta = t.failed ? FLAG_META.failed : (own(FLAG_META, t.flag) || FLAG_META.ok);
          const outcome = t.runner === 'playwright' ? badge(browserOutcome(t), 'b-neutral') : badge(meta.label, meta.cls);
          const tr = el('tr', { class: 'clickable-row' },
            el('td', {}, outcome),
            el('td', { class: 'mono' }, langBadge(t.lang), ' ', t.title || t.test_id),
            el('td', { class: 'num' }, el('strong', { text: num(t.dur, 3) })),
            el('td', { class: 'num', text: t.cov }),
            el('td', { class: 'num', text: t.asserts == null ? '—' : t.asserts }));
          tr.addEventListener('click', () => {
            if (t.runner === 'playwright') {
              openEvidenceTest(t.test_id);
              return;
            }
            state.q = String(t.test_id);
            state.flag = 'all';
            $('search-input').value = state.q;
            renderTests();
          });
          body.appendChild(tr);
        });
        if (!covering.length) body.appendChild(el('tr', {}, el('td', { colspan: '5', text: 'No tests cover this symbol in the latest run.' })));
      }

      function render() {
        const pool = syms.filter(s => inView(s.lang));
        $('symbol-lookup-card').style.display = syms.length ? '' : 'none';
        const q = (searchEl.value || '').trim().toLowerCase();
        const matches = q
          ? pool.filter(s => s.lower.includes(q)).sort((a, b) => score(a, q) - score(b, q) || b.testIds.length - a.testIds.length || a.key.localeCompare(b.key))
          : pool;
        metaEl.textContent = q
          ? `${matches.length} of ${pool.length} symbols match`
          : `${pool.length} production symbols (showing top 12 by test count)`;
        if (!selected || matches.indexOf(selected) < 0) selected = matches[0] || null;
        const top = matches.slice(0, 12);
        const pills = clear(pillsEl);
        top.forEach(s => {
          const b = el('button', { type: 'button', class: `sym-pill${selected === s ? ' active' : ''}`, title: s.key },
            el('span', { text: s.shortName }),
            badge(String(s.testIds.length), s.testIds.length ? 'b-ok' : 'b-zero'));
          b.addEventListener('click', () => {
            selected = s;
            pills.querySelectorAll('.sym-pill').forEach(x => x.classList.toggle('active', x === b));
            renderSelected();
          });
          pills.appendChild(b);
        });
        renderSelected();
      }

      searchEl.addEventListener('input', render);
      copyBtn.addEventListener('click', async () => {
        try {
          await win.navigator.clipboard.writeText(copyBtn.dataset.cmd || '');
          copyBtn.textContent = 'Copied!';
          win.setTimeout(() => { copyBtn.textContent = 'Copy via CLI'; }, 1500);
        } catch (_) {
          copyBtn.textContent = 'Copy unavailable';
        }
      });
      return {
        render,
        search(text) {
          searchEl.value = text;
          render();
          const c = $('symbol-lookup-card');
          if (c.scrollIntoView) c.scrollIntoView({ behavior: 'smooth', block: 'start' });
        },
      };
    }());

    // ---- scatter -------------------------------------------------------------------------------

    const scatter = (function initScatter() {
      const box = $('scatter-box');
      const tip = $('scatter-tip');
      const toggleEl = $('scatter-mode-toggle');
      let mode = 'after';
      let raf = null;
      let nodes = [];
      let wrap = null;
      let baselineRecorded = false;
      let baselineAvailable = false;

      const hexToRgb = hex => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
      const rgbStr = c => `rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])})`;

      function selectedPoints() {
        if (isPinned()) return Array.isArray(pinned.snapshot.scatter_points) ? pinned.snapshot.scatter_points : null;
        if (history.length < 2) return cmp && Array.isArray(cmp.prev_scatter) ? cmp.prev_scatter : null;
        const selected = history[baselineIndex];
        if (Array.isArray(selected.scatter_points)) return selected.scatter_points;
        const immediate = baselineIndex === history.length - 2 && cov.history.previous_retained === true;
        return immediate && cmp && Array.isArray(cmp.prev_scatter) && cmp.prev_scatter.length ? cmp.prev_scatter : null;
      }

      function describeBaseline() {
        const label = pinned || history.length > 1 ? baselineLabel() : 'immediate previous run';
        const status = !baselineRecorded ? `Graph data for ${label} is unavailable; showing latest run.`
          : !baselineAvailable ? `No ${state.lang === 'all' ? '' : `${nameOf(state.lang)} `}test points in ${label}; showing latest run.`
            : `Showing ${mode === 'before' ? 'Before' : 'After'}. Before: ${label}. After: latest run.`;
        $('scatter-baseline-status').textContent = status;
      }

      function build(showBefore = false) {
        if (showBefore === true) comparisonView = 'before';
        mode = comparisonView;
        if (raf != null) { win.cancelAnimationFrame(raf); raf = null; }
        if (wrap) wrap.remove();
        tip.style.display = 'none';
        const cur = codeTests.filter(t => inView(t.lang));
        const points = selectedPoints();
        baselineRecorded = points !== null;
        const prevAll = (points || []).map(p => ({ test_id: p[0], dur: p[1], cov: p[2], flag: p[3] }));
        const prev = prevAll.filter(p => inView(langOfId(p.test_id, idToLang)));
        const hasPrev = prev.length > 0;
        baselineAvailable = hasPrev;
        comparisonControls();
        if (!hasPrev) mode = 'after';
        describeBaseline();
        const all = hasPrev ? cur.concat(prev) : cur;
        const zones = viewLangs().filter(l => l.slow_threshold != null).map(l => ({ name: l.name || LANG_NAME[l.id], at: l.slow_threshold }));
        if (!zones.length) zones.push({ name: 'Python', at: k0.slow_threshold || 0.5 });

        const W = 680, H = 265, padL = 48, padR = 20, padT = 16, padB = 34;
        const plotW = W - padL - padR, plotH = H - padT - padB;
        const maxDur = all.reduce((largest, point) => Math.max(largest, point.dur), 10);
        const minLogX = Math.log10(0.001), maxLogX = Math.log10(maxDur);
        const maxY = all.reduce((largest, point) => Math.max(largest, point.cov), 100);
        const sx = d => padL + ((Math.log10(Math.max(0.001, d)) - minLogX) / (maxLogX - minLogX)) * plotW;
        const sy = c => padT + plotH - (c / maxY) * plotH;
        const yLow = sy(20);
        const state1 = (t, fallback) => {
          const src = t || fallback;
          const key = src.failed ? 'failed' : src.flag;
          const isOk = key === 'ok';
          return {
            x: sx(src.dur), y: sy(src.cov), r: t ? (isOk ? 2.6 : 4.2) : 0, op: t ? (isOk ? 0.36 : 0.9) : 0,
            rgb: hexToRgb((own(FLAG_META, key) || FLAG_META.ok).color), visible: Boolean(t),
          };
        };
        const after = new Map(cur.map(t => [t.test_id, t]));
        const before = new Map(prev.map(t => [t.test_id, t]));
        nodes = [...new Set([...after.keys(), ...before.keys()])].map(id => {
          const b = before.get(id) || null, a = after.get(id) || null;
          const stB = state1(b, a), stA = state1(a, b);
          const initial = mode === 'before' ? stB : stA;
          return {
            test_id: id, before: b, after: a, stBefore: stB, stAfter: stA,
            priority: ((b && b.flag !== 'ok') || (a && (a.flag !== 'ok' || a.failed))) ? 1 : 0,
            cur: { x: initial.x, y: initial.y, r: initial.r, op: initial.op, rgb: [...initial.rgb] }, el: null,
          };
        });
        nodes.sort((p, q) => p.priority - q.priority);

        const muted = 'var(--muted-foreground,#64748b)';
        const root1 = svg('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img', 'aria-label': 'Test duration vs symbols covered scatter plot' });
        // One zone per language in view, each from its own slow threshold (a 0.2s Python test is not slow).
        zones.forEach((z, i) => {
          const x0 = sx(z.at);
          root1.appendChild(svg('rect', { x: x0, y: yLow, width: Math.max(0, W - padR - x0), height: padT + plotH - yLow, fill: 'rgba(239,68,68,0.09)', stroke: 'rgba(239,68,68,0.35)', 'stroke-dasharray': '4,3', 'data-zone': z.name }));
          root1.appendChild(svg('text', { x: W - padR - 6, y: yLow - 5 - i * 12, 'text-anchor': 'end', 'font-size': 10, 'font-weight': 600, fill: '#ef4444' },
            zones.length > 1 ? `${z.name}: slow + low coverage (≥${z.at}s)` : 'Slow + Low Coverage Zone'));
        });
        [0.001, 0.01, 0.1, 0.5, 1, 5, 10].filter(v => Math.log10(v) <= maxLogX + 0.05).forEach(v => {
          const x = sx(v);
          root1.appendChild(svg('line', { x1: x, y1: padT, x2: x, y2: padT + plotH, stroke: 'rgba(148,163,184,0.22)', 'stroke-dasharray': zones.some(z => z.at === v) ? '4,3' : '' }));
          root1.appendChild(svg('text', { x, y: H - 12, 'text-anchor': 'middle', 'font-size': 10, fill: muted }, v < 1 ? `${v * 1000}ms` : `${v}s`));
        });
        [0, Math.round(maxY * 0.25), Math.round(maxY * 0.5), Math.round(maxY * 0.75), maxY].forEach(v => {
          const y = sy(v);
          root1.appendChild(svg('line', { x1: padL, y1: y, x2: W - padR, y2: y, stroke: 'rgba(148,163,184,0.18)' }));
          root1.appendChild(svg('text', { x: padL - 6, y: y + 3, 'text-anchor': 'end', 'font-size': 10, fill: muted }, String(v)));
        });
        root1.appendChild(svg('text', { x: padL + plotW / 2, y: H - 1, 'text-anchor': 'middle', 'font-size': 10, fill: muted }, 'Test Duration (log scale)'));
        root1.appendChild(svg('text', { x: 12, y: padT + plotH / 2, 'text-anchor': 'middle', 'font-size': 10, fill: muted, transform: `rotate(-90 12 ${padT + plotH / 2})` }, 'Symbols Covered'));
        nodes.forEach(n => {
          const c = n.cur;
          const circle = svg('circle', { cx: c.x.toFixed(1), cy: c.y.toFixed(1), r: c.r.toFixed(2), fill: rgbStr(c.rgb), 'fill-opacity': c.op.toFixed(2) });
          if (n.after && n.after.failed) {
            // Failed tests get a dark outline and a larger dot so they never read as "slow + 0 cov" (also red).
            circle.setAttribute('stroke', '#111827');
            circle.setAttribute('stroke-width', '2');
            circle.setAttribute('data-failed', 'true');
          }
          circle.style.cursor = 'pointer';
          circle.style.pointerEvents = (mode === 'before' ? n.stBefore : n.stAfter).visible ? 'auto' : 'none';
          n.el = circle;
          circle.addEventListener('mouseenter', e => showTip(n, e));
          circle.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
          circle.addEventListener('click', () => {
            state.q = String(n.test_id);
            state.flag = 'all';
            $('search-input').value = state.q;
            renderTests();
          });
          root1.appendChild(circle);
        });
        wrap = el('div', {}, root1);
        box.insertBefore(wrap, tip);
        comparisonControls();
      }

      function showTip(n, e) {
        const t = mode === 'before' ? n.before : n.after;
        if (!t) return;
        const rect = box.getBoundingClientRect();
        const lines = [
          el('div', { class: 'mono', style: 'margin-bottom:4px' }, el('strong', { text: t.test_id }), mode === 'before' ? ' ' : null, mode === 'before' ? badge('BEFORE', 'b-low') : null),
          el('div', {}, 'Dur: ', el('strong', { text: `${num(t.dur, 3)}s` }), ' • Syms: ', el('strong', { text: t.cov }),
            t.uniq != null ? [' • Uniq: ', el('strong', { text: t.uniq }), ' • Asserts: ', el('strong', { text: t.asserts == null ? '—' : t.asserts })] : null),
        ];
        if (n.before && n.after) {
          lines.push(el('div', { style: 'margin-top:2px;opacity:0.85', text: `Before: ${num(n.before.dur, 3)}s (${n.before.cov} syms) → After: ${num(n.after.dur, 3)}s (${n.after.cov} syms)` }));
        }
        if (t.peer) {
          lines.push(el('div', { style: 'margin-top:3px;opacity:0.85' }, 'Overlap: ', el('strong', { text: `${t.subsumed ? 'SUB ' : ''}${t.overlap_pct}%` }), ' vs ', el('span', { class: 'mono', text: t.peer })));
        }
        fill(tip, ...lines);
        tip.style.display = 'block';
        tip.style.left = Math.min(rect.width - 370, Math.max(8, e.clientX - rect.left + 12)) + 'px';
        tip.style.top = Math.max(8, e.clientY - rect.top - 76) + 'px';
      }

      function applyNode(n, x, y, r, op, rgb, visible) {
        n.cur.x = x; n.cur.y = y; n.cur.r = r; n.cur.op = op; n.cur.rgb = rgb;
        n.el.setAttribute('cx', x.toFixed(1));
        n.el.setAttribute('cy', y.toFixed(1));
        n.el.setAttribute('r', r.toFixed(2));
        n.el.setAttribute('fill', rgbStr(rgb));
        n.el.setAttribute('fill-opacity', op.toFixed(2));
        n.el.style.pointerEvents = visible ? 'auto' : 'none';
      }

      function transitionTo(next) {
        if (next === mode) return;
        mode = next;
        describeBaseline();
        tip.style.display = 'none';
        if (raf != null) win.cancelAnimationFrame(raf);
        const targets = nodes.map(n => (next === 'before' ? n.stBefore : n.stAfter));
        const reduced = win.matchMedia && win.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (reduced || !win.requestAnimationFrame) {
          nodes.forEach((n, i) => applyNode(n, targets[i].x, targets[i].y, targets[i].r, targets[i].op, [...targets[i].rgb], targets[i].visible));
          return;
        }
        const starts = nodes.map(n => ({ x: n.cur.x, y: n.cur.y, r: n.cur.r, op: n.cur.op, rgb: [...n.cur.rgb] }));
        const t0 = win.performance.now();
        const ease = u => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);
        const step = now => {
          const raw = Math.min(1, (now - t0) / 650);
          const e = ease(raw);
          nodes.forEach((n, i) => {
            const s = starts[i], tg = targets[i];
            applyNode(n, s.x + (tg.x - s.x) * e, s.y + (tg.y - s.y) * e, s.r + (tg.r - s.r) * e, s.op + (tg.op - s.op) * e,
              [0, 1, 2].map(j => s.rgb[j] + (tg.rgb[j] - s.rgb[j]) * e), raw === 1 ? tg.visible : (s.op > 0 || tg.op > 0));
          });
          raf = raw < 1 ? win.requestAnimationFrame(step) : null;
        };
        raf = win.requestAnimationFrame(step);
      }

      toggleEl.querySelectorAll('.seg-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          comparisonView = btn.dataset.mode === 'before' ? 'before' : 'after';
          comparisonControls();
          renderSpectrum();
          transitionTo(baselineAvailable ? comparisonView : 'after');
        });
      });
      return { build, points: () => nodes.length };
    }());

    // ---- wiring --------------------------------------------------------------------------------

    function renderAll() {
      renderFilterButtons();
      renderRunnerSummary();
      if (!codeAvailable) {
        renderTests();
        return;
      }
      renderKpis();
      renderSpectrum();
      renderTests();
      renderOverlapNotes();
      renderComparison();
      renderRegressions();
      renderFiles();
      renderSafetyNet();
      scatter.build();
      lookup.render();
    }

    doc.querySelectorAll('#lang-filter [data-lang]').forEach(btn => {
      btn.addEventListener('click', () => setLang(btn.getAttribute('data-lang'), { focus: true }));
    });
    if (runnerSummary) {
      $('runner-filter-row').hidden = false;
      Object.entries(RUNNER_LABELS).forEach(([id, label]) => {
        if (id === 'all' || own(runnerSummary, id)) runnerFilter.appendChild(el('option', { value: id, text: label }));
      });
      runnerFilter.addEventListener('change', () => {
        const id = runnerFilter.value;
        state.runner = own(runnerSummary, id) ? id : 'all';
        if (state.runner === 'playwright') state.flag = 'all';
        renderFilterButtons();
        renderRunnerSummary();
        renderTests();
        announce();
      });
    }
    if (!codeAvailable) {
      doc.querySelectorAll('[data-code-coverage]').forEach(section => { section.hidden = true; });
      doc.querySelectorAll('.chip:not([data-filter="all"])').forEach(chip => { chip.hidden = true; });
    }
    doc.querySelectorAll('#spectrum-controls [data-spectrum-mode]').forEach(btn => {
      btn.addEventListener('click', () => { spectrumMode = btn.dataset.spectrumMode; renderSpectrum(); });
    });
    $('search-input').addEventListener('input', () => { state.q = $('search-input').value || ''; renderTests(); });
    doc.querySelectorAll('.chip').forEach(btn => {
      btn.addEventListener('click', () => { state.flag = btn.dataset.filter; state.focusEmpty = true; renderTests(); state.focusEmpty = false; });
    });
    doc.querySelectorAll('th[data-sort]').forEach(th => {
      th.addEventListener('click', () => {
        const col = th.dataset.sort;
        state.sort = state.sort.col === col
          ? { col, dir: -state.sort.dir }
          : { col, dir: col === 'test_id' || col === 'flag' || col === 'lang' ? 1 : -1 };
        renderTests();
      });
    });
    win.addEventListener('hashchange', () => setLang(parseHash(win.location.hash, available), { hash: false }));

    const copyPlaybook = $('copy-playbook-btn');
    copyPlaybook.addEventListener('click', async () => {
      const source = $('agent-instructions');
      const text = (source.innerText || source.textContent).replace(/^Agent Instructions.*?Copy Instructions\s*/s, 'Agent Instructions — Resolving Slow, Overlapping & Flaky Tests\n\n').trim();
      try {
        await win.navigator.clipboard.writeText(text);
        copyPlaybook.textContent = 'Copied!';
        win.setTimeout(() => { copyPlaybook.textContent = 'Copy Instructions'; }, 1500);
      } catch (_) {
        copyPlaybook.textContent = 'Copy unavailable';
      }
    });

    $('history-baseline').addEventListener('change', () => {
      const choice = $('history-baseline').value;
      const next = choice === 'baseline' && pinned ? -1 : Number(choice);
      if ((next === -1 && pinned) || (Number.isInteger(next) && next >= 0 && next < history.length - 1)) {
        baselineIndex = next;
        comparisonView = 'before';
        renderComparison();
        renderSpectrum();
        scatter.build();
      }
    });

    state.lang = parseHash(win.location.hash, available);
    if (!(opts && opts.deferRender === true)) {
      renderHeader();
      renderBanners();
      renderFooter();
      renderRequirements();
      renderDomCoverage();
      renderAll();
    }
    return {
      state, setLang, renderAll,
      units: {
        renderHeader, renderBanners, renderFooter, renderFilterButtons, renderKpis, renderTests,
        renderOverlapNotes, renderComparison, renderRegressions, renderFiles, renderSafetyNet, renderRequirements,
        renderDomCoverage,
        renderScatter: scatter.build, renderLookup: lookup.render, announce, testsLabel,
        emptyMessage, filteredRows, signalBadges, testRow, card, langCards, renderSpectrum,
      },
    };
  }

  root.ViaReport = {
    initReport, parseHash, hashFor, safeLang, bannerText, languageEmptyText, noMatchText, noFlaggedText, scopeLine,
    isFlagged, langOfId, own, LANGS, JS_NO_DENOMINATOR, JS_NO_ASSERTS, OVERLAP_NOTE, JS_OVERLAP_NOTE,
    builders, FLAG_META, SMELL_META, num, signed, reasonText, buildCoverageSpectrum, buildCoverageHistogram,
  };
}(typeof window !== 'undefined' ? window : globalThis));
