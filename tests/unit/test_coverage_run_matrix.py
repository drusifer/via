"""`via coverage run` language matrix: py_only, js_only, mixed, node_missing (Task 2.3; R1, R8, R10, C2, T-NOEXEC)."""

import io
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.coverage_projects import NODE_AVAILABLE, link_vitest_modules, path_without_node
from tests.via_runner import run_via
from via.commands import coverage_run, js_runner
from via.commands.coverage_run import JS_SOURCE_HELP, SOURCE_HELP, run_pipeline
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.db.store import DatabaseStore

needs_node = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")


@pytest.fixture
def fake_runs(monkeypatch):
    """Stub index/pytest/import/report and vitest; return the recorded child commands and vitest calls."""
    commands, vitest_calls = [], []

    def fake_run(cmd, **kwargs):
        commands.append(list(cmd))
        if "index" in cmd:  # the real (in-process) indexer: discovery reads its index
            return SimpleNamespace(returncode=run_via(kwargs["cwd"], "index", ".").returncode)
        return SimpleNamespace(returncode=0)

    def fake_vitest(root, plan, js_args=(), explicit_roots=None, timeout=None):
        vitest_calls.append(SimpleNamespace(args=list(js_args), roots=explicit_roots, timeout=timeout))
        return js_runner.JsRunResult(ok=True, exit_code=0, tests_ran=3, worker_files=1)

    monkeypatch.setattr(coverage_run.subprocess, "run", fake_run)
    monkeypatch.setattr(coverage_run, "import_contexts", lambda *a, **k: 0)
    monkeypatch.setattr(coverage_run, "import_js_contexts", lambda *a, **k: 0)
    monkeypatch.setattr(coverage_run, "generate_coverage_report", lambda *a, **k: 0)
    monkeypatch.setattr(coverage_run.js_runner, "run_vitest", fake_vitest)
    monkeypatch.delenv("COVERAGE_RCFILE", raising=False)
    return SimpleNamespace(commands=commands, vitest=vitest_calls)


@pytest.fixture
def node_present(monkeypatch):
    """Make resolution deterministic: node 'exists' and reports a fixed version."""
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")
    monkeypatch.setattr(js_runner, "_node_version", lambda node: "v24.0.0")


def _lines(capsys):
    return capsys.readouterr().out.splitlines()


def _steps(lines):
    return [ln for ln in lines if re.match(r"^\[\d+/\d+\]", ln)]


def _mixed(coverage_project, linked=True):
    project = coverage_project("mixed")
    if linked:
        link_vitest_modules(project / "web")
    return project


@pytest.mark.skipif(sys.platform != "linux", reason="managed Playwright capture uses Linux procfs")
def test_playwright_opt_in_uses_private_output_and_reports_completed_test_failures(
    tmp_path, fake_runs, monkeypatch, capsys,
):
    spec = tmp_path / "browser.spec.js"
    spec.write_text("// browser fixture")
    child = {}
    original = coverage_run._run_child

    def launch(cmd, **kwargs):
        if "index" in cmd:
            return original(cmd, **kwargs)
        child.update(command=cmd, **kwargs)
        report = Path(kwargs["env"]["PLAYWRIGHT_JSON_OUTPUT_FILE"])
        report.write_text(json.dumps({
            "config": {"rootDir": str(tmp_path), "projects": [
                {"id": "chromium", "name": "chromium", "repeatEach": 1},
            ]},
            "errors": [],
            "stats": {"startTime": "2026-12-21T18:00:00Z", "expected": 0, "unexpected": 1, "flaky": 0, "skipped": 0},
            "suites": [{"file": spec.name, "specs": [{"file": spec.name, "title": "fails", "tests": [
                {"projectId": "chromium", "projectName": "chromium", "expectedStatus": "passed",
                 "status": "unexpected", "results": [{"status": "failed", "retry": 0, "duration": 200}]},
            ]}]}],
        }))
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(coverage_run, "_playwright_command", lambda root: ["node", "local-cli", "test", "--reporter=json"])
    monkeypatch.setattr(coverage_run, "_run_child", launch)
    assert run_pipeline(str(tmp_path), no_python=True, no_js=True, playwright=True) == EXIT_SUCCESS
    assert child["env"]["VIA_PYTHON"] == sys.executable
    assert child["group_timeout"] == coverage_run.PLAYWRIGHT_TIMEOUT
    private_dir = Path(child["env"]["PLAYWRIGHT_JSON_OUTPUT_FILE"]).parent
    assert Path(child["env"]["TMPDIR"]) == private_dir
    assert Path(child["env"]["VIA_PLAYWRIGHT_DB"]).parent == private_dir
    assert Path(child["env"]["VIA_PLAYWRIGHT_ARTIFACTS"]).parent == private_dir
    assert child["command"][-2:] == ["--output", str(private_dir / "artifacts")]
    assert not private_dir.exists()
    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as store:
        assert store.get_runner_capture("playwright")["published"]["tests"] == 1
        assert store.get_runner_test_runs("playwright")[0]["status"] == "fail"
    assert "some Playwright tests failed" in capsys.readouterr().out


