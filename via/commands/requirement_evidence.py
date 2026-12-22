"""Reviewed Query and report requirements backed by existing test assertions."""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any

from via.core.untrusted_json import UntrustedJsonError, read_file_under
from via.core.pytest_evidence import MAX_EVIDENCE_SOURCE_BYTES, evidence_revision
from via.db.evidence import TestEvidence
from via.parsers.html_parser import QUERY_DOCUMENT, QUERY_TEMPLATE_PATH, REPORT_DOCUMENT
from via.db.store import DatabaseStore
from via.parsers.js_test_analyzer import analyze_test_file

@dataclass(frozen=True)
class _Mapping:
    runner: str
    path: str
    titles: tuple[str, ...]
    assertion: str
    source: str
    description: str

    @property
    def pytest_id(self) -> str:
        return '::'.join((self.path, *self.titles))


@dataclass(frozen=True)
class _Requirement:
    key: str
    title: str
    sources: tuple[str, ...]
    tests: tuple[_Mapping, ...]


_REQUIREMENTS = (
    _Requirement('query-run-control', 'Query markup declares the Run control', ('via/web/template.py',), (
        _Mapping('pytest', 'tests/unit/test_web_template.py',
                 ('TestHTMLTemplate', 'test_has_run_btn'), 'assert \'id="run-btn"\' in HTML_TEMPLATE',
                 'static-markup', 'Checks the Run control ID in the web template.'),
    )),
    _Requirement('query-run-result', 'Clicking Run renders a matching query result',
                 ('via/web/template.py', 'via/web/static/app.js', 'via/web/api/query.py'), (
        _Mapping('playwright', 'tests/e2e/app.spec.js',
                 ('Query Flow', 'glob query returns matching result card'),
                 "await expect(page.locator('#result-list')).toContainText('Calculator');",
                 'browser', 'Checks the visible query result after running a search.'),
    )),
    _Requirement('report-filter-keyboard', 'The report language filter works by keyboard',
                 ('via/data/report/template.html', 'via/data/report/report.js'), (
        _Mapping('playwright', 'tests/e2e/report.spec.js',
                 ('language filter in a real browser',
                  'is reachable by Tab and operable by Space and Enter, and the hash survives a reload'),
                 r'await expect(button(page, /^Python \(/)).toBeFocused();',
                 'browser', 'Checks Tab focus, Space and Enter selection, and the selection after reload.'),
    )),
    _Requirement('report-filter-focus-ring', 'The focus ring stays inside the report filter button',
                 ('via/data/report/template.html',), (
        _Mapping('pytest', 'tests/unit/test_coverage_report_html.py',
                 ('test_the_language_filter_focus_ring_is_drawn_inside_its_clipping_container',),
                 'assert int(offset.removesuffix("px")) < 0', 'static-css',
                 'Checks the focus-ring offset in the clipped filter CSS.'),
        _Mapping('playwright', 'tests/e2e/report.spec.js',
                 ('language filter in a real browser',
                  'draws the keyboard focus ring inside the toggle, in a colour that contrasts with the button fill (D1)'),
                 'expect(ring).toEqual({ inside: true, visible: true, contrasts: true });',
                 'browser', 'Checks the focus ring geometry, visibility and contrast in Chromium.'),
    )),
)


@dataclass(frozen=True)
class _DOMBinding:
    selector: str
    kind: str = 'assertion'
    marker: str | None = None
    locator: str | None = None

    @property
    def key(self) -> str:
        return f'{QUERY_DOCUMENT}{self.selector}'

    @property
    def unmapped_key(self) -> str:
        return f'{QUERY_DOCUMENT}::unmapped:{self.selector}'


_DOM_BINDINGS = {
    'query-run-control': (_DOMBinding('#run-btn'),),
    'query-run-result': (
        _DOMBinding('#result-list'),
        _DOMBinding('#run-btn', 'interaction', "await page.click('#run-btn');"),
        _DOMBinding(
            '#result-list .result-card', marker='await expect(cards.first()).toBeVisible({ timeout: 3_000 });',
            locator="const cards = page.locator('#result-list .result-card');",
        ),
    ),
}


