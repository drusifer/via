"""JavaScript detection, tool resolution and the vitest run contract (Task 2.2; C1-C4, C6, C7, C12, C14)."""

import ast
import json
import os
import shutil
import signal
import time
from pathlib import Path

import pytest

from tests.coverage_projects import NODE_AVAILABLE
from via.commands import js_runner
from via.commands.js_runner import (
    InvalidJsArg,
    JsDetection,
    JsPlan,
    JsTooling,
    NotRunnable,
    build_argv,
    build_env,
    count_worker_files,
    detect_javascript,
    detected_line,
    not_run_line,
    plan_javascript,
    prepare_workspace,
    resolve_tooling,
    run_vitest,
    skipped_line,
    validate_js_args,
)
from via.core.safe_write import UnsafePathError

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not available")

# A stand-in for vitest: records what it was started with, then behaves per FAKE_MODE.
FAKE_VITEST = r"""
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
const out = process.env.VIA_JS_OUT;
const mode = process.env.FAKE_MODE || 'ok';
fs.writeFileSync(path.join(out, 'fake-run.json'), JSON.stringify({
  argv: process.argv.slice(2), cwd: process.cwd(), env: process.env,
}));
if (mode === 'leave-background' || mode === 'leave-detached' || mode === 'sleep-detached') {
  const detached = mode !== 'leave-background';
  const child = spawn(process.execPath, ['-e', 'setInterval(()=>{},1000)'], { stdio: 'ignore', detached });
  child.unref();
  fs.writeFileSync(path.join(out, 'pids.json'), JSON.stringify({ child: child.pid }));
  if (mode === 'sleep-detached') {
    setInterval(() => {}, 1000);
  } else {
    fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify({ numTotalTests: 1 }));
    fs.writeFileSync(path.join(out, 'cov', '1234-abcdef.json'), JSON.stringify({ version: 1, tests: [] }));
    process.exit(0);
  }
} else if (mode === 'sleep') {
  const child = spawn(process.execPath, ['-e', 'setInterval(()=>{},1000)'], { stdio: 'ignore' });
  fs.writeFileSync(path.join(out, 'pids.json'), JSON.stringify({ self: process.pid, child: child.pid }));
  setInterval(() => {}, 1000);
} else if (mode === 'exit3') {
  process.exit(3);
} else {
  if (mode === 'ok' || mode === 'nodata') {
    fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify({ numTotalTests: 2 }));
  }
  if (mode === 'ok') {
    fs.writeFileSync(path.join(out, 'cov', '1234-abcdef.json'), JSON.stringify({ version: 1, tests: [] }));
  }
  process.exit(mode === 'ok' ? 0 : 1);
}
"""


def _project(tmp_path, vitest=True, node_modules=True, fake=False, config=None, name="proj"):
    root = tmp_path / name
    root.mkdir()
    deps = {"devDependencies": {"vitest": "^5"}} if vitest else {}
    (root / "package.json").write_text(json.dumps({"name": "p", **deps}))
    if config:
        (root / config).write_text("export default {};\n")
    if node_modules:
        pkg = root / "node_modules" / "vitest"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"name": "vitest", "version": "9.8.7"}))
        (pkg / "vitest.mjs").write_text(FAKE_VITEST if fake else "// not run\n")
        (root / "node_modules" / ".bin").mkdir()
        (root / "node_modules" / ".bin" / "vitest").symlink_to("../vitest/vitest.mjs")
    return root


# --- detection by intent (R1) -------------------------------------------------------------------

def test_no_javascript_intent_detects_nothing(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"name": "x", "dependencies": {"left-pad": "1"}}))

    detection = detect_javascript(tmp_path)

    assert detection.framework is None
    assert detected_line(True, JsPlan(detection)) == "Detected: Python (pytest)"
    assert detected_line(True, None) == "Detected: Python (pytest)"