def test_playwright_cli_must_resolve_inside_the_project_and_node_modules(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    external = tmp_path / "external" / "node_modules"
    (external / "playwright").mkdir(parents=True)
    (external / "playwright" / "cli.js").write_text("// external fixture")
    modules = root / "node_modules"
    modules.symlink_to(external, target_is_directory=True)
    monkeypatch.setattr(coverage_run.shutil, "which", lambda _: "/usr/bin/node")
    assert coverage_run._playwright_command(root) is None

    modules.unlink()
    (modules / "playwright").mkdir(parents=True)
    intraproject = root / "cli.js"
    intraproject.write_text("// outside node_modules fixture")
    cli = modules / "playwright" / "cli.js"
    cli.symlink_to(intraproject)
    assert coverage_run._playwright_command(root) is None
    cli.unlink()
    cli.write_text("// installed fixture")
    assert coverage_run._playwright_command(root) == ["/usr/bin/node", str(cli), "test", "--reporter=json"]
def test_playwright_unsupported_platform_still_renders_capture_status(tmp_path, fake_runs, monkeypatch, capsys):
    (tmp_path / "browser.spec.js").write_text("// browser fixture")
    monkeypatch.setattr(coverage_run.sys, "platform", "darwin")
    monkeypatch.setattr(coverage_run, "_playwright_command", lambda root: pytest.fail("unexpected execution"))
    assert run_pipeline(str(tmp_path), no_python=True, no_js=True, playwright=True) == EXIT_ERROR
    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as store:
        assert store.get_runner_capture("playwright")["latest"]["reason"] == "unsupported-platform"
    assert "Generating report..." in capsys.readouterr().out


@pytest.mark.skipif(sys.platform != "linux", reason="managed Playwright capture uses Linux procfs")
@pytest.mark.parametrize("cancellation", [None, getattr(signal, "SIGHUP", None), signal.SIGTERM])
def test_playwright_cleans_process_marker_and_restores_signal_handlers(tmp_path, monkeypatch, cancellation):
    before_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGHUP)}
    swept = []
    monkeypatch.setattr(coverage_run, "_playwright_command", lambda root: ["node", "local-cli"])
    monkeypatch.setattr(coverage_run.js_runner, "sweep_descendants", lambda report, **kw: swept.append((report, kw)))

    def stop(cmd, **kwargs):
        if cancellation is not None:
            signal.getsignal(cancellation)(cancellation, None)
        raise subprocess.TimeoutExpired(cmd, kwargs["group_timeout"])

    monkeypatch.setattr(coverage_run, "_run_child", stop)
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as store:
        store.initialize_schema()
        if cancellation is not None:
            with pytest.raises(SystemExit) as exc:
                coverage_run._run_playwright_capture(store, tmp_path)
            assert exc.value.code == 128 + cancellation
        else:
            event = coverage_run._run_playwright_capture(store, tmp_path)
            assert event["reason"] == "run-timeout"
    assert len(swept) == 1 and swept[0][1] == {"env_var": "PLAYWRIGHT_JSON_OUTPUT_FILE"}
    assert not swept[0][0].parent.exists()
    assert {sig: signal.getsignal(sig) for sig in before_handlers} == before_handlers


# --- py_only: no regression (R8) ----------------------------------------------------------------

def test_python_only_project_prints_one_detect_line_one_source_line_and_four_steps(coverage_project, fake_runs, capsys):
    project = coverage_project("py_only")

    assert run_pipeline(str(project)) == EXIT_SUCCESS

    out = _lines(capsys)
    assert [ln for ln in out if ln.startswith("Detected:")] == ["Detected: Python (pytest)"]
    assert [ln for ln in out if "sources" in ln] == ["Auto-detected Python sources: calc"]
    assert _steps(out) == [
        "[1/4] Indexing project...",
        "[2/4] Running tests with per-test coverage...",
        "[3/4] Importing per-test coverage...",
        "[4/4] Generating report...",
    ]
    assert not any(re.search(r"javascript|vitest|\bJS\b|node", ln, re.I) for ln in out)
    assert not any("vitest" in " ".join(c) for c in fake_runs.commands)


def test_python_only_detect_line_precedes_the_first_step(coverage_project, fake_runs, capsys):
    run_pipeline(str(coverage_project("py_only")))

    out = _lines(capsys)
    assert out.index("Detected: Python (pytest)") < out.index("[1/4] Indexing project...")


def test_explicit_dot_still_reproduces_the_whole_project_baseline(coverage_project, fake_runs, capsys):
    project = coverage_project("py_only")

    assert run_pipeline(str(project), sources=["."]) == EXIT_SUCCESS

    pytest_cmd = next(c for c in fake_runs.commands if "pytest" in c)
    assert "--cov=." in pytest_cmd and "--cov-config" in pytest_cmd
    assert "Python sources (--source): ." in _lines(capsys)


def test_real_python_only_run_report_has_no_javascript_artifacts(coverage_project, tmp_path):
    project = coverage_project("py_only")
    out = tmp_path / "report.html"

    assert run_pipeline(str(project), output_path=str(out), pytest_args=["tests/", "-q"]) == EXIT_SUCCESS

    html = out.read_text(encoding="utf-8")
    # The front end's fixed strings are always in the page; what a Python-only project must not have is JS data,
    # which is what drives the banner, the JS cards and the filter (rendering is covered in tests/js/report.test.js).
    data = json.loads(re.search(r"const DATA = (.*?);\n", html, re.S).group(1))
    assert [e["id"] for e in data["languages"]] == ["python"]
    assert {t["lang"] for t in data["tests"]} == {"python"}
    assert list(data["kpis_by_lang"]) == ["python"]


# --- mixed and js_only -------------------------------------------------------------------------

