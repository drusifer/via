"""Real Vitest capture -> `import_js_contexts`: the harness and the importer agree on what a test covered.

The project owner runs Vitest with via's setup file; here `run_vitest` stands in for that run so the
contract between the capture files and the importer is checked end to end (needs node and Vitest).
"""

import json
from pathlib import Path

import pytest

from tests.coverage_projects import NODE_AVAILABLE, copy_project, link_vitest_modules
from tests.js_vitest_run import run_vitest
from tests.unit.test_coverage_import_js import db, edges, runs
from tests.via_runner import run_via
from via.commands.capture_install import generate_files
from via.commands.coverage_js_import import import_js_contexts
from via.core.constants import EXIT_SUCCESS

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")

JS_ONLY_EDGES = {
    ("tests/math.test.ts::math > add > adds two numbers", "add"),
    ("tests/math.test.ts::math > add > works", "add"),
    ("tests/math.test.ts::math > add > works#2", "add"),
    ("tests/math.test.ts::math > add > adds 1 and 1", "add"),
    ("tests/math.test.ts::math > add > adds 2 and 3", "add"),
    ("tests/math.test.ts::math > clamp > clamps below the lower bound", "clamp"),
    ("tests/math.test.ts::math > clamp > deliberately fails", "clamp"),
    ("tests/Greeting.test.tsx::Greeting > greets Ada", "Greeting"),
    ("tests/Greeting.test.tsx::Greeting > greets Ada", "h"),
    ("tests/Greeting.test.tsx::Greeting > greets Grace", "Greeting"),
    ("tests/Greeting.test.tsx::Greeting > greets Grace", "h"),
    ("tests/Greeting.test.tsx::Greeting > creates an element for the component", "h"),
}


def capture_and_import(root) -> int:
    """Index the project, run Vitest with the capture setup, then import what it wrote."""
    assert run_via(root, "index", ".").returncode == 0
    run_vitest(Path(root))
    return import_js_contexts(str(root))


def write_vitest_project(root: Path, files: dict) -> None:
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "package.json").write_text(json.dumps({"type": "module", "devDependencies": {"vitest": "^5"}}))
    (root / "vitest.config.js").write_text(
        "export default { test: { include: ['tests/**/*.test.js'], setupFiles: ['./.via/js/via_vitest_setup.mjs'] } };\n"
    )
    generate_files(str(root))
    for name, text in files.items():
        (root / name).write_text(text)
    link_vitest_modules(root)


def test_real_js_only_capture_imports_tests_edges_and_statuses(tmp_path):
    project = copy_project("js_only", tmp_path, link_node_modules=True)

    assert capture_and_import(project) == EXIT_SUCCESS

    assert set(edges(project)) == JS_ONLY_EDGES
    statuses = runs(project)
    assert len(statuses) == 11
    assert statuses["tests/math.test.ts::math > clamp > deliberately fails"][0] == "fail"
    assert statuses["tests/math.test.ts::math > clamp > clamps above the upper bound"][0] == "skip"
    assert sorted(s for s, _ in statuses.values()).count("pass") == 9
    assert "neverCalled" not in {s for _, s in edges(project)}


def test_real_capture_in_a_subdirectory_imports_project_relative_edges(tmp_path):
    project = copy_project("mixed", tmp_path)
    link_vitest_modules(project / "web")

    assert capture_and_import(project) == EXIT_SUCCESS

    js_runs = runs(project, "javascript")
    assert len(js_runs) == 11
    assert not any(".py::" in test_id for test_id in js_runs)
    js_edges = {(t, s) for t, s in edges(project) if ".py::" not in t}
    assert ("web/tests/math.test.ts::math > add > works", "add") in js_edges
    assert {s for _, s in js_edges} == {"add", "clamp", "Greeting", "h"}
    with db(project) as conn:
        languages = dict(conn.execute("SELECT language, COUNT(*) FROM symbols WHERE symbol_type = 'test' GROUP BY language"))
    assert languages.get("javascript", 0) > 0


def test_real_capture_links_expression_bodied_arrows(tmp_path):
    root = tmp_path / "app"
    write_vitest_project(root, {
        "src/lib.js": (
            "export const $ = (id) => id + 1;\n"
            "export const multi = (n) =>\n"
            "  n * 2;\n"
            "export const never = (n) => n;\n"
        ),
        "src/lib2.ts": "export const multiExpr = (a: number) =>\n  a *\n  3;\n",
        "tests/lib.test.js": (
            "import { it } from 'vitest';\nimport { $, multi } from '../src/lib.js';\nimport { multiExpr } from '../src/lib2.ts';\n"
            "it('a', () => { $(1); });\nit('b', () => { $(2); multi(1); });\nit('c', () => { $(3); });\n"
            "it('d', () => {});\nit('e', () => { multiExpr(2); });\n"
        ),
    })

    assert capture_and_import(root) == EXIT_SUCCESS

    assert edges(root) == [
        ("tests/lib.test.js::a", "$"),
        ("tests/lib.test.js::b", "$"),
        ("tests/lib.test.js::b", "multi"),
        ("tests/lib.test.js::c", "$"),
        ("tests/lib.test.js::e", "multiExpr"),
    ]


def test_real_capture_links_an_iife_module_that_used_to_have_no_symbols(tmp_path):
    root = tmp_path / "app"
    write_vitest_project(root, {
        "src/mod.js": (
            "(function (root) {\n"
            "  function used() {\n"
            "    return 1;\n"
            "  }\n"
            "  function unused() {\n"
            "    return 2;\n"
            "  }\n"
            "  const api = {\n"
            "    go() {\n"
            "      return used();\n"
            "    },\n"
            "  };\n"
            "  root.modApi = api;\n"
            "})(globalThis);\n"
        ),
        "tests/mod.test.js": (
            "import { it } from 'vitest';\nimport '../src/mod.js';\n"
            "it('goes', () => { globalThis.modApi.go(); });\n"
        ),
    })

    assert capture_and_import(root) == EXIT_SUCCESS

    covered = {symbol for _, symbol in edges(root)}
    assert {"go", "used", "api"} <= covered  # was empty: the whole file used to have no symbols
    assert "unused" not in covered