@pytest.mark.parametrize("section", ["dependencies", "devDependencies", "peerDependencies"])
def test_vitest_in_package_json_is_intent(tmp_path, section):
    (tmp_path / "package.json").write_text(json.dumps({section: {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).vitest_intent is True


@pytest.mark.parametrize("name", ["vitest.config.ts", "vitest.config.mjs", "vitest.config.js"])
def test_vitest_config_without_package_json_is_intent(tmp_path, name):
    (tmp_path / name).write_text("export default {};\n")

    detection = detect_javascript(tmp_path)

    assert detection.vitest_intent is True
    assert detection.user_config == os.path.realpath(tmp_path / name)


@pytest.mark.parametrize("framework", ["jest", "mocha"])
def test_other_frameworks_are_unsupported(tmp_path, framework):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {framework: "1"}}))
    plan = plan_javascript(tmp_path)

    assert plan.detection.unsupported == framework
    assert plan.tooling is None and plan.not_runnable is None
    assert detected_line(True, plan) == f"Detected: Python (pytest), JavaScript ({framework}) - unsupported, skipping"


def test_malformed_or_oversized_package_json_is_no_intent(tmp_path):
    (tmp_path / "package.json").write_text("{not json")
    assert detect_javascript(tmp_path).framework is None
    (tmp_path / "package.json").write_text('{"x": "' + "a" * (js_runner.MAX_PACKAGE_JSON_BYTES + 1) + '"}')
    assert detect_javascript(tmp_path).framework is None