def test_mixed_project_runs_both_languages_with_six_steps(coverage_project, fake_runs, node_present, capsys):
    project = _mixed(coverage_project)

    assert run_pipeline(str(project)) == EXIT_SUCCESS

    out = _lines(capsys)
    version = json.loads((project / "web" / "node_modules" / "vitest" / "package.json").read_text())["version"]
    assert out[0] == f"Detected: Python (pytest), JavaScript (vitest {version})"
    assert _steps(out) == [
        "[1/6] Indexing project...",
        "[2/6] Running tests with per-test coverage...",
        "[3/6] Running JavaScript tests (vitest) with per-test coverage...",
        "[4/6] Importing Python per-test coverage...",
        "[5/6] Importing JavaScript per-test coverage...",
        "[6/6] Generating report...",
    ]
    sources = [ln for ln in out if "sources" in ln.lower()]
    assert sources[0] == "Auto-detected Python sources: calc"
    assert sources[1].startswith("Auto-detected JS sources: web")
    assert len(fake_runs.vitest) == 1


def test_js_only_runs_vitest_without_pytest(coverage_project, fake_runs, node_present, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    assert run_pipeline(str(project), no_python=True) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0].startswith("Detected: JavaScript (vitest")
    assert "Python" not in out[0]
    assert _steps(out) == [
        "[1/4] Indexing project...",
        "[2/4] Running JavaScript tests (vitest) with per-test coverage...",
        "[3/4] Importing JavaScript per-test coverage...",
        "[4/4] Generating report...",
    ]
    assert not any("pytest" in c for cmd in fake_runs.commands for c in cmd)
    assert not any(ln.startswith("Auto-detected Python") for ln in out)


def test_js_args_timeout_and_explicit_roots_reach_the_runner(coverage_project, fake_runs, node_present):
    project = coverage_project("js_only", link_node_modules=True)
    (project / "src").mkdir(exist_ok=True)

    run_pipeline(str(project), no_python=True, js_sources=["src"], js_args=["--bail", "tests/math.test.ts"], js_timeout=42)

    call = fake_runs.vitest[0]
    assert call.args == ["--bail", "tests/math.test.ts"]
    assert call.roots == ["src"] and call.timeout == 42


def test_auto_roots_are_not_pruned_in_the_setup_file(coverage_project, fake_runs, node_present):
    run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True)

    assert fake_runs.vitest[0].roots is None


def test_explicit_js_source_line_and_dot_opt_out(coverage_project, fake_runs, node_present, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    run_pipeline(str(project), no_python=True, js_sources=["."])

    out = _lines(capsys)
    assert "JS sources (--js-source): ." in out
    assert not any("Auto-detected JS" in ln or "no JS sources" in ln for ln in out)
    assert fake_runs.vitest[0].roots is None  # whole project: nothing to prune


def test_nothing_found_prints_the_literal_js_note_and_measures_the_whole_project(tmp_path, fake_runs, node_present, capsys):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    (tmp_path / "script.py").write_text("x = 1\n")
    link_vitest_modules(tmp_path)

    assert run_pipeline(str(tmp_path), no_python=True) == EXIT_SUCCESS

    assert (
        "Note: no JS sources auto-detected; measuring the whole project (use --source/--js-source to choose)"
        in _lines(capsys)
    )


def test_vitest_failure_in_a_mixed_run_degrades_and_python_continues(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    monkeypatch.setattr(
        coverage_run.js_runner, "run_vitest",
        lambda *a, **k: js_runner.JsRunResult(reason="vitest timed out after 600s and was stopped"),
    )

    assert run_pipeline(str(_mixed(coverage_project))) == EXIT_SUCCESS

    out = _lines(capsys)
    assert "JavaScript: not run (vitest timed out after 600s and was stopped)" in out
    assert not any(ln.startswith("Imported JavaScript") for ln in out)


def test_forced_js_run_failure_is_an_error(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    monkeypatch.setattr(coverage_run.js_runner, "run_vitest", lambda *a, **k: js_runner.JsRunResult(reason="boom"))

    assert run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True) == EXIT_ERROR

    assert "JavaScript run failed: boom" in capsys.readouterr().err


def test_coverage_include_from_the_run_overrides_the_pre_run_roots(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    project = coverage_project("js_only", link_node_modules=True)
    (project / "lib").mkdir()

    def vitest_writing_hint(root, plan, *a, **k):
        (root / ".via" / "js").mkdir(parents=True, exist_ok=True)
        (root / ".via" / "js" / "roots.json").write_text(json.dumps({"coverage_include": ["lib/**"]}))
        return js_runner.JsRunResult(ok=True, exit_code=0, tests_ran=1, worker_files=1)

    monkeypatch.setattr(coverage_run.js_runner, "run_vitest", vitest_writing_hint)

    run_pipeline(str(project), no_python=True)

    assert "Auto-detected JS sources: lib (from vitest coverage.include)" in _lines(capsys)


# --- degradation messages (R1) -----------------------------------------------------------------

def test_vitest_without_node_modules_is_the_r1_case(coverage_project, fake_runs, monkeypatch, capsys):
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: "/usr/bin/node")
    project = _mixed(coverage_project, linked=False)

    assert run_pipeline(str(project)) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == (
        "Detected: Python (pytest), JavaScript (vitest) - not runnable: "
        "vitest is not installed (node_modules/.bin/vitest not found)"
    )
    assert out[1] == (
        "JavaScript skipped: vitest is not installed (node_modules/.bin/vitest not found). "
        "Fix: npm install. Continuing Python-only."
    )
    assert _steps(out)[0] == "[1/4] Indexing project..."
    assert fake_runs.vitest == []


def test_node_missing_skips_javascript_and_continues_python_only(coverage_project, fake_runs, monkeypatch, capsys):
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: None)
    project = _mixed(coverage_project)

    assert run_pipeline(str(project)) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == "Detected: Python (pytest), JavaScript (vitest) - not runnable: node was not found on PATH"
    assert out[1].startswith("JavaScript skipped: node was not found on PATH. Fix: ")
    assert out[1].endswith("Continuing Python-only.")
    assert len(_steps(out)) == 4


def test_forced_js_only_with_missing_tools_exits_non_zero_before_any_step(coverage_project, fake_runs, monkeypatch, capsys):
    monkeypatch.setattr(js_runner.shutil, "which", lambda name, *a, **k: None)
    project = coverage_project("node_missing")

    rc = run_pipeline(str(project), no_python=True)

    captured = capsys.readouterr()
    assert rc == EXIT_ERROR
    assert "JavaScript cannot run: node was not found on PATH. Fix:" in captured.err
    assert _steps(captured.out.splitlines()) == []
    assert fake_runs.commands == []


def test_forced_js_only_without_vitest_intent_is_an_error(coverage_project, fake_runs, capsys):
    rc = run_pipeline(str(coverage_project("py_only")), no_python=True)

    assert rc == EXIT_ERROR
    assert "no vitest found" in capsys.readouterr().err


def test_node_missing_fixture_degrades_without_spawning_anything(coverage_project, monkeypatch, capsys):
    monkeypatch.setenv("PATH", path_without_node())
    monkeypatch.setattr(js_runner.subprocess, "Popen", lambda *a, **k: pytest.fail("nothing may be spawned"))
    monkeypatch.setattr(js_runner.subprocess, "run", lambda *a, **k: pytest.fail("nothing may be spawned"))

    plan = js_runner.plan_javascript(coverage_project("node_missing"))

    assert plan.detection.vitest_intent and not plan.runnable
    capsys.readouterr()


@pytest.mark.parametrize("framework", ["jest", "mocha"])
def test_unsupported_framework_is_skipped_and_forced_run_errors(tmp_path, fake_runs, capsys, framework):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {framework: "1"}}))
    (tmp_path / "mod.py").write_text("x = 1\n")

    assert run_pipeline(str(tmp_path)) == EXIT_SUCCESS
    out = _lines(capsys)
    assert out[0] == f"Detected: Python (pytest), JavaScript ({framework}) - unsupported, skipping"
    assert len(_steps(out)) == 4

    assert run_pipeline(str(tmp_path), no_python=True) == EXIT_ERROR
    assert f"{framework} is not supported" in capsys.readouterr().err