def _dom_target(store: DatabaseStore, binding: _DOMBinding, revision: str) -> str:
    if binding.selector.startswith('#') and ' ' not in binding.selector:
        target = store.get_dom_id_target(QUERY_DOCUMENT, revision, binding.selector[1:])
        if target:
            return target
    return binding.unmapped_key


def _python_body(source: bytes, titles: tuple[str, ...]) -> tuple[int, int] | None:
    tree = ast.parse(source)
    nodes = tree.body
    if len(titles) == 2:
        classes = [node for node in nodes if isinstance(node, ast.ClassDef) and node.name == titles[0]]
        if len(classes) != 1:
            return None
        nodes = classes[0].body
    matches = [node for node in nodes if isinstance(node, ast.FunctionDef) and node.name == titles[-1]]
    if len(matches) == 1:
        return matches[0].lineno, matches[0].end_lineno or matches[0].lineno
    return None


class _Sources:
    """Read only the reviewed test and target files, once per collection or report."""

    def __init__(self, root: str):
        self.root = root
        self.contents: dict[str, bytes | None] = {}
        self.js_tests: dict[str, dict] = {}

    def read(self, path: str) -> bytes | None:
        if path not in self.contents:
            try:
                self.contents[path] = read_file_under(self.root, path, MAX_EVIDENCE_SOURCE_BYTES)
            except UntrustedJsonError:
                self.contents[path] = None
        return self.contents[path]

    def revision(self, paths: tuple[str, ...]) -> str | None:
        return evidence_revision(paths, self.read)

    def _js_body(self, mapping: _Mapping, source: bytes, *, assertion: bool) -> tuple[int, int] | None:
        if mapping.path not in self.js_tests:
            self.js_tests[mapping.path] = analyze_test_file(mapping.path, source)
        tests = self.js_tests[mapping.path]
        suite, title = mapping.titles[:-1], mapping.titles[-1]
        first = tests.get((suite, title, 1))
        if first and (first.asserts or not assertion) and (suite, title, 2) not in tests:
            return first.body_lines
        return None

    def site(self, mapping: _Mapping, *, assertion: bool = True) -> int | None:
        source = self.read(mapping.path)
        if source is None:
            return None
        try:
            span = (
                _python_body(source, mapping.titles)
                if mapping.runner == 'pytest' else self._js_body(mapping, source, assertion=assertion)
            )
            if span is None:
                return None
            start, end = span
            lines = source.decode().split('\n')
        except (SyntaxError, UnicodeError, ValueError, RecursionError, OSError, RuntimeError):
            return None
        marker = [index for index in range(start, end + 1) if lines[index - 1].strip() == mapping.assertion]
        return marker[0] if len(marker) == 1 else None

    def dom_site(self, mapping: _Mapping, binding: _DOMBinding) -> int | None:
        if binding.locator and self.site(replace(mapping, assertion=binding.locator)) is None:
            return None
        scoped = replace(mapping, assertion=binding.marker) if binding.marker else mapping
        return self.site(scoped, assertion=binding.kind == 'assertion')


def _browser_matches(mapping: _Mapping, details: dict | None) -> bool:
    return isinstance(details, dict) and details.get('spec_path') == mapping.path and (
        details.get('title_path') == list(mapping.titles)
    )


def _browser_run_key(event: dict) -> str:
    return f"{event['started_at']}:{event['digest']}"


def requirement_revision_plan(root: str, runner: str) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """Find reviewed source and target paths that can be fingerprinted at launch."""
    sources = _Sources(root)
    revisions = {}
    plan = {}
    for req in _REQUIREMENTS:
        mappings = [mapping for mapping in req.tests if mapping.runner == runner]
        for mapping in mappings:
            source = sources.revision((mapping.path,))
            target = sources.revision(req.sources)
            if source and target:
                revisions[req.key] = target
                revisions[mapping.path] = source
                plan[req.key] = req.sources
                plan[mapping.path] = (mapping.path,)
    return plan, revisions


def capture_requirement_revisions(root: str, runner: str) -> dict[str, str]:
    """Fingerprint reviewed source and target paths before starting a managed run."""
    return requirement_revision_plan(root, runner)[1]


