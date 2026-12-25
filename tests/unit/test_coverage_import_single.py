"""CAP-2.2: one `via coverage import-contexts` imports every language it finds and prints every Missing/Note."""

import pytest

from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands import coverage_js_import
from via.commands.capture_install import SETUP_FILES_LINE
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS


@pytest.fixture
def calls(monkeypatch):
    """Record what the single import hands to each language importer; none of them runs for real."""
    seen = {"python": [], "js": [], "playwright": []}
    monkeypatch.setattr(cov, "import_contexts", lambda root, path, **kw: seen["python"].append((path, kw)) or EXIT_SUCCESS)
    monkeypatch.setattr(coverage_js_import, "import_js_contexts", lambda root: seen["js"].append(root) or EXIT_SUCCESS)
    monkeypatch.setattr(cov, "_import_playwright", lambda root, path: seen["playwright"].append(path) or EXIT_SUCCESS)
    return seen


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pkg").mkdir()
    return tmp_path


def with_python(project):
    (project / ".coverage").write_text("x")


def with_js(project):
    cov_dir = project / ".via" / "js" / "cov"
    cov_dir.mkdir(parents=True)
    (cov_dir / "100-aa.json").write_text("{}")


def test_everything_present_is_imported_in_one_call_and_nothing_is_reported_missing(project, calls, capsys):
    with_python(project)
    with_js(project)
    (project / ".via" / "js" / "playwright.json").write_text("{}")

    assert cov.import_everything(str(project)) == EXIT_SUCCESS

    assert [path for path, _ in calls["python"]] == [str(project / ".coverage")]
    assert calls["js"] == [str(project)]
    assert calls["playwright"] == [project / ".via" / "js" / "playwright.json"]
    out = capsys.readouterr().out
    assert "Missing" not in out and "Note:" not in out


def test_a_pure_python_project_prints_nothing_about_javascript(project, calls, capsys):
    assert cov.import_everything(str(project)) == EXIT_ERROR

    out = capsys.readouterr().out
    assert "Missing: per-test coverage data" in out
    assert "Vitest" not in out and "Playwright" not in out and SETUP_FILES_LINE not in out


def test_the_js_directory_install_creates_is_not_javascript_evidence(project, calls, capsys):
    (project / ".via" / "js").mkdir(parents=True)  # `via install` writes its generated files here, even for Python-only projects

    cov.import_everything(str(project))

    out = capsys.readouterr().out
    assert "Vitest" not in out and "Playwright" not in out


@pytest.mark.parametrize("marker", ["vitest.config.ts", "playwright.config.ts"])
def test_any_javascript_config_brings_the_javascript_notes_back(project, calls, capsys, marker):
    (project / marker).write_text("export default {};\n")

    cov.import_everything(str(project))

    out = capsys.readouterr().out
    assert "Vitest" in out and "Playwright results" in out


def test_an_unusable_playwright_report_gets_why_and_fix_in_plain_words(project, monkeypatch, capsys):
    class Store:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def __init__(self, *a):
            pass

        def initialize_schema(self):
            pass

    monkeypatch.setattr(cov, "DatabaseStore", Store)
    monkeypatch.setattr(
        "via.commands.playwright_results.import_playwright_results",
        lambda *a, **k: {"status": "rejected", "reason": "invalid-project"},
    )

    assert cov._import_playwright(project, project / "playwright.json") == EXIT_SUCCESS

    out = capsys.readouterr().out
    assert "  Why:" in out and "  To add them:" in out and "no named project" in out
    assert "projects: [{ name: 'chromium' }]" in out and "invalid-project" not in out


def test_nothing_present_prints_every_missing_item_in_one_go_and_fails(project, calls, capsys):
    (project / "vitest.config.ts").write_text("export default {};\n")

    assert cov.import_everything(str(project)) == EXIT_ERROR

    out = capsys.readouterr().out
    assert calls == {"python": [], "js": [], "playwright": []}
    assert "Missing: per-test coverage data" in out                      # Python
    assert "via install" in out and SETUP_FILES_LINE in out               # JS setup (AC5)
    assert "Note: Playwright results" in out                              # optional input
    assert out.count("  Why:") == 3 and out.count("  Fix:") + out.count("  To add them:") == 3


def test_each_language_is_imported_alone_without_blocking_on_the_others(project, calls, capsys):
    with_js(project)

    assert cov.import_everything(str(project)) == EXIT_SUCCESS

    assert calls["js"] == [str(project)] and calls["python"] == []
    assert "Missing: per-test coverage data" in capsys.readouterr().out


def test_an_explicit_path_and_junit_go_to_the_python_import(project, calls):
    cov.import_everything(str(project), "my.coverage", junit_path="j.xml")

    assert calls["python"] == [("my.coverage", {"junit_path": "j.xml"})]


def test_a_failing_import_makes_the_whole_command_fail_but_the_others_still_run(project, calls, monkeypatch):
    with_python(project)
    with_js(project)
    monkeypatch.setattr(cov, "import_contexts", lambda *a, **k: EXIT_ERROR)

    assert cov.import_everything(str(project)) == EXIT_ERROR
    assert calls["js"] == [str(project)]


def test_the_cli_names_its_inputs_and_has_no_language_or_source_option(project):
    assert run_via(project, "coverage", "import-contexts", "--language", "javascript").returncode == 2
    assert run_via(project, "coverage", "import-contexts", "--source", "pkg").returncode == 2

    help_text = " ".join(run_via(project, "coverage", "import-contexts", "--help").stdout.split())

    assert "--language" not in help_text and "--source" not in help_text
    assert "via:vitest" in help_text and "playwright.json" in help_text