def test_no_js_on_a_javascript_project_says_so_and_never_runs_vitest(coverage_project, fake_runs, node_present, capsys):
    assert run_pipeline(str(_mixed(coverage_project)), no_js=True) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == "Detected: Python (pytest)"
    assert "JavaScript: not run (disabled by --no-js)" in out
    assert len(_steps(out)) == 4 and fake_runs.vitest == []


def test_no_js_on_a_python_project_prints_nothing_about_javascript(coverage_project, fake_runs, capsys):
    run_pipeline(str(coverage_project("py_only")), no_js=True)

    assert not any("JavaScript" in ln for ln in _lines(capsys))


def test_multiple_javascript_projects_pick_one_and_say_so(tmp_path, fake_runs, node_present, capsys):
    for name in ("alpha", "beta"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    link_vitest_modules(tmp_path / "alpha")

    run_pipeline(str(tmp_path), no_python=True)

    assert any(ln.startswith("Note: more than one JavaScript project found; using alpha, not beta") for ln in _lines(capsys))


# --- flag errors (C2, C19, C21, C25) -----------------------------------------------------------

def test_no_js_with_no_python_is_an_error_and_nothing_runs(coverage_project, fake_runs, capsys):
    assert run_pipeline(str(coverage_project("mixed")), no_js=True, no_python=True) == EXIT_ERROR

    assert "nothing to run" in capsys.readouterr().err
    assert fake_runs.commands == []


@pytest.mark.parametrize("arg", ["--config=x.js", "-c", "--root=/etc", "--reporter=json", "--pool=threads", "--coverage", "--watch"])
def test_denied_js_arg_is_an_error_and_nothing_runs(coverage_project, fake_runs, node_present, capsys, arg):
    assert run_pipeline(str(_mixed(coverage_project)), js_args=[arg]) == EXIT_ERROR

    assert "would override via's own configuration" in capsys.readouterr().err
    assert fake_runs.commands == [] and fake_runs.vitest == []


@pytest.mark.parametrize("value", ["../x", "/etc", "a,b", "-evil", "a b", "x=y", "C:/x", "nope"])
def test_hostile_js_source_is_rejected_before_anything_runs(coverage_project, fake_runs, capsys, value):
    assert run_pipeline(str(coverage_project("js_only", link_node_modules=True)), js_sources=[value]) == 2

    assert "invalid --js-source" in capsys.readouterr().err
    assert fake_runs.commands == []


def test_hostile_js_source_is_printed_escaped(coverage_project, fake_runs, capsys):
    assert run_pipeline(str(coverage_project("js_only", link_node_modules=True)), js_sources=["a\x1b[31m\r\u202e"]) == 2

    err = capsys.readouterr().err
    assert "\x1b" not in err and "\r" not in err and "\u202e" not in err
    assert "\\x1b" in err and "\\u202e" in err


def test_symlink_out_js_source_is_rejected(coverage_project, tmp_path_factory, fake_runs):
    project = coverage_project("js_only", link_node_modules=True)
    os.symlink(tmp_path_factory.mktemp("outside"), project / "escape")

    assert run_pipeline(str(project), js_sources=["escape"]) == 2


def test_js_source_auto_cannot_be_mixed_and_dot_cannot_be_mixed(coverage_project, fake_runs, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    assert run_pipeline(str(project), js_sources=["auto", "src"]) == 2
    assert run_pipeline(str(project), js_sources=[".", "src"]) == 2


def test_js_source_does_not_affect_python_and_source_does_not_affect_js(coverage_project, fake_runs, node_present):
    project = _mixed(coverage_project)
    (project / "web" / "src").mkdir(exist_ok=True)

    run_pipeline(str(project), sources=["calc"], js_sources=["web/src"])

    pytest_cmd = next(c for c in fake_runs.commands if "pytest" in c)
    assert "--cov=calc" in pytest_cmd and not any("web" in a for a in pytest_cmd)
    assert fake_runs.vitest[0].roots == ["web/src"]


def test_python_source_values_are_ignored_for_a_js_only_run(coverage_project, fake_runs, node_present):
    assert run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True, sources=["../x"]) == EXIT_SUCCESS


# --- CLI wiring and --help ---------------------------------------------------------------------

def _run_parser():
    from via.__main__ import _create_parser

    return _create_parser()


@pytest.mark.parametrize("flags,expected", [
    ([], {"no_js": False, "no_python": False}),
    (["--no-js"], {"no_js": True, "no_python": False}),
    (["--python-only"], {"no_js": True, "no_python": False}),
    (["--no-python"], {"no_js": False, "no_python": True}),
    (["--js-only"], {"no_js": False, "no_python": True}),
])
def test_language_flags_and_aliases_parse(flags, expected):
    args = _run_parser().parse_args(["coverage", "run", *flags])

    assert {"no_js": args.no_js, "no_python": args.no_python} == expected


def test_new_options_parse_with_defaults_and_equals_form():
    args = _run_parser().parse_args([
        "coverage", "run", "--js-source", "src", "--js-source=lib", "--slow-threshold-js", "0.25",
        "--js-arg", "tests/a.test.js", "--js-arg=--bail", "--js-timeout", "30", "--", "tests/", "-x",
    ])

    assert args.js_source == ["src", "lib"] and args.slow_threshold_js == 0.25
    assert args.js_arg == ["tests/a.test.js", "--bail"] and args.js_timeout == 30
    assert args.pytest_args == ["--", "tests/", "-x"]
    defaults = _run_parser().parse_args(["coverage", "run"])
    assert defaults.slow_threshold_js == 0.1 and defaults.js_source is None and defaults.js_arg is None


def test_handler_forwards_every_new_option(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(coverage_run, "run_pipeline", lambda root, **kw: seen.update(kw) or 0)
    monkeypatch.chdir(tmp_path)
    args = _run_parser().parse_args(["coverage", "run", "--js-only", "--js-source", "src", "--js-arg=--bail", "--slow-threshold-js", "0.3"])

    from via.commands.coverage import CoverageCommandHandler

    assert CoverageCommandHandler().run(args) == 0
    assert seen["no_python"] is True and seen["no_js"] is False
    assert seen["js_sources"] == ["src"] and seen["js_args"] == ["--bail"] and seen["slow_threshold_js"] == 0.3


def _help_text(capsys):
    with pytest.raises(SystemExit):
        _run_parser().parse_args(["coverage", "run", "--help"])
    return capsys.readouterr().out


def test_help_states_the_source_rule_verbatim_and_the_defaults(capsys):
    text = " ".join(_help_text(capsys).split())

    assert " ".join(SOURCE_HELP.split()) in text
    assert " ".join(JS_SOURCE_HELP.split()) in text
    assert "--no-js, --python-only" in text and "--no-python, --js-only" in text
    assert "now runs Vitest automatically" in text and "opt out with --no-js" in text
    assert "--js-arg=--bail" in text
    assert "passed to pytest only, verbatim" in text
    assert "--slow-threshold-js" in text and "--js-timeout" in text
    assert text.count("use `--source . --js-source .` to measure the whole project") == 1


# --- output ordering on a pipe (Phase 1 leftover) ----------------------------------------------

def test_parse_warnings_from_the_index_child_follow_the_step_header_on_a_pipe(coverage_project, monkeypatch):
    """Parent output is block-buffered on a pipe; the header must be flushed before the child writes."""
    read_fd, write_fd = os.pipe()
    pipe_out = io.TextIOWrapper(io.BufferedWriter(io.FileIO(write_fd, "w", closefd=False), 65536), line_buffering=False)

    def child(cmd, **kwargs):
        if "index" in cmd:
            os.write(write_fd, b"Parse warnings: 1 file(s)\n  src/x.ts: syntax error near line 3\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(coverage_run.subprocess, "run", child)
    monkeypatch.setattr(coverage_run, "import_contexts", lambda *a, **k: 0)
    monkeypatch.setattr(coverage_run, "generate_coverage_report", lambda *a, **k: 0)
    monkeypatch.setattr(sys, "stdout", pipe_out)
    try:
        run_pipeline(str(coverage_project("py_only")))
        pipe_out.flush()
    finally:
        monkeypatch.undo()
        os.close(write_fd)
    text = os.read(read_fd, 1 << 20).decode()
    os.close(read_fd)

    lines = text.splitlines()
    assert lines.index("[1/4] Indexing project...") < lines.index("Parse warnings: 1 file(s)")
    assert lines.index("Parse warnings: 1 file(s)") < lines.index(coverage_run.WHOLE_PROJECT_NOTE)


# --- real end-to-end runs ---------------------------------------------------------------------

@needs_node
def test_real_js_only_run_exits_zero_despite_a_failing_js_test(coverage_project, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    assert run_pipeline(str(project), no_python=True) == EXIT_SUCCESS

    text = capsys.readouterr().out
    assert "Imported JavaScript test run metadata: 11 tests" in text


@needs_node
def test_real_run_with_node_scrubbed_from_path_skips_javascript_and_exits_zero(coverage_project, monkeypatch, tmp_path, capsys):
    project = _mixed(coverage_project)
    monkeypatch.setenv("PATH", path_without_node())

    rc = run_pipeline(str(project), output_path=str(tmp_path / "r.html"), pytest_args=["tests/", "-q"])

    text = capsys.readouterr().out
    assert rc == EXIT_SUCCESS
    assert "JavaScript skipped: node was not found on PATH. Fix:" in text
    assert "Continuing Python-only." in text
    assert (tmp_path / "r.html").exists()


def test_make_test_coverage_recipe_needs_no_node():
    makefile = open(os.path.join(os.path.dirname(__file__), "..", "..", "Makefile"), encoding="utf-8").read()
    recipe = re.search(r"^test-coverage:.*\n((?:\t.*\n)+)", makefile, re.M).group(1)

    assert "via coverage run" in recipe
    assert not re.search(r"\b(node|npm|npx|vitest)\b", recipe)


# --- notes for ignored options, report note, unmapped warning (Morpheus 2.6 nits) ----------------

def test_js_options_under_no_js_print_a_note(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(_mixed(coverage_project)), no_js=True, js_args=["--bail"], js_timeout=30)

    assert "Note: --js-source, --js-arg and --js-timeout are ignored with --no-js" in _lines(capsys)


def test_python_options_under_js_only_print_a_note(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True, pytest_args=["-x"])

    assert "Note: --source and the arguments after `--` (pytest) are ignored with --js-only" in _lines(capsys)


def test_no_note_when_no_ignored_option_is_given(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(_mixed(coverage_project)), no_js=True)
    run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True)

    assert not any("are ignored with" in ln for ln in _lines(capsys))


def test_mixed_run_no_longer_says_the_report_lacks_javascript(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(_mixed(coverage_project)))

    assert not any("does not include JavaScript" in ln for ln in _lines(capsys))


def test_python_only_run_has_no_report_note(coverage_project, fake_runs, capsys):
    run_pipeline(str(coverage_project("py_only")))

    assert not any("does not include JavaScript" in ln for ln in _lines(capsys))


def test_unmapped_files_print_a_visible_warning(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    monkeypatch.setattr(
        coverage_run.js_runner, "run_vitest",
        lambda *a, **k: js_runner.JsRunResult(ok=True, exit_code=0, tests_ran=3, worker_files=1, unmapped_files=4),
    )

    run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True)

    assert js_runner.unmapped_warning(4) in _lines(capsys)
    assert "4 file(s)" in js_runner.unmapped_warning(4)


def test_unusable_coverage_include_notes_are_printed(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    project = coverage_project("js_only", link_node_modules=True)

    def vitest_with_bad_include(root, plan, *a, **k):
        (root / ".via" / "js").mkdir(parents=True, exist_ok=True)
        (root / ".via" / "js" / "roots.json").write_text(json.dumps({"coverage_include": ["src/**/*.{ts,tsx}"]}))
        return js_runner.JsRunResult(ok=True, exit_code=0, tests_ran=1, worker_files=1)

    monkeypatch.setattr(coverage_run.js_runner, "run_vitest", vitest_with_bad_include)

    run_pipeline(str(project), no_python=True)

    assert any("coverage.include pattern not understood" in ln for ln in _lines(capsys))


def test_pipeline_steps_have_one_construction_path():
    assert [t for t, _ in coverage_run.pipeline_steps()] == [t for t, _ in coverage_run.pipeline_steps(True, False)]


# --- D2: language intent without flags (Phase 2 UAT) ---------------------------------------------

def _vitest_version():
    return json.loads((link_vitest_modules.__globals__["REPO_NODE_MODULES"] / "vitest" / "package.json").read_text())["version"]


@pytest.mark.parametrize("name", ["js_only", "js_src_layout", "monorepo"])
def test_js_only_projects_run_javascript_without_any_flag(coverage_project, fake_runs, node_present, capsys, name):
    project = coverage_project(name, link_node_modules=True)

    assert run_pipeline(str(project)) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == f"Detected: JavaScript (vitest {_vitest_version()})"
    assert out[1] == "Note: Python skipped: no pytest tests were found"
    assert _steps(out) == [
        "[1/4] Indexing project...",
        "[2/4] Running JavaScript tests (vitest) with per-test coverage...",
        "[3/4] Importing JavaScript per-test coverage...",
        "[4/4] Generating report...",
    ]
    assert not any("pytest" in c for cmd in fake_runs.commands for c in cmd)
    assert len(fake_runs.vitest) == 1


@pytest.mark.parametrize("name", ["py_only", "py_src_layout"])
def test_python_projects_print_exactly_the_python_detect_line(coverage_project, fake_runs, capsys, name):
    assert run_pipeline(str(coverage_project(name))) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == "Detected: Python (pytest)"
    assert not any("skipped" in ln for ln in out)
    assert len(_steps(out)) == 4


def test_mixed_still_runs_both(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(_mixed(coverage_project)))

    out = _lines(capsys)
    assert out[0] == f"Detected: Python (pytest), JavaScript (vitest {_vitest_version()})"
    assert "Note: Python skipped: no pytest tests were found" not in out
    assert len(_steps(out)) == 6


def test_nothing_found_fixture_is_python_with_the_whole_project_fallback(coverage_project, fake_runs, capsys):
    assert run_pipeline(str(coverage_project("nothing_found"))) == EXIT_SUCCESS

    out = _lines(capsys)
    assert out[0] == "Detected: Python (pytest)"
    assert coverage_run.WHOLE_PROJECT_NOTE in out


def test_neither_language_detected_is_an_error_with_a_fix_line(tmp_path, fake_runs, capsys):
    (tmp_path / "README.md").write_text("hello\n")

    rc = run_pipeline(str(tmp_path))

    captured = capsys.readouterr()
    assert rc == EXIT_ERROR
    assert captured.out.splitlines() == ["Detected: no Python or JavaScript tests"]
    assert captured.err.splitlines() == [
        "Error: nothing to run: no Python files and no runnable JavaScript tests were found. "
        "Fix: add Python tests (test_*.py) or a Vitest project (npm install --save-dev vitest)"
    ]
    assert fake_runs.commands == []


def test_js_project_whose_tools_are_missing_and_no_python_is_an_error_with_that_fix(coverage_project, fake_runs, capsys):
    rc = run_pipeline(str(coverage_project("node_missing")))

    captured = capsys.readouterr()
    assert rc == EXIT_ERROR
    assert captured.out.splitlines()[0].startswith("Detected: JavaScript (vitest) - not runnable:")
    assert captured.err.startswith("Error: nothing to run:") and "Fix: " in captured.err
    assert fake_runs.commands == []


def test_automatic_javascript_only_run_fails_when_vitest_fails(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    monkeypatch.setattr(coverage_run.js_runner, "run_vitest", lambda *a, **k: js_runner.JsRunResult(reason="boom"))

    assert run_pipeline(str(coverage_project("js_only", link_node_modules=True))) == EXIT_ERROR


def test_pytest_exit_5_is_not_an_error_when_javascript_carries_the_run(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    original = coverage_run.subprocess.run

    def pytest_collects_nothing(cmd, **kwargs):
        done = original(cmd, **kwargs)
        return SimpleNamespace(returncode=5) if "pytest" in cmd else done

    monkeypatch.setattr(coverage_run.subprocess, "run", pytest_collects_nothing)

    assert run_pipeline(str(_mixed(coverage_project))) == EXIT_SUCCESS

    out = _lines(capsys)
    assert "Note: pytest collected no tests; continuing with JavaScript only" in out
    assert "Imported per-test covered-by relationships" not in "\n".join(out)
    assert not any("HTML report is built from Python" in ln for ln in out)


def test_pytest_exit_5_stays_an_error_for_python_only(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    original = coverage_run.subprocess.run
    monkeypatch.setattr(
        coverage_run.subprocess, "run",
        lambda cmd, **kw: SimpleNamespace(returncode=5) if "pytest" in cmd else original(cmd, **kw),
    )

    assert run_pipeline(str(coverage_project("py_only"))) == EXIT_ERROR
    assert run_pipeline(str(_mixed(coverage_project)), no_js=True) == EXIT_ERROR

    assert capsys.readouterr().err.count("pytest exited with code 5") == 2


def test_explicit_js_only_keeps_its_detect_line_without_the_python_note(coverage_project, fake_runs, node_present, capsys):
    run_pipeline(str(coverage_project("js_only", link_node_modules=True)), no_python=True)

    assert "Note: Python skipped: no pytest tests were found" not in _lines(capsys)


@pytest.mark.parametrize("files,expected", [
    ({}, False), ({"README.md": ""}, False), ({"pytest.ini": ""}, True), ({"conftest.py": ""}, True),
    ({"a.py": ""}, True), ({"src/deep/mod.py": ""}, True), ({"node_modules/x/y.py": ""}, False),
    ({".venv/lib/z.py": ""}, False), ({"pyproject.toml": "[tool.pytest.ini_options]\n"}, True),
    ({"pyproject.toml": "[project]\nname='x'\n"}, False), ({"setup.cfg": "[tool:pytest]\n"}, True),
    ({"tox.ini": "[pytest]\n"}, True),
])
def test_python_intent_detection(tmp_path, files, expected):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)

    assert coverage_run.detect_python_tests(tmp_path) is expected


# --- large-suite note (ADR-29-1 amendment A1) -----------------------------------------------------

def _note(tests):
    return (
        f"Note: JS capture adds about {tests * 0.007:.0f} s for {tests} tests (about 7 ms per test on jsdom suites). "
        "Use --no-js to skip JavaScript or --js-arg to narrow the run."
    )


def _run_with_count(coverage_project, monkeypatch, count, previous=None):
    project = coverage_project("js_only", link_node_modules=True)
    if previous is not None:
        (project / ".via").mkdir(exist_ok=True)
        (project / ".via" / "js").mkdir(exist_ok=True)
        (project / ".via" / "js" / "results.json").write_text(json.dumps({"numTotalTests": previous}))
    monkeypatch.setattr(
        coverage_run.js_runner, "run_vitest",
        lambda *a, **k: js_runner.JsRunResult(ok=True, exit_code=0, tests_ran=count, worker_files=1),
    )
    run_pipeline(str(project))


def test_the_literal_for_501_tests(coverage_project, fake_runs, node_present, monkeypatch, capsys):
    _run_with_count(coverage_project, monkeypatch, 501)

    assert [ln for ln in _lines(capsys) if "JS capture adds" in ln] == [
        "Note: JS capture adds about 4 s for 501 tests (about 7 ms per test on jsdom suites). "
        "Use --no-js to skip JavaScript or --js-arg to narrow the run."
    ]


@pytest.mark.parametrize("count,noted", [(0, False), (499, False), (500, False), (501, True), (5000, True)])
def test_note_threshold_after_the_run(coverage_project, fake_runs, node_present, monkeypatch, capsys, count, noted):
    _run_with_count(coverage_project, monkeypatch, count)

    assert [ln for ln in _lines(capsys) if "JS capture adds" in ln] == ([_note(count)] if noted else [])


@pytest.mark.parametrize("previous,noted", [(500, False), (501, True)])
def test_note_is_printed_before_the_capture_step_when_a_previous_run_is_known(
    coverage_project, fake_runs, node_present, monkeypatch, capsys, previous, noted
):
    _run_with_count(coverage_project, monkeypatch, previous, previous=previous)

    out = _lines(capsys)
    notes = [i for i, ln in enumerate(out) if "JS capture adds" in ln]
    assert len(notes) == (1 if noted else 0)  # exactly once: not repeated after the run
    if noted:
        assert out[notes[0]] == _note(previous)
        assert notes[0] < out.index(next(ln for ln in out if "Running JavaScript tests" in ln)) + 3
        assert out.index(next(ln for ln in out if "Running JavaScript tests" in ln)) < notes[0]


def test_the_threshold_is_a_named_constant():
    assert js_runner.LARGE_SUITE_TESTS == 500


# --- the report is told what ran (Task 4.1; ADR-29-5) --------------------------------------------

def _ctx(**kw):
    plan = kw.pop("plan", js_runner.JsPlan(js_runner.JsDetection(framework="vitest", vitest_intent=True)))
    return coverage_run.PipelineContext(
        root=None, output_path="o.html", requested_sources=kw.pop("requested", ["auto"]), slow_threshold=0.5,
        pytest_args=[], js_plan=plan, **kw,
    )


def test_run_info_for_a_python_only_project_names_only_python():
    ctx = _ctx(plan=js_runner.JsPlan(js_runner.JsDetection()), cov_sources=["app", "lib"])

    assert coverage_run._report_run_info(ctx) == {
        "python": {"ran": True, "scope": "app, lib", "roots": ["app", "lib"]},
    }


def test_run_info_scope_distinguishes_the_whole_project_forms():
    fallback = _ctx(plan=js_runner.JsPlan(js_runner.JsDetection()), whole_project=True)
    explicit = _ctx(plan=js_runner.JsPlan(js_runner.JsDetection()), whole_project=True, requested=["."])

    assert coverage_run._report_run_info(fallback)["python"]["scope"] == "whole project (fallback)"
    assert coverage_run._report_run_info(explicit)["python"]["scope"] == "whole project (--source .)"


def test_run_info_says_no_js_disabled_javascript():
    info = coverage_run._report_run_info(_ctx(no_js=True))

    assert info["javascript"] == {"ran": False, "reason": "disabled", "detail": "disabled by --no-js", "fix": "via coverage run"}


def test_run_info_carries_the_cause_and_fix_when_javascript_cannot_run():
    plan = js_runner.JsPlan(
        js_runner.JsDetection(framework="vitest", vitest_intent=True),
        not_runnable=js_runner.NotRunnable("node was not found on PATH", "install Node.js"),
    )
    info = coverage_run._report_run_info(_ctx(plan=plan))["javascript"]

    assert (info["ran"], info["reason"], info["detail"], info["fix"]) == (False, "not-installed", "node was not found on PATH", "install Node.js")


def test_run_info_reports_a_failed_vitest_run_and_a_good_one():
    failed = _ctx(run_js=True, js_result=js_runner.JsRunResult(reason="vitest timed out after 5s and was stopped"))
    good = _ctx(
        run_js=True, js_roots=["src"], requested_js_sources=["auto"],
        js_result=js_runner.JsRunResult(ok=True, versions={"vitest": "4.0.1", "node": "v22.1.0"}),
    )

    assert coverage_run._report_run_info(failed)["javascript"]["reason"] == "run-failed"
    assert coverage_run._report_run_info(good)["javascript"] == {
        "ran": True, "versions": {"vitest": "4.0.1", "node": "v22.1.0"}, "scope": "src",
        "explicit": False, "roots": ["src"],  # Sprint 30: the report scopes its JS symbol net to the run's roots
    }


def test_run_info_marks_python_not_run_for_js_only_and_for_no_tests():
    js_only = _ctx(run_python=False)
    no_tests = _ctx(python_ran=False)

    assert coverage_run._report_run_info(js_only)["python"]["reason"] == "disabled"
    assert coverage_run._report_run_info(no_tests)["python"]["reason"] == "no-tests"