def _record(
    store: DatabaseStore, sources: _Sources, requirement: _Requirement, mapping: _Mapping,
    test_id: str, run_key: str, status: str, *, revisions: dict, expected_failure: bool,
    attempt: int = -1, flaky: bool = False, assertion_passed: bool = True,
) -> None:
    target_revision = sources.revision(requirement.sources)
    if target_revision is None or revisions.get(requirement.key) != target_revision:
        return
    source_revision = sources.revision((mapping.path,))
    if source_revision is None or revisions.get(mapping.path) != source_revision:
        return
    assertion_result = 'passed' if status == 'pass' and assertion_passed and not expected_failure else 'unverified'
    line = sources.site(mapping)
    candidates = [('requirement', requirement.key, 'assertion', line)]
    if bindings := _DOM_BINDINGS.get(requirement.key):
        document_revision = sources.revision((QUERY_TEMPLATE_PATH,))
        if document_revision:
            candidates.extend((
                'element', _dom_target(store, binding, document_revision), binding.kind,
                sources.dom_site(mapping, binding) if binding.marker else line,
            ) for binding in bindings)
    for target_kind, key, kind, site in candidates:
        if site is None:
            continue
        store.get_or_create_test_symbol(
            test_id, 'python' if mapping.runner == 'pytest' else 'javascript', mapping.runner,
        )
        store.record_test_evidence(TestEvidence(
            mapping.runner, test_id, target_kind, key, target_revision,
            kind, mapping.source, mapping.path, site, source_revision, run_key, attempt,
            'complete', status, assertion_result if kind == 'assertion' else 'unverified', expected_failure, flaky,
        ))


def record_pytest_requirements(store: DatabaseStore, results: dict[str, dict]) -> None:
    """Record reviewed pytest assertions inside the result import transaction."""
    sources = _Sources(store.index_root)
    for req in _REQUIREMENTS:
        for mapping in req.tests:
            if mapping.runner != 'pytest' or mapping.pytest_id not in results:
                continue
            test_id = mapping.pytest_id
            row = results[test_id]
            revisions = row.get('evidence_revisions')
            if row.get('evidence_complete') is not True or not isinstance(revisions, dict):
                continue
            _record(
                store, sources, req, mapping, test_id, row['last_run_at'], row['status'],
                revisions=revisions,
                expected_failure=row.get('expected_failure') is not False,
            )


def record_playwright_requirements(
    store: DatabaseStore, results: list[dict], event: dict, revisions: dict[str, str],
) -> None:
    """Record reviewed browser assertions for a validated complete Playwright capture."""
    sources = _Sources(store.index_root)
    run_key = _browser_run_key(event)
    for req in _REQUIREMENTS:
        for mapping in req.tests:
            if mapping.runner != 'playwright':
                continue
            for row in results:
                details = row['details']
                if not _browser_matches(mapping, details):
                    continue
                attempts = details['attempts']
                attempt = attempts[-1]['retry'] if attempts else -1
                _record(
                    store, sources, req, mapping, row['test_id'], run_key, row['status'],
                    revisions=revisions, expected_failure=details['expected_status'] != 'passed',
                    attempt=attempt, flaky=details['outcome'] == 'flaky',
                    assertion_passed=details['final_status'] == 'passed',
                )


def _report_test(
    mapping: _Mapping, line: int, outcome: dict, proofs: list[TestEvidence],
    source_revision: str | None, target_revision: str | None, run_key: str | None,
) -> dict[str, Any]:
    test_id = outcome.get('test_id')
    sites = [proof for proof in proofs if (
        proof.runner == mapping.runner and proof.test_id == test_id and proof.source == mapping.source
        and proof.source_path == mapping.path and proof.evidence_kind == 'assertion'
    )]
    current = next((proof for proof in sites if (
        proof.source_line == line and proof.source_revision == source_revision
        and proof.target_revision == target_revision and proof.run_key == run_key
        and proof.test_result == outcome.get('status')
    )), None)
    verified = bool(current and current.verifies_assertion())
    failed = bool(current and current.capture_scope == 'complete'
                  and not current.expected_failure and current.test_result in ('fail', 'error'))
    return {
        'test_id': test_id, 'runner': mapping.runner, 'path': mapping.path,
        'title': ' › '.join(mapping.titles), 'line': line, 'assertion': mapping.description,
        'status': 'verified' if verified else 'failed' if failed else 'not-run',
        'assertion_result': current.assertion_result if current else 'unverified',
        'stale': bool(sites and current is None), 'flaky': bool(current and current.flaky),
        'current': current is not None,
    }


