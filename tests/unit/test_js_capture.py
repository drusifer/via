"""Per-test JS capture against real Vitest (Task 2.1; C5, C9b, C12, C13, C14 data side).

Runs the setup file `via install` generated (listed in each project's own Vitest config) on the named
fixture projects and on small tmp projects. Requires node and the repo's vitest (skipped otherwise).
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import via
from tests.coverage_projects import NODE_AVAILABLE, copy_project, link_vitest_modules
from via.commands import js_runner
from via.commands.capture_install import GENERATED_FILES, generate_files
from via.commands.js_runner import plan_javascript, run_vitest

DATA_DIR = Path(via.__file__).resolve().parent / "data" / "js"
SETUP_LINE = "./.via/js/via_vitest_setup.mjs"

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")


def read_records(root):
    """All per-test records written by the workers, keyed by test id."""
    records = {}
    for path in sorted((Path(root) / ".via" / "js" / "cov").glob("*.json")):
        for record in json.loads(path.read_text())["tests"]:
            assert record["test_id"] not in records, record["test_id"]
            records[record["test_id"]] = record
    return records


def capture(root, **kwargs):
    plan = plan_javascript(root)
    assert plan.runnable, plan.not_runnable
    return run_vitest(Path(root), plan, **kwargs)


@pytest.fixture(scope="module")
def js_only(tmp_path_factory):
    project = copy_project("js_only", tmp_path_factory.mktemp("js_only"), link_node_modules=True)
    result = capture(project)
    return project, result, read_records(project)


# --- the js_only fixture (status, lines, ids) ---------------------------------------------------

def test_run_succeeds_with_a_failing_test_and_reports_counts(js_only):
    _, result, records = js_only

    assert result.ok and result.exit_code == 1  # exit 1 == a test failed, which is still analysable
    assert result.tests_ran == len(records) == 11


def test_failing_and_skipped_tests_are_recorded_with_status(js_only):
    _, _, records = js_only

    statuses = {tid: rec["status"] for tid, rec in records.items()}
    assert statuses["tests/math.test.ts::math > clamp > deliberately fails"] == "fail"
    assert statuses["tests/math.test.ts::math > clamp > clamps above the upper bound"] == "skip"
    assert sorted(statuses.values()).count("pass") == 9
    assert records["tests/math.test.ts::math > clamp > clamps above the upper bound"]["lines"] == {}


def test_a_failing_test_still_carries_its_line_set(js_only):
    _, _, records = js_only

    assert records["tests/math.test.ts::math > clamp > deliberately fails"]["lines"]["src/math.ts"] == [5, 6, 9, 12, 13]


def test_typescript_lines_are_source_lines_not_transformed_lines(js_only):
    _, _, records = js_only

    # `add` is lines 1-3 of src/math.ts; the SSR transform shifts V8's own line numbers.
    assert records["tests/math.test.ts::math > add > adds two numbers"]["lines"] == {"src/math.ts": [1, 2, 3]}
    assert records["tests/math.test.ts::math > clamp > clamps below the lower bound"]["lines"]["src/math.ts"] == [
        5, 6, 7, 8, 13,
    ]


def test_tsx_component_lines_are_recorded(js_only):
    _, _, records = js_only

    lines = records["tests/Greeting.test.tsx::Greeting > greets Ada"]["lines"]
    assert "src/Greeting.tsx" in lines and "src/h.ts" in lines


def test_duplicate_titles_get_declaration_order_suffixes_and_it_each_ids_are_stable(js_only):
    _, _, records = js_only

    assert "tests/math.test.ts::math > add > works" in records
    assert "tests/math.test.ts::math > add > works#2" in records
    assert "tests/math.test.ts::math > add > works#3" not in records
    assert "tests/math.test.ts::math > add > adds 1 and 1" in records
    assert "tests/math.test.ts::math > add > adds 2 and 3" in records
    assert "tests/Greeting.test.tsx::Greeting > greets Grace" in records


def test_ids_are_identical_across_runs(js_only):
    project, _, first = js_only

    again = capture(project)

    assert again.ok
    assert sorted(read_records(project)) == sorted(first)


def test_only_production_files_are_recorded(js_only):
    _, _, records = js_only

    recorded = {path for rec in records.values() for path in rec["lines"]}
    assert recorded == {"src/math.ts", "src/h.ts", "src/Greeting.tsx"}


def test_worker_files_are_atomic_and_strictly_named(js_only):
    project, _, _ = js_only

    names = [p.name for p in (project / ".via" / "js" / "cov").iterdir()]
    assert names and all(re.fullmatch(r"[0-9]+-[0-9a-f]+\.json", n) for n in names)
    assert not any(n.endswith(".tmp") for n in names)


def test_results_json_is_written_by_the_json_reporter(js_only):
    project, _, _ = js_only

    report = json.loads((project / ".via" / "js" / "results.json").read_text())
    assert report["numTotalTests"] == 11 and report["numPendingTests"] == 1


def test_user_config_file_is_left_untouched(tmp_path):
    project = copy_project("js_only", tmp_path, link_node_modules=True)
    before = (project / "vitest.config.ts").read_bytes()

    capture(project)

    assert (project / "vitest.config.ts").read_bytes() == before
    assert sorted(p.name for p in project.iterdir() if p.name not in {"node_modules", ".via"}) == sorted(
        p.name for p in (Path(__file__).resolve().parent.parent / "fixtures" / "coverage_projects" / "js_only").iterdir()
    )


def test_project_in_a_subdirectory_records_project_relative_paths(tmp_path):
    project = copy_project("mixed", tmp_path)
    link_vitest_modules(project / "web")

    result = capture(project)

    assert result.ok
    records = read_records(project)
    assert "web/tests/math.test.ts::math > add > adds two numbers" in records
    assert records["web/tests/math.test.ts::math > add > adds two numbers"]["lines"] == {"web/src/math.ts": [1, 2, 3]}


# --- hostile project directory name (C5) ---------------------------------------------------------

def test_hostile_directory_name_cannot_inject_code_or_break_capture(tmp_path):
    hostile = tmp_path / "we\"ird 'q' $(touch PWNED) `touch PWNED2` ${x} ünï"
    hostile.mkdir()
    project = copy_project("js_only", hostile, link_node_modules=True)

    result = capture(project)

    assert result.ok and len(read_records(project)) == 11
    created = {p.name for p in tmp_path.rglob("*") if p.name.startswith("PWNED")}
    assert created == set()


# --- out-of-root files, roots pruning (C9b, ADR-29-10) ------------------------------------------

def _tiny_project(tmp_path, config=None, extra_files=None):
    root = tmp_path / "app"
    root.parent.mkdir(parents=True, exist_ok=True)
    (root / "src" / "a").mkdir(parents=True)
    (root / "src" / "b").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "package.json").write_text(json.dumps({"type": "module", "devDependencies": {"vitest": "^5"}}))
    (root / "src" / "a" / "x.js").write_text("export function ax() {\n  return 1;\n}\n")
    (root / "src" / "b" / "y.js").write_text("export function by() {\n  return 2;\n}\n")
    (root / "tests" / "t.test.js").write_text(
        "import { it, expect } from 'vitest';\nimport { ax } from '../src/a/x.js';\nimport { by } from '../src/b/y.js';\n"
        "it('uses both', () => { expect(ax() + by()).toBe(3); });\n"
    )
    default = f"export default {{ test: {{ include: ['tests/**/*.test.js'], setupFiles: ['{SETUP_LINE}'] }} }};\n"
    (root / "vitest.config.js").write_text(config or default)
    generate_files(str(root))
    for name, text in (extra_files or {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    link_vitest_modules(root)
    return root


def test_files_outside_the_project_root_are_dropped(tmp_path):
    outside = tmp_path / "shared"
    outside.mkdir()
    (outside / "helper.js").write_text("export function helper() {\n  return 5;\n}\n")
    root = _tiny_project(tmp_path)
    (root / "src" / "a" / "x.js").write_text(
        "import { helper } from '../../../shared/helper.js';\nexport function ax() {\n  return helper() - 4;\n}\n"
    )

    result = capture(root)

    assert result.ok
    recorded = {p for rec in read_records(root).values() for p in rec["lines"]}
    assert recorded == {"src/a/x.js", "src/b/y.js"}


def test_function_style_config_with_its_own_setup_files_still_captures(tmp_path):
    config = (
        "export default () => ({ test: { include: ['tests/**/*.test.js'],"
        f" setupFiles: ['./user-setup.js', '{SETUP_LINE}'], coverage: {{ enabled: true, include: ['src/**'] }} }} }});\n"
    )
    root = _tiny_project(tmp_path, config=config, extra_files={"user-setup.js": "globalThis.__userSetupRan = true;\n"})

    result = capture(root)

    assert result.ok and len(read_records(root)) == 1
    assert not (root / ".via" / "js" / "roots.json").exists()


def test_setup_file_listed_but_capture_switch_unset_records_nothing(tmp_path):
    root = _tiny_project(tmp_path)
    plan = plan_javascript(root)

    done = subprocess.run([plan.tooling.node, plan.tooling.vitest_bin, "run"], cwd=root, capture_output=True)

    assert done.returncode == 0
    assert not (root / ".via" / "js" / "cov").exists()


def test_a_run_without_the_installed_setup_file_is_reported(tmp_path):
    root = _tiny_project(tmp_path)
    (root / ".via" / "js" / "via_vitest_setup.mjs").unlink()

    assert not js_runner.setup_installed(root)


def test_symlinks_in_cov_are_unlinked_not_followed(tmp_path):
    root = _tiny_project(tmp_path)
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep")
    cov = root / ".via" / "js" / "cov"
    cov.mkdir()
    (cov / "link").symlink_to(victim)
    (cov / "stale.json").write_text("{}")

    js_runner.prepare_workspace(root)

    assert list(cov.iterdir()) == [] and (victim / "keep.txt").read_text() == "keep"


def test_vitest_found_no_tests_is_a_run_failure_not_empty_success(tmp_path):
    root = _tiny_project(tmp_path, config="export default { test: { include: ['nothing/**/*.test.js'] } };\n")

    result = capture(root)

    assert not result.ok and "ran no tests" in result.reason


# --- packaged-file integrity (C13) ---------------------------------------------------------------

def _data(name):
    return (DATA_DIR / name).read_bytes()


@pytest.mark.parametrize("name", GENERATED_FILES)
def test_packaged_js_has_no_process_network_or_eval_capability(name):
    text = _data(name).decode()

    for forbidden in ("child_process", "node:net", "node:http", "node:https", "node:dgram", "fetch(", "eval(", "new Function"):
        assert forbidden not in text, forbidden
    assert not re.search(r"from\s+['\"](net|http|https|child_process)['\"]", text)


def test_packaged_js_contains_no_generated_content():
    for name in GENERATED_FILES:
        assert not re.search(r"\{\{.*\}\}|%\(|\$\{VIA_", _data(name).decode())
    assert shutil.which("node")


def test_harness_modules_are_declared_as_package_data():
    import tomllib

    pyproject = tomllib.loads((Path(__file__).resolve().parent.parent.parent / "pyproject.toml").read_text())
    patterns = pyproject["tool"]["setuptools"]["package-data"]["via"]

    assert "data/js/*.mjs" in patterns
    assert {p.name for p in DATA_DIR.glob("*.mjs")} == set(GENERATED_FILES)


# --- behavioural write-surface and exclusion checks ----------------------------------------------

def test_a_run_leaves_only_the_expected_files_under_via_js(js_only):
    project, _, _ = js_only

    names = sorted(p.name for p in (project / ".via" / "js").iterdir())
    assert names == sorted(["cov", "results.json", "Taskfile.via.yml", *GENERATED_FILES])
    assert sorted(p.name for p in (project / ".via").iterdir() if p.name != "js") == []
    assert not (project / "pwn").exists()


def test_the_run_passes_the_via_vitest_task_flags_and_the_capture_switch(js_only):
    from via.commands.capture_install import vitest_flags

    project, _, _ = js_only
    plan = plan_javascript(project)

    argv = js_runner.build_argv(plan.tooling, project / ".via" / "js", ["-t", "x"])
    env = js_runner.build_env(project / ".via" / "js")

    assert argv[2:] == ["run", *vitest_flags(str(project / ".via" / "js" / "results.json")), "-t", "x"]
    assert "--config" not in argv
    assert env["VIA_CAPTURE"] == "1"


def test_build_and_exclusion_dirs_are_recorded_and_left_to_the_importer(tmp_path):
    root = _tiny_project(tmp_path)
    (root / "src" / "build").mkdir()
    (root / "src" / "build" / "z.js").write_text("export function z() {\n  return 1;\n}\n")
    (root / "tests" / "t.test.js").write_text(
        "import { it, expect } from 'vitest';\nimport { z } from '../src/build/z.js';\n"
        "it('uses z', () => { expect(z()).toBe(1); });\n"
    )

    assert capture(root).ok
    assert {p for rec in read_records(root).values() for p in rec["lines"]} == {"src/build/z.js"}


def test_node_modules_stay_excluded(tmp_path):
    root = _tiny_project(tmp_path)
    (root / "src" / "node_modules" / "pkg").mkdir(parents=True)
    (root / "src" / "node_modules" / "pkg" / "i.js").write_text("export const i = () => {\n  return 1;\n};\n")
    (root / "tests" / "t.test.js").write_text(
        "import { it, expect } from 'vitest';\nimport { i } from '../src/node_modules/pkg/i.js';\n"
        "it('uses i', () => { expect(i()).toBe(1); });\n"
    )

    result = capture(root)

    assert result.ok
    assert {p for rec in read_records(root).values() for p in rec["lines"]} == set()


# --- source-map lookup failure is visible (Morpheus 2.6 #1) --------------------------------------

def test_failed_source_map_lookup_is_counted_and_warned(tmp_path):
    breaker = (
        "const em = globalThis.__vitest_worker__.evaluatedModules;\n"
        "em.getModuleSourceMapById = () => undefined;\n"
    )
    config = f"export default {{ test: {{ include: ['tests/**/*.test.js'], setupFiles: ['./break-maps.js', '{SETUP_LINE}'] }} }};\n"
    root = _tiny_project(tmp_path, config=config, extra_files={"break-maps.js": breaker})

    result = capture(root)

    assert result.ok
    assert result.unmapped_files == 2  # src/a/x.js and src/b/y.js
    assert "2 file(s)" in js_runner.unmapped_warning(result.unmapped_files)


def test_a_working_lookup_reports_no_unmapped_files(js_only):
    _, result, _ = js_only

    assert result.unmapped_files == 0


# --- the Debugger-free fast path and its fallback (Task 2.4 overhead) -------------------------------

def test_records_read_through_the_inspector_fallback_equal_the_fast_path(tmp_path):
    root = _tiny_project(tmp_path / "fast")
    assert capture(root).ok
    fast = {tid: rec["lines"] for tid, rec in read_records(root).items()}
    hide_vitest_records = "globalThis.__vitest_worker__.moduleExecutionInfo.get = () => undefined;\n"
    config = f"export default {{ test: {{ include: ['tests/**/*.test.js'], setupFiles: ['./hide.js', '{SETUP_LINE}'] }} }};\n"
    slow_root = _tiny_project(tmp_path / "slow", config=config, extra_files={"hide.js": hide_vitest_records})

    assert capture(slow_root).ok

    assert {tid: rec["lines"] for tid, rec in read_records(slow_root).items()} == fast
    assert fast == {"tests/t.test.js::uses both": {"src/a/x.js": [1, 2, 3], "src/b/y.js": [1, 2, 3]}}


# --- expression-bodied arrows (Trin D1) ----------------------------------------------------------

ARROWS = (
    "export const one = (n) => n * 2;\n"          # 1
    "export const multi = (n) =>\n"                # 2
    "  n + 1;\n"                                   # 3
    "export const block = (n) => {\n"              # 4
    "  return n;\n"                                # 5
    "};\n"                                         # 6
    "export const never = (n) => n;\n"             # 7
    "export const $ = id => id + 1;\n"             # 8
)


def _arrow_project(tmp_path):
    root = _tiny_project(tmp_path, extra_files={
        "src/c.js": ARROWS,
        "tests/arrows.test.js": (
            "import { it } from 'vitest';\nimport { one, multi, block, $ } from '../src/c.js';\n"
            "it('one', () => { one(1); });\n"
            "it('multi', () => { multi(1); });\n"
            "it('block', () => { block(1); });\n"
            "it('dollar', () => { $(1); });\n"
            "it('nothing', () => {});\n"
        ),
    })
    assert capture(root).ok
    return {tid.split("::")[1]: rec["lines"].get("src/c.js", []) for tid, rec in read_records(root).items()
            if tid.startswith("tests/arrows")}


def test_arrow_capture_records_each_called_body_without_unrelated_lines(tmp_path):
    lines = _arrow_project(tmp_path)

    assert 1 in lines["one"], "single-line expression body was not credited"
    assert 8 in lines["dollar"], "the dollar-named arrow body was not credited"
    assert 3 in lines["multi"], "multi-line expression body was not credited"
    assert lines["nothing"] == [], "the test calling no arrow received arrow coverage"
    assert 7 not in lines["one"], "an uncalled arrow leaked into single-line coverage"
    assert 1 not in lines["multi"], "the single-line arrow leaked into multi-line coverage"
    assert 5 in lines["block"], "the block-bodied arrow was not credited"