def test_vitest_project_in_a_subdirectory_is_found(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    detection = detect_javascript(tmp_path)

    assert detection.vitest_intent and detection.rel_dir == "web" and detection.js_dir == str(web)


def test_root_project_wins_over_subdirectory(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).rel_dir == ""


def test_subdirectory_symlinked_outside_the_project_is_ignored(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    project = tmp_path / "p"
    project.mkdir()
    (project / "web").symlink_to(outside, target_is_directory=True)

    assert detect_javascript(project).vitest_intent is False


# --- resolution (C1) ----------------------------------------------------------------------------

@needs_node
def test_runnable_project_prints_version(tmp_path):
    plan = plan_javascript(_project(tmp_path))

    assert plan.runnable
    assert plan.tooling.vitest_version == "9.8.7"
    assert plan.tooling.vitest_bin.endswith("vitest/vitest.mjs")
    assert detected_line(True, plan) == "Detected: Python (pytest), JavaScript (vitest 9.8.7)"
    assert detected_line(False, plan) == "Detected: JavaScript (vitest 9.8.7)"


def test_node_missing_is_not_runnable_and_spawns_nothing(tmp_path, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: None)
    monkeypatch.setattr(js_runner.subprocess, "run", lambda *a, **k: pytest.fail("nothing may be spawned"))
    monkeypatch.setattr(js_runner.subprocess, "Popen", lambda *a, **k: pytest.fail("nothing may be spawned"))

    plan = plan_javascript(root)

    assert not plan.runnable
    assert plan.not_runnable.cause == "node was not found on PATH"
    assert "npm install" in plan.not_runnable.fix
    assert detected_line(True, plan) == (
        "Detected: Python (pytest), JavaScript (vitest) - not runnable: node was not found on PATH"
    )
    assert skipped_line(plan.not_runnable) == (
        "JavaScript skipped: node was not found on PATH. Fix: "
        "install Node.js (https://nodejs.org), then run: npm install. Continuing Python-only."
    )


def test_vitest_in_package_json_without_node_modules_is_r1_case(tmp_path, monkeypatch):
    root = _project(tmp_path, node_modules=False)
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")

    plan = plan_javascript(root)

    assert plan.detection.vitest_intent and not plan.runnable
    assert "not runnable" in detected_line(True, plan)
    assert "npm install" in plan.not_runnable.fix
    assert skipped_line(plan.not_runnable).endswith("Fix: npm install. Continuing Python-only.")


def test_vitest_bin_resolving_outside_node_modules_is_refused(tmp_path, monkeypatch):
    root = _project(tmp_path, node_modules=False)
    (root / "node_modules" / ".bin").mkdir(parents=True)
    evil = tmp_path / "evil.mjs"
    evil.write_text("// evil\n")
    (root / "node_modules" / ".bin" / "vitest").symlink_to(evil)
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")

    resolved = resolve_tooling(root)

    assert isinstance(resolved, NotRunnable)
    assert "does not resolve inside the project" in resolved.cause


def _app_with_node_modules_symlink(tmp_path, monkeypatch):
    shared = _project(tmp_path, name="shared")
    app = tmp_path / "app"
    app.mkdir()
    (app / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    (app / "node_modules").symlink_to(shared / "node_modules", target_is_directory=True)
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")
    monkeypatch.setattr(js_runner, "_node_version", lambda node: "v1.2.3")
    return app


def test_node_modules_symlinked_outside_the_project_is_refused_with_a_layout_fix(tmp_path, monkeypatch, capsys):
    app = _app_with_node_modules_symlink(tmp_path, monkeypatch)

    resolved = resolve_tooling(app)

    assert isinstance(resolved, NotRunnable)
    assert resolved.cause == "node_modules/.bin/vitest does not resolve inside the project"
    assert "hoisted and monorepo node_modules layouts are not supported yet" in resolved.fix
    line = skipped_line(resolved)
    assert line.startswith("JavaScript skipped: node_modules/.bin/vitest does not resolve inside the project. Fix: npm install")
    assert line.endswith("Continuing Python-only.")


def test_vitest_bin_symlinked_outside_the_project_is_refused(tmp_path, monkeypatch):
    app = _project(tmp_path, node_modules=False, name="app")
    outside = _project(tmp_path, name="elsewhere")
    (app / "node_modules" / ".bin").mkdir(parents=True)
    (app / "node_modules" / ".bin" / "vitest").symlink_to(outside / "node_modules" / "vitest" / "vitest.mjs")
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")

    assert isinstance(resolve_tooling(app), NotRunnable)


def test_the_bound_is_the_project_root_not_the_js_subdirectory(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    web = _project(repo, name="web")
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")
    monkeypatch.setattr(js_runner, "_node_version", lambda node: "v1.2.3")

    assert isinstance(resolve_tooling(web, repo), JsTooling)
    assert isinstance(resolve_tooling(web, tmp_path / "unrelated"), NotRunnable)


@pytest.mark.parametrize("version,runnable", [("3.2.4", False), ("2.0.0", False), ("4.0.0", True), ("5.1.1", True)])
def test_old_vitest_is_gated_by_a_minimum_version(tmp_path, monkeypatch, version, runnable):
    root = _project(tmp_path)
    (root / "node_modules" / "vitest" / "package.json").write_text(json.dumps({"version": version}))
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")
    monkeypatch.setattr(js_runner, "_node_version", lambda node: "v1.2.3")

    resolved = resolve_tooling(root)

    assert isinstance(resolved, JsTooling) is runnable
    if not runnable:
        assert resolved.cause == f"vitest {version} is too old (per-test capture needs 4 or newer)"
        assert resolved.fix == "npm install --save-dev vitest@latest"


def test_module_spawns_only_the_version_probe_and_the_vitest_argv():
    tree = ast.parse(Path(js_runner.__file__).read_text(encoding="utf-8"))
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"
        and node.func.attr in {"run", "Popen", "call", "check_call", "check_output"}
    ]

    shapes = sorted(ast.unparse(call.args[0]) for call in calls)
    assert shapes == ["[node, '--version']", "argv"]
    for call in calls:
        assert not any(kw.arg == "shell" and getattr(kw.value, "value", None) is True for kw in call.keywords)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not any(t in ("npx", "npm", "corepack", "pnpm", "yarn") for t in strings)


# --- argv, env, --js-arg (C2, C3, C4) -----------------------------------------------------------

def test_argv_is_run_subcommand_with_wrapper_config_first(tmp_path):
    tooling = JsTooling("/usr/bin/node", "/p/node_modules/vitest/vitest.mjs")

    argv = build_argv(tooling, tmp_path / "w.mjs", ["tests/a.test.js", "--bail"])

    assert argv == [
        "/usr/bin/node", "/p/node_modules/vitest/vitest.mjs", "run", "--config", str(tmp_path / "w.mjs"),
        "tests/a.test.js", "--bail",
    ]


def test_env_adds_only_via_variables_and_drops_stale_ones(tmp_path, monkeypatch):
    monkeypatch.setenv("VIA_JS_ROOTS", "stale")
    monkeypatch.setenv("SOME_SECRET", "s3cret")
    before = dict(os.environ)

    env = build_env(tmp_path, None, None)

    assert {k: v for k, v in env.items() if k not in before} == {"VIA_JS_OUT": str(tmp_path)}
    assert "VIA_JS_ROOTS" not in env and "VIA_USER_CONFIG" not in env
    assert {k: v for k, v in env.items() if k != "VIA_JS_OUT"} == {
        k: v for k, v in before.items() if k != "VIA_JS_ROOTS"
    }
    with_all = build_env(tmp_path, ["src"], "/p/vitest.config.ts")
    assert with_all["VIA_JS_ROOTS"] == '["src"]'
    assert with_all["VIA_USER_CONFIG"] == "/p/vitest.config.ts"
    assert {k: v for k, v in with_all.items() if not k.startswith("VIA_")} == {
        k: v for k, v in before.items() if not k.startswith("VIA_")
    }


@pytest.mark.parametrize("value", [
    "--config", "--config=x.js", "-c", "-cfoo", "--root", "--root=/etc", "-r", "--dir=src", "--outputFile=/tmp/x",
    "--output-file", "--reporter=verbose", "--reporter", "--setupFiles=x.js", "--pool=threads", "--isolate",
    "--no-isolate", "--coverage", "--coverage.enabled", "--coverage.provider=istanbul", "--watch", "-w",
    "--no-watch", "--ui", "--browser", "--inspect-brk", "--environment=jsdom", "--shard=1/2",
    "-uc", "-cu", "-wu", "-ur=/etc", "--outputFile.json=/tmp/x", "--poolOptions.forks.execArgv=x",
    "--config.root=/etc", "--coverage.reporter=json", "--reporter.verbose",
])
def test_denied_js_args_are_rejected(value):
    with pytest.raises(InvalidJsArg):
        validate_js_args([value])


@pytest.mark.parametrize("value", [
    "--bail", "--bail=1", "tests/js/utils.test.js", "-t", "-t=esc", "--testTimeout=5000", "--passWithNoTests",
    "--retry=2", "utils", "--update", "-u", "-ut", "--testNamePattern=a.b", "--exclude=build/**",
])
def test_allowed_js_args_pass_through(value):
    assert validate_js_args([value]) == [value]


@pytest.mark.parametrize("value", ["", "a\x00b", "a\nb", "x" * 2000])
def test_malformed_js_args_are_rejected(value):
    with pytest.raises(InvalidJsArg):
        validate_js_args([value])


def test_too_many_js_args_are_rejected():
    with pytest.raises(InvalidJsArg):
        validate_js_args(["a"] * 65)


def test_denied_js_arg_error_is_printed_escaped():
    with pytest.raises(InvalidJsArg) as caught:
        validate_js_args(["--config=\x1b[31m"])

    assert "\x1b" not in str(caught.value)


# --- real child process through a fake vitest (C3, C4, C14) -------------------------------------

def _plan(root):
    plan = plan_javascript(root)
    assert plan.runnable
    return plan


@needs_node
def test_run_uses_argv_list_run_subcommand_and_expected_env(tmp_path, monkeypatch):
    root = _project(tmp_path, fake=True, config="vitest.config.js")
    monkeypatch.setenv("FAKE_MODE", "ok")
    monkeypatch.setenv("CANARY_SECRET", "canary-value")
    before = dict(os.environ)
    seen = {}
    real_popen = js_runner.subprocess.Popen

    def spy(argv, **kwargs):
        seen["argv"], seen["kwargs"] = list(argv), kwargs
        return real_popen(argv, **kwargs)

    monkeypatch.setattr(js_runner.subprocess, "Popen", spy)

    result = run_vitest(root, _plan(root), ["--bail"], explicit_roots=["src"])

    assert result.ok and result.tests_ran == 2 and result.worker_files == 1
    assert isinstance(seen["argv"], list)
    assert seen["kwargs"]["shell"] is False and seen["kwargs"]["start_new_session"] is True
    assert seen["argv"][0].endswith("node") and seen["argv"][2:4] == ["run", "--config"]
    assert seen["argv"][4] == str(root / ".via" / "js" / "vitest.via.config.mjs")
    assert seen["argv"][-1] == "--bail"
    child = json.loads((root / ".via" / "js" / "fake-run.json").read_text())
    assert child["argv"][0] == "run"
    child_env = child["env"]
    added = {k for k in child_env if k not in before}
    assert added <= {"VIA_JS_OUT", "VIA_JS_ROOTS", "VIA_USER_CONFIG"}
    assert child_env["VIA_JS_OUT"] == str(root / ".via" / "js")
    assert child_env["VIA_JS_ROOTS"] == '["src"]'
    assert child_env["VIA_USER_CONFIG"] == os.path.realpath(root / "vitest.config.js")
    assert child_env["CANARY_SECRET"] == "canary-value"  # inherited, never copied into artifacts
    assert not any("canary-value" in p.read_text() for p in (root / ".via" / "js").rglob("*.json")
                   if p.name != "fake-run.json")


@needs_node
def test_run_cwd_is_the_js_project_directory(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    web = _project(root, fake=True, name="web")
    monkeypatch.setenv("FAKE_MODE", "ok")

    plan = plan_javascript(root)
    result = run_vitest(root, plan)

    assert plan.detection.rel_dir == "web" and result.ok
    assert json.loads((root / ".via" / "js" / "fake-run.json").read_text())["cwd"] == os.path.realpath(web)


@needs_node
def test_tests_ran_but_nothing_captured_is_reported_as_no_data(tmp_path, monkeypatch):
    root = _project(tmp_path, fake=True)
    monkeypatch.setenv("FAKE_MODE", "nodata")

    result = run_vitest(root, _plan(root))

    assert not result.ok
    assert result.reason.startswith("capture produced no data")


@needs_node
def test_other_exit_codes_are_run_errors(tmp_path, monkeypatch):
    root = _project(tmp_path, fake=True)
    monkeypatch.setenv("FAKE_MODE", "exit3")

    result = run_vitest(root, _plan(root))

    assert not result.ok and result.reason == "vitest exited with code 3"


@needs_node
def test_timeout_kills_the_whole_process_group(tmp_path, monkeypatch):
    root = _project(tmp_path, fake=True)
    monkeypatch.setenv("FAKE_MODE", "sleep")
    started = time.monotonic()

    result = run_vitest(root, _plan(root), timeout=2)

    elapsed = time.monotonic() - started
    assert not result.ok and "timed out" in result.reason
    assert elapsed < 20
    pids = json.loads((root / ".via" / "js" / "pids.json").read_text())
    for pid in pids.values():
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(pid, signal.SIGKILL)
            pytest.fail(f"process {pid} survived the timeout")


@pytest.mark.parametrize("value", ["nan", "NaN", "inf", "-inf", "infinity", "0", "-5", "-0.0", "", "abc", "1e999", None])
def test_unusable_timeouts_are_rejected(value):
    assert js_runner.clamp_timeout(value) is None


@pytest.mark.parametrize("value,expected", [("30", 30), ("0.2", 1.0), ("86400", 86400), ("999999999", js_runner.MAX_TIMEOUT_SECONDS)])
def test_usable_timeouts_are_clamped_into_a_finite_range(value, expected):
    assert js_runner.clamp_timeout(value) == expected


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "0", "abc"])
def test_timeout_env_with_garbage_falls_back_to_the_default(monkeypatch, value):
    monkeypatch.setenv("VIA_JS_TIMEOUT", value)

    assert js_runner._timeout_seconds(None) == js_runner.DEFAULT_TIMEOUT_SECONDS


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "-3", "0", "soon"])
def test_cli_rejects_unusable_js_timeout_at_parse_time(value, capsys):
    from via.__main__ import _create_parser

    with pytest.raises(SystemExit) as exit_info:
        _create_parser().parse_args(["coverage", "run", f"--js-timeout={value}"])

    assert exit_info.value.code == 2
    assert "invalid timeout" in capsys.readouterr().err


