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
  const LANG_NAME = { python: 'Python', javascript: 'JavaScript' };
  const RUNNER_LABELS = { all: 'All runners', pytest: 'pytest', vitest: 'Vitest', playwright: 'Playwright' };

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
    tautology: { label: 'TAUTOLOGY', cls: 'b-zero' },
    'swallowed-assert': { label: 'SWALLOWED', cls: 'b-zero' },
    'broad-raises': { label: 'BROAD RAISES', cls: 'b-low' },
    'no-asserts': { label: 'NO ASSERTS', cls: 'b-low' },
    'conditional-only': { label: 'LOOP/IF ONLY', cls: 'b-red' },
    'mock-only-asserts': { label: 'MOCK ASSERTS', cls: 'b-smell' },
    'no-matcher': { label: 'NO MATCHER', cls: 'b-low' },
    'not-throw-only': { label: 'NOT-THROW ONLY', cls: 'b-low' },
  };

  // ---- pure helpers (unit-tested) ------------------------------------------------------------

  /** Own-property lookup: a payload string such as `constructor` must not reach an inherited member. */
  const own = (table, key) => (table && typeof key === 'string' && Object.hasOwn(table, key) ? table[key] : undefined);

  const num = (v, d) => (Number.isFinite(Number(v)) && v !== null ? Number(v).toFixed(d) : '—');
  const signed = (n, unit) => `${n > 0 ? '+' : ''}${n}${unit || ''}`;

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

  function initReport(DATA, doc, win, opts) {
    const { el, svg, badge } = builders(doc);
    const $ = id => doc.getElementById(id);
    const model = DATA.coverage_projection;
    const tests = (DATA.tests || []).map((test, i) => {
      const normalized = model.cases?.[i];
      return normalized ? { ...test, runner: normalized[0], outcome_label: normalized[1] } : test;
    });
    const targets = model.targets;
    const table = $('tests-tbody');
    const runner = $('runner-filter');
    const source = $('coverage-source');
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
    const state = { runner: 'all', lang: 'all', source: 'captured', mode: 'coverage',
      q: '', flag: 'all', maxRows: 80, baseline: null, graph: 'after', sort: 'dur', reverse: true,
      target: null, targetCase: null };
    const scopes = () => model.sources;
    const selections = model.selections;
    const decoded = new Map();
    const runs = (DATA.coverage?.history?.runs || []).slice(0, -1);
    const pinned = DATA.coverage?.baseline?.snapshot;
    const current = () => {
      const choice = ['symbols', state.runner, state.lang, state.source].join('|');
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
      state.runner = model.runners.includes(params.get('runner')) ? params.get('runner') : 'all';
      state.lang = model.languages.includes(params.get('lang')) ? params.get('lang') : 'all';
      state.source = scopes().some(item => item.id === params.get('source')) ? params.get('source') : scopes()[0]?.id;
    }

    function writeSelection() {
      const params = new win.URLSearchParams();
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
      if (view.availability === 'empty') return 'No eligible targets';
      if (view.percentage == null) return `${view.eligible} eligible · ${view.availability === 'stale' ? 'Stale capture' : 'Coverage unavailable'}`;
      const unavailable = view.eligible - view.measured;
      return `${view.covered} of ${view.measured} covered (${view.percentage}%)`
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
      const inventory = targets.symbols;
      const measured = new Set(view.measured_targets);
      const covered = new Set(view.covered_targets);
      const search = $('sym-search').value.trim().toLowerCase();
      const caseMap = new Map(view.tests.map(row => [row.index, row]));
      const mode = $('coverage-target-status').value;
      const details = $('coverage-test-lookup');
      details.hidden = state.targetCase == null;
      text('coverage-test-label', state.targetCase == null ? '' : `Targets for ${caseLabel(tests[state.targetCase])}`);
      const matches = view.targets.filter(index => {
        const row = inventory[index];
        if (!row || !`${row.path}:${row.label}`.toLowerCase().includes(search)) return false;
        if (state.targetCase != null && !row.tests.includes(state.targetCase)) return false;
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
      text('sym-summary', target ? `${target.path}${target.line ? ':' + target.line : ''} · ${target.label}` : 'No matching targets');
      const rows = [];
      if (target) {
        for (const index of target.tests) {
          if (state.targetCase != null && index !== state.targetCase) continue;
          const observation = caseMap.get(index);
          if (!observation || observation.coverage_status !== 'measured') continue;
          rows.push(cells([tests[index].runner, testLink(index), tests[index].dur, observation.covered, tests[index].asserts]));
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
      table.replaceChildren(...shown.map(row => {
        const test = tests[row.index];
        const flag = own(FLAG_META, row.flag);
        const status = row.coverage_status === 'measured' ? flag?.label || test.outcome_label || test.status
          : test.outcome_label || test.status;
        const name = el('div', {}, el('span', { class: 'mono', text: caseLabel(test) }),
          el('div', { class: 'peer-hint', text: `${test.runner} · ${test.file}`
            + (row.coverage_status && row.coverage_status !== 'measured' ? ` · Coverage ${row.coverage_status}` : '') }),
          test.smell_detail ? el('div', { class: 'peer-hint', text: `smell: ${test.smell_detail}` }) : null,
          row.peer != null ? el('div', {}, 'Faster peer: ', testLink(row.peer)) : null);
        const signals = el('div', {}, badge(status, flag?.cls || 'b-neutral'), ...(test.smells || []).map(code => {
          const smell = own(SMELL_META, code) || { label: String(code).toUpperCase(), cls: 'b-smell' };
          return el('div', { style: 'margin-top:3px' }, badge(smell.label, smell.cls));
        }));
        if (row.covered) {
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
        return cells([signals, test.lang, name, test.dur,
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
      return [...runs].reverse().find(run => own(run.projection?.selections, choice)?.comparison === view.comparison) || runs.at(-1);
    }

    function renderComparison(choice, view) {
      const previous = historical(choice, view);
      const before = own(previous?.projection?.selections, choice);
      const compatible = before?.comparison === view.comparison;
      const beforeControl = $('history-baseline');
      const selectedIndex = runs.indexOf(previous);
      beforeControl.replaceChildren(...(pinned ? [option('baseline', 'Checked-in baseline')] : []),
        ...runs.map((run, index) => option(String(index), run.recorded_at || `Retained run ${index + 1}`)));
      if (previous) beforeControl.value = previous === pinned ? 'baseline' : String(selectedIndex);
      const hasHistory = Boolean(pinned || runs.length);
      $('history-controls').hidden = !hasHistory;
      beforeControl.parentElement.hidden = !hasHistory;
      text('history-after', `After: ${DATA.generated_at || 'Latest capture'}`);
      text('history-caveat', 'Comparison uses the selected source scope, runners and metric policy.');
      text('ba-meta', compatible ? 'Comparable scope' : previous
        ? 'Before unavailable for this selection or measurement policy'
        : 'First capture for this selection');
      $('before-after-card').style.display = '';
      const fields = [['Coverage (%)', before?.percentage, view.percentage], ['Covered targets', before?.covered, view.covered],
        ['Eligible targets', before?.eligible, view.eligible], ['Tests', before?.totals?.tests, view.totals.tests],
        ['Duration (s)', before?.totals?.duration, view.totals.duration],
        ['Flagged', before?.totals?.flagged, view.totals.flagged]];
      $('ba-metrics-tbody').replaceChildren(...fields.map(([label, oldValue, value]) => cells([
        label, compatible ? oldValue : null, value,
        compatible && Number.isFinite(oldValue) && Number.isFinite(value) ? signed(Number((value - oldValue).toFixed(2)), '') : null,
      ])));
      const trend = [...runs.map(run => ({ date: run.recorded_at, value: own(run.projection?.selections, choice) })),
        { date: DATA.generated_at, value: view }].filter(row => row.value?.comparison === view.comparison);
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
      const immediate = own(runs.at(-1)?.projection?.selections, choice);
      const beforeFiles = immediate?.comparison === view.comparison && immediate.files;
      const fileDeltas = beforeFiles ? (view.files || []).filter(row => Object.hasOwn(beforeFiles, row.path)).map(row =>
        [row.path, beforeFiles[row.path], row.dur, Number((row.dur - beforeFiles[row.path]).toFixed(2))]) : [];
      fileDeltas.sort((a, b) => Math.abs(b[3]) - Math.abs(a[3]));
      $('ba-files-tbody').replaceChildren(...(fileDeltas.length ? fileDeltas.slice(0, 12).map(row => cells(row))
        : [cells([beforeFiles ? 'No shared test files' : 'Comparable per-file history unavailable'])]));
      const inventory = targets.symbols;
      const afterCovered = new Set(view.covered_targets.map(index => inventory[index].key));
      const currentTargets = new Set(view.measured_targets.map(index => inventory[index].key));
      const earlierCovered = new Set(Array.isArray(immediate?.covered_targets) ? immediate.covered_targets : []);
      const earlierTargets = new Set(Array.isArray(immediate?.targets) ? immediate.targets : []);
      const graph = immediate?.comparison === view.comparison && Array.isArray(immediate.targets) && Array.isArray(immediate.covered_targets)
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
      const slowThresholds = new Map();
      for (const scope of view.scopes) {
        if (Number.isFinite(scope.threshold)) {
          slowThresholds.set(scope.threshold, [...(slowThresholds.get(scope.threshold) || []), RUNNER_LABELS[scope.runner] || scope.runner]);
        }
      }
      // The axis reaches a decade past every slow threshold so the zone always has width, even when no test is slow.
      const maxDuration = Math.log1p(1000 * Math.max(0.01, ...view.scatter.map(p => p.duration),
        ...(earlier?.scatter || []).map(p => p[1]), ...[...slowThresholds.keys()].map(threshold => 10 * threshold)));
      const maxCovered = Math.max(1, ...view.scatter.map(p => p.covered), ...(earlier?.scatter || []).map(p => p[2]));
      const xOf = seconds => 48 + 624 * Math.log1p(1000 * seconds) / maxDuration;
      const yOf = covered => 236 - 208 * covered / maxCovered;
      // The region classify_test calls slow + low: from the slow threshold rightwards, below the low-coverage boundary.
      const slowLowZone = (threshold, runners, row) => {
        const first = Math.log1p(1000 * threshold);
        const edge = Array.from({ length: 49 }, (_, step) => {
          const seconds = Math.expm1(first + (maxDuration - first) * step / 48) / 1000;
          const low = Math.max(model.low_coverage.symbols, model.low_coverage.per_second * seconds);
          return [xOf(seconds), yOf(Math.min(maxCovered, low))];
        });
        const outline = [[xOf(threshold), yOf(0)], ...edge, [edge.at(-1)[0], yOf(0)]];
        return [
          svg('polygon', { points: outline.map(point => point.join(',')).join(' '), fill: 'rgba(239,68,68,0.10)',
            stroke: 'rgba(239,68,68,0.6)', 'stroke-dasharray': '4,3', 'data-zone': runners.join(' / ') }),
          svg('text', { x: edge.at(-1)[0] - 4, y: Math.min(232, edge.at(-1)[1] - 4) - 12 * row, 'text-anchor': 'end',
            'font-size': 10, fill: '#ef4444' }, `${runners.join(' / ')}: slow + low coverage (≥${threshold}s)`),
        ];
      };
      graph.appendChild(svg('path', { d: 'M48 18V236H690', stroke: 'currentColor', fill: 'none' }));
      [...slowThresholds].forEach(([threshold, runners], row) => slowLowZone(threshold, runners, row)
        .forEach(node => graph.appendChild(node)));
      [0.001, 0.01, 0.1, 1, 10, 100, 1000].filter(seconds => xOf(seconds) <= 690).forEach(seconds => {
        graph.appendChild(svg('line', { x1: xOf(seconds), y1: 236, x2: xOf(seconds), y2: 240, stroke: 'currentColor' }));
        graph.appendChild(svg('text', { x: xOf(seconds), y: 251, 'text-anchor': 'middle', 'font-size': 9, fill: 'currentColor', 'data-tick': '' },
          seconds < 1 ? `${seconds * 1000}ms` : `${seconds}s`));
      });
      graph.appendChild(svg('text', { x: 390, y: 265, 'text-anchor': 'middle', fill: 'currentColor' }, 'Recorded duration (log scale)'));
      graph.appendChild(svg('text', { x: 14, y: 26, fill: 'currentColor' }, maxCovered));
      graph.appendChild(svg('text', { x: 21, y: 236, fill: 'currentColor' }, '0'));
      const locations = [];
      for (const point of points) {
        const duration = historyPoints ? point[1] : point.duration;
        const covered = historyPoints ? point[2] : point.covered;
        const flag = historyPoints ? point[3] : point.flag;
        const label = historyPoints ? historicalName(point[0]) : caseLabel(tests[point.index]);
        const style = own(FLAG_META, flag) || FLAG_META.ok;
        const x = xOf(duration);
        const y = yOf(covered);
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
      runner.value = state.runner;
      source.replaceChildren(...scopes().map(scope => option(scope.id, scope.label)));
      source.value = state.source;
      $('lang-filter-row').hidden = model.languages.length < 2;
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
        + (policies.size === 1 ? ` · Slow threshold ${[...policies][0]}s` : ''));
      $('overlap-note').hidden = true;
      const previous = renderComparison(choice, view);
      for (const [id, dimension, value] of [
        ['scatter-mode-toggle', 'mode', state.graph], ['spectrum-controls', 'spectrumMode', state.mode],
      ]) {
        $(id).querySelectorAll('button').forEach(button => {
          const selected = button.dataset[dimension] === value;
          button.classList.toggle('active', selected);
          button.setAttribute('aria-pressed', String(selected));
        });
      }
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
    auditCard.after(coverageSection);
    coverageSection.appendChild(lookup);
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
    $('copy-playbook-btn').addEventListener('click', async event => {
      try {
        await win.navigator.clipboard.writeText($('agent-instructions').textContent);
        event.target.textContent = 'Copied!';
      } catch {
        event.target.textContent = 'Copy unavailable';
      }
    });
    runner.replaceChildren(option('all', 'All runners'), ...model.runners.map(id => option(id, RUNNER_LABELS[id] || id)));
    if (pinned) state.baseline = 'baseline';
    const choose = fn => { fn(); state.target = null; state.targetCase = null; state.maxRows = 80; writeSelection(); renderAll(); };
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

  root.ViaReport = { initReport, own, builders, FLAG_META, num, signed };
}(typeof window !== 'undefined' ? window : globalThis));
