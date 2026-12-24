"""CAP-2.2: one `via coverage import-contexts` imports every language it finds and prints every Missing/Note."""

import pytest

from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands.capture_install import SETUP_FILES_LINE
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS


@pytest.fixture
def calls(monkeypatch):
    """Record what the single import hands to each language importer; none of them runs for real."""
    seen = {"python": [], "js": [], "playwright": []}
    monkeypatch.setattr(cov, "import_contexts", lambda root, path, **kw: seen["python"].append((path, kw)) or EXIT_SUCCESS)
    monkeypatch.setattr(
        cov, "import_js_contexts", lambda root, explicit_roots=None, **kw: seen["js"].append(explicit_roots) or EXIT_SUCCESS)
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


def with_source(project, value='["pkg"]'):
    (project / "pyproject.toml").write_text(f"[tool.via.coverage]\nsource = {value}\n")


def test_everything_present_is_imported_in_one_call_and_nothing_is_reported_missing(project, calls, capsys):
    with_python(project)
    with_js(project)
    with_source(project)
    (project / ".via" / "js" / "playwright.json").write_text("{}")

    assert cov.import_everything(str(project)) == EXIT_SUCCESS

    assert [path for path, _ in calls["python"]] == [str(project / ".coverage")]
    assert calls["js"] == [None]
    assert calls["playwright"] == [project / ".via" / "js" / "playwright.json"]
    out = capsys.readouterr().out
    assert "Missing" not in out and "Note:" not in out


def test_a_pure_python_project_prints_nothing_about_javascript(project, calls, capsys):
    assert cov.import_everything(str(project)) == EXIT_ERROR

    out = capsys.readouterr().out
    assert "Missing: per-test coverage data" in out and "Missing: source packages" in out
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
    assert "Missing: source packages" in out and "[tool.via.coverage]" in out  # AC2 unseeded
    assert "Note: Playwright results" in out                              # optional input
    assert out.count("  Why:") == 4 and out.count("  Fix:") + out.count("  To add them:") == 4


def test_each_language_is_imported_alone_without_blocking_on_the_others(project, calls, capsys):
    with_js(project)

    assert cov.import_everything(str(project)) == EXIT_SUCCESS

    assert calls["js"] == [None] and calls["python"] == []
    assert "Missing: per-test coverage data" in capsys.readouterr().out


def test_an_explicit_path_and_junit_go_to_the_python_import(project, calls):
    cov.import_everything(str(project), "my.coverage", junit_path="j.xml")

    assert calls["python"] == [("my.coverage", {"junit_path": "j.xml"})]


def test_a_failing_import_makes_the_whole_command_fail_but_the_others_still_run(project, calls, monkeypatch):
    with_python(project)
    with_js(project)
    monkeypatch.setattr(cov, "import_contexts", lambda *a, **k: EXIT_ERROR)

    assert cov.import_everything(str(project)) == EXIT_ERROR
    assert calls["js"] == [None]


def test_a_python_source_never_drops_the_javascript_data(project, calls):
    with_js(project)
    with_source(project)
    (project / "other").mkdir()

    cov.import_everything(str(project))
    cov.import_everything(str(project), sources=["other"])

    assert calls["js"] == [None, None]  # JavaScript keeps its own scope; `source` is the Python source


def test_the_cli_flag_overrides_the_config_and_counts_as_set(project, calls, capsys):
    (project / "other").mkdir()

    cov.import_everything(str(project), sources=["other"])

    assert "source packages" not in capsys.readouterr().out


@pytest.mark.parametrize("value", ['"../x"', '"/etc"', '5', '"missing"'])
def test_an_untrusted_source_in_the_config_stops_the_import(project, calls, capsys, value):
    with_python(project)
    with_js(project)
    with_source(project, value)

    assert cov.import_everything(str(project)) == EXIT_ERROR

    assert calls == {"python": [], "js": [], "playwright": []}
    assert "Error:" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["../x", "/etc", "missing"])
def test_an_untrusted_source_flag_stops_the_import_before_any_language_runs(project, calls, capsys, flag):
    with_python(project)
    with_js(project)

    assert cov.import_everything(str(project), sources=[flag]) == EXIT_ERROR

    assert calls == {"python": [], "js": [], "playwright": []}
    assert "Error:" in capsys.readouterr().err


def test_the_run_reads_source_from_the_config_unless_the_flag_is_given(project):
    with_source(project)
    (project / "other").mkdir()

    assert cov.run_sources(str(project), None) == ["pkg"]
    assert cov.run_sources(str(project), ["other"]) == ["other"]
    assert cov.run_sources(str(project / "nowhere"), None) is None


def test_a_set_source_is_not_reported_missing_and_an_unset_one_is(project, calls, capsys):
    with_python(project)
    with_source(project)
    cov.import_everything(str(project))
    assert "source packages" not in capsys.readouterr().out

    (project / "pyproject.toml").write_text("[project]\nname = 'x'\n")
    cov.import_everything(str(project))
    assert "Missing: source packages" in capsys.readouterr().out


def test_the_cli_has_no_language_option_any_more_and_help_names_the_inputs(project):
    assert run_via(project, "coverage", "import-contexts", "--language", "javascript").returncode == 2

    help_text = " ".join(run_via(project, "coverage", "import-contexts", "--help").stdout.split())

    assert "--language" not in help_text
    assert "via:vitest" in help_text and "playwright.json" in help_text and "--source" in help_text