def test_timeout_env_is_bounded(monkeypatch):
    monkeypatch.setenv("VIA_JS_TIMEOUT", "30")
    assert js_runner._timeout_seconds(None) == 30
    monkeypatch.setenv("VIA_JS_TIMEOUT", "-5")
    assert js_runner._timeout_seconds(None) == js_runner.DEFAULT_TIMEOUT_SECONDS
    monkeypatch.setenv("VIA_JS_TIMEOUT", "garbage")
    assert js_runner._timeout_seconds(None) == js_runner.DEFAULT_TIMEOUT_SECONDS
    monkeypatch.setenv("VIA_JS_TIMEOUT", "99999999")
    assert js_runner._timeout_seconds(None) == js_runner.MAX_TIMEOUT_SECONDS
    assert js_runner._timeout_seconds(7) == 7


def test_run_without_tooling_reports_instead_of_raising(tmp_path):
    result = run_vitest(tmp_path, JsPlan(JsDetection()))

    assert not result.ok and result.reason


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        return "Z" not in Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return True


def _wait_gone(pids, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and any(_alive(p) for p in pids):
        time.sleep(0.05)
    return [p for p in pids if _alive(p)]


@needs_node
@pytest.mark.parametrize("mode", ["leave-background", "leave-detached"])
def test_children_left_behind_after_a_normal_exit_are_swept(tmp_path, monkeypatch, mode):
    root = _project(tmp_path, fake=True)
    monkeypatch.setenv("FAKE_MODE", mode)

    result = run_vitest(root, _plan(root))

    pids = list(json.loads((root / ".via" / "js" / "pids.json").read_text()).values())
    assert result.ok
    assert _wait_gone(pids) == [], "a child process outlived the run"


@needs_node
def test_a_detached_sleeper_does_not_survive_a_timeout(tmp_path, monkeypatch):
    root = _project(tmp_path, fake=True)
    monkeypatch.setenv("FAKE_MODE", "sleep-detached")

    result = run_vitest(root, _plan(root), timeout=2)

    pids = list(json.loads((root / ".via" / "js" / "pids.json").read_text()).values())
    assert "timed out" in result.reason
    assert _wait_gone(pids) == []


# --- workspace (C6, C7, C12) --------------------------------------------------------------------

def test_prepare_workspace_regenerates_setup_and_wrapper_every_run(tmp_path):
    js_dir = prepare_workspace(tmp_path)
    setup = js_dir / js_runner.SETUP_NAME
    setup.write_text("// tampered\n")
    stale = js_dir / "cov" / "1-aa.json"
    stale.write_text("{}")
    (js_dir / "results.json").write_text("{}")

    prepare_workspace(tmp_path)

    assert setup.read_bytes() == (js_runner.DATA_DIR / js_runner.SETUP_NAME).read_bytes()
    assert not stale.exists() and not (js_dir / "results.json").exists()
    assert oct(os.stat(setup).st_mode & 0o777) == "0o600"
    assert oct(os.stat(js_dir).st_mode & 0o777) == "0o700"


def test_symlinked_js_dir_is_refused_and_victim_untouched(tmp_path):
    victim_dir = tmp_path / "victim"
    victim_dir.mkdir()
    (victim_dir / "keep.txt").write_text("keep")
    project = tmp_path / "p"
    (project / ".via").mkdir(parents=True)
    (project / ".via" / "js").symlink_to(victim_dir, target_is_directory=True)

    with pytest.raises(UnsafePathError):
        prepare_workspace(project)

    assert sorted(p.name for p in victim_dir.iterdir()) == ["keep.txt"]


def test_symlinked_via_dir_is_refused(tmp_path):
    victim_dir = tmp_path / "victim"
    victim_dir.mkdir()
    project = tmp_path / "p"
    project.mkdir()
    (project / ".via").symlink_to(victim_dir, target_is_directory=True)

    with pytest.raises(UnsafePathError):
        prepare_workspace(project)

    assert list(victim_dir.iterdir()) == []


@pytest.mark.parametrize("name", ["vitest.via.config.mjs", "via_vitest_setup.mjs", "results.json", "roots.json"])
def test_planted_symlink_at_a_generated_name_is_refused(tmp_path, name):
    project = tmp_path / "p"
    (project / ".via" / "js").mkdir(parents=True)
    victim = tmp_path / "victim"
    victim.write_text("keep")
    (project / ".via" / "js" / name).symlink_to(victim)

    with pytest.raises(UnsafePathError):
        prepare_workspace(project)

    assert victim.read_text() == "keep"


def test_run_vitest_reports_unsafe_workspace_without_running(tmp_path, monkeypatch):
    root = _project(tmp_path)
    victim = tmp_path / "victim"
    victim.mkdir()
    (root / ".via").mkdir()
    (root / ".via" / "js").symlink_to(victim, target_is_directory=True)
    monkeypatch.setattr(js_runner.shutil, "which", lambda *a, **k: "/usr/bin/node")
    monkeypatch.setattr(js_runner, "_node_version", lambda node: None)
    monkeypatch.setattr(js_runner.subprocess, "Popen", lambda *a, **k: pytest.fail("must not spawn"))

    result = run_vitest(root, plan_javascript(root))

    assert not result.ok and "cannot prepare .via/js" in result.reason


def test_cov_directories_and_odd_entries_are_left_alone(tmp_path):
    js_dir = prepare_workspace(tmp_path)
    (js_dir / "cov" / "subdir").mkdir()
    (js_dir / "cov" / "subdir" / "inner.json").write_text("{}")

    prepare_workspace(tmp_path)

    assert (js_dir / "cov" / "subdir" / "inner.json").exists()


def test_worker_files_need_strict_names_and_regular_files(tmp_path):
    js_dir = prepare_workspace(tmp_path)
    cov = js_dir / "cov"
    (cov / "123-abcdef.json").write_text("{}")
    (cov / "123-abcdef.json.tmp").write_text("{}")
    (cov / "evil.json").write_text("{}")
    (cov / "123-ABC.json").write_text("{}")
    (cov / "9-aa.json").symlink_to(cov / "evil.json")

    assert count_worker_files(js_dir) == 1


def test_not_run_line_format():
    assert not_run_line("disabled by --no-js") == "JavaScript: not run (disabled by --no-js)"


def test_fixture_flag_is_consistent():
    assert isinstance(NODE_AVAILABLE, bool)


@pytest.mark.parametrize("folder", ["agents", ".agents", ".claude", "htmlcov", "playwright-report", "test-results"])
def test_detection_does_not_pick_a_vitest_project_inside_agent_or_output_folders(tmp_path, folder):
    inside = tmp_path / folder
    inside.mkdir()
    (inside / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).vitest_intent is False