def _browser_evidence_run(store: DatabaseStore, stale_runners: frozenset[str]) -> str | None:
    capture = store.get_runner_capture('playwright')
    published = capture.get('published', {})
    if ('playwright' not in stale_runners and published and capture.get('latest') == published
            and published.get('status') == 'complete' and published.get('evidence_attested') is True):
        return _browser_run_key(published)
    return None


def _pytest_evidence_run(row: dict, stale_runners: frozenset[str]) -> str | None:
    attested = (row.get('details') or {}).get('requirements_attested') is True
    return row.get('last_run_at') if attested and 'pytest' not in stale_runners else None


def build_requirement_results(
    store: DatabaseStore, *, stale_runners: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Summarize the reviewed requirements without creating or rewriting evidence."""
    sources = _Sources(store.index_root)
    if not any(sources.read(req.sources[0]) is not None for req in _REQUIREMENTS):
        return {}
    browser = store.get_runner_test_runs('playwright')
    browser_key = _browser_evidence_run(store, stale_runners)
    items = []
    counts = Counter({'verified': 0, 'failed': 0, 'not-run': 0, 'missing-test': 0})
    for req in _REQUIREMENTS:
        revision = sources.revision(req.sources)
        proofs = store.get_test_evidence('requirement', req.key)
        tests = []
        for mapping in req.tests:
            line = sources.site(mapping)
            if line is None:
                continue
            source_revision = sources.revision((mapping.path,))
            if mapping.runner == 'pytest':
                row = store.get_test_run(mapping.pytest_id, include_details=True) or {}
                key = _pytest_evidence_run(row, stale_runners)
                tests.append(_report_test(mapping, line, row or {'test_id': mapping.pytest_id},
                                          proofs, source_revision, revision, key))
            else:
                rows = [row for row in browser if _browser_matches(mapping, row['details'])]
                old_ids = {proof.test_id for proof in proofs if (
                    proof.runner == mapping.runner and proof.source_path == mapping.path
                )}
                for row in rows or [{'test_id': test_id} for test_id in sorted(old_ids)] or [{}]:
                    tests.append(_report_test(mapping, line, row, proofs, source_revision, revision, browser_key))
        statuses = {test['status'] for test in tests}
        status = next((value for value in ('failed', 'verified', 'not-run') if value in statuses), 'missing-test')
        counts[status] += 1
        items.append({'id': req.key, 'title': req.title, 'status': status, 'tests': tests,
                      'source': req.sources[0]})
    return {'items': items, 'counts': dict(counts)}


def _dom_evidence(
    store: DatabaseStore, sources: _Sources, revision: str, stale_runners: frozenset[str],
) -> list[dict]:
    evidence = []
    seen = set()
    browser_key = _browser_evidence_run(store, stale_runners)
    browser = store.get_runner_test_runs('playwright')
    for req in _REQUIREMENTS:
        if not (bindings := _DOM_BINDINGS.get(req.key)):
            continue
        target_revision = sources.revision(req.sources)
        for mapping in req.tests:
            source_revision = sources.revision((mapping.path,))
            if mapping.runner == 'pytest':
                row = store.get_test_run(mapping.pytest_id, include_details=True) or {}
                tests = {mapping.pytest_id: row}
                run_key = _pytest_evidence_run(row, stale_runners)
            else:
                tests = {row['test_id']: row for row in browser if _browser_matches(mapping, row['details'])}
                run_key = browser_key
            for binding in bindings:
                line = sources.dom_site(mapping, binding)
                target = _dom_target(store, binding, revision)
                proofs = [*store.get_test_evidence('element', binding.key),
                          *store.get_test_evidence('element', binding.unmapped_key)]
                for proof in proofs:
                    if (proof.runner != mapping.runner or proof.source_path != mapping.path
                            or proof.source != mapping.source or proof.evidence_kind != binding.kind):
                        continue
                    fresh = (proof.run_key == run_key and proof.source_revision == source_revision
                             and proof.target_revision == target_revision and proof.source_line == line
                             and proof.test_result == tests.get(proof.test_id, {}).get('status'))
                    if not fresh or proof.target_key not in (target, binding.unmapped_key):
                        status = 'stale'
                    elif proof.target_key == binding.unmapped_key:
                        status = 'unmapped'
                    elif proof.verifies_assertion():
                        status = 'asserted'
                    elif (proof.evidence_kind == 'interaction' and proof.test_result == 'pass'
                          and not proof.expected_failure):
                        status = 'interaction'
                    else:
                        status = 'unverified'
                    identity = (binding.selector, proof.evidence_kind, proof.test_id, status)
                    if identity in seen:
                        continue
                    seen.add(identity)
                    evidence.append({
                        'selector': binding.selector, 'target': proof.target_key, 'kind': proof.evidence_kind,
                        'runner': proof.runner, 'test_id': proof.test_id, 'title': ' › '.join(mapping.titles),
                        'path': proof.source_path, 'line': proof.source_line, 'status': status, 'current': fresh,
                    })
    return evidence


def build_dom_coverage(store: DatabaseStore, *, stale_runners: frozenset[str] = frozenset()) -> dict:
    """Report the eligible source inventory separately from observed test behavior."""
    sources = _Sources(store.index_root)
    pages = []
    for document, path, title in (
        (QUERY_DOCUMENT, QUERY_TEMPLATE_PATH, 'Query page'),
        (REPORT_DOCUMENT, REPORT_DOCUMENT, 'Test quality report'),
    ):
        revision = sources.revision((path,))
        indexed = store.get_dom_inventory(document)
        if revision is None and indexed is None:
            continue
        current = revision is not None and indexed and indexed['revision'] == revision
        page = {'document': document, 'path': path, 'title': title, 'status': 'unavailable'}
        if current:
            elements = indexed['elements']
            evidence = _dom_evidence(store, sources, revision, stale_runners) if document == QUERY_DOCUMENT else []
            asserted = {item['target'] for item in evidence if item['status'] == 'asserted'}
            for row in elements:
                row['control'] = bool(row['control'])
                row['asserted'] = row['target_key'] in asserted
            controls = [row for row in elements if row['control']]
            page.update(status='available' if elements else 'empty', eligible=len(elements),
                        asserted=sum(row['asserted'] for row in elements), elements=elements, evidence=evidence,
                        controls={'eligible': len(controls), 'asserted': sum(row['asserted'] for row in controls)})
        pages.append(page)
    return {'pages': pages} if pages else {}


def project_assertion_coverage(projection: dict, cases: list[dict], requirements: dict, dom: dict) -> None:
    """Translate reviewed assertion records for the shared target projection."""
    from .coverage_projection import AssertionPolicy, add_assertion_facets

    items = requirements.get('items', [])
    reviewed_runners = {test['runner'] for row in items for test in row['tests'] if test['current']}
    active_dom_runners = {entry['runner'] for page in dom.get('pages', []) for entry in page.get('evidence', [])
                          if entry['current']}
    documents = []
    for page in dom.get('pages', []):
        available_runners = {row['runner'] for row in page.get('evidence', []) if row['current']}
        for controls in (False, True):
            source_id = page['document'] + ('::controls' if controls else '')
            elements = [{'key': row['target_key'], 'label': f"{row['tag']} {row['name']}" if row['name'] != row['tag']
                         else row['tag'], 'path': page['path'], 'line': row['line']}
                        for row in page.get('elements', []) if not controls or row['control']]
            eligible = {row['key'] for row in elements}
            documents.append({'id': source_id, 'label': page['title'] + (' · Controls only' if controls else ''),
                              'available': page['status'] != 'unavailable', 'targets': elements,
                              'all_runners_available': bool(reviewed_runners or active_dom_runners),
                              'available_runners': available_runners,
                              'evidence': [row for row in page.get('evidence', [])
                                           if not controls or row['target'] in eligible]})
    add_assertion_facets(projection, cases, 'elements', documents, AssertionPolicy('asserted'))
    if items:
        reviewed = [{'id': 'reviewed', 'label': 'Reviewed requirements', 'available': True,
                     'available_runners': reviewed_runners, 'all_runners_available': bool(reviewed_runners),
                     'targets': [{'key': row['id'], 'label': row['title'], 'path': row['source']} for row in items],
                     'evidence': [{**test, 'target': row['id']} for row in items for test in row['tests']]}]
        add_assertion_facets(projection, cases, 'requirements', reviewed,
                             AssertionPolicy('verified', frozenset({'failed'})))
