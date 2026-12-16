"""The generated .via/coveragerc copies only allow-listed [run] keys, safely (C16-C18)."""

import configparser
import os
import stat

import pytest

from via.commands.coverage_rc import (
    UnsafeCoverageConfig,
    check_rcfile_env,
    write_fallback_rc,
)
from via.core.safe_write import UnsafePathError


def _generate(root, env=None):
    path, notes = write_fallback_rc(str(root), env or {})
    parser = configparser.RawConfigParser()
    parser.read(path)
    return parser["run"], notes, path


def _omit(run):
    return [p for p in run["omit"].splitlines() if p]


STANDARD = ["tests/*", ".venv/*", "venv/*", "node_modules/*", ".git/*", ".via/*",
            "build/*", "dist/*", "*.egg-info/*", ".tox/*"]


def test_without_user_config_only_standard_omits_and_data_file(tmp_path):
    run, notes, path = _generate(tmp_path)

    assert _omit(run) == STANDARD
    assert run["data_file"] == ".coverage"
    assert set(run) == {"omit", "data_file"}
    assert notes == []
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_pyproject_keys_are_preserved_and_unsafe_keys_dropped_with_notes(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.coverage.run]\n'
        'source = ["via"]\nbranch = true\nparallel = true\nsigterm = true\n'
        'relative_files = true\npatch = ["subprocess"]\n'
        'data_file = "/tmp/elsewhere"\ndynamic_context = "test_function"\n'
        'include = ["x/*"]\nsource_pkgs = ["y"]\ncommand_line = "z"\ncontext = "c"\n'
        'omit = ["docs/*"]\n'
    )

    run, notes, _ = _generate(tmp_path)

    assert run["branch"] == "true"
    assert run["parallel"] == "true"
    assert run["sigterm"] == "true"
    assert run["relative_files"] == "true"
    assert run["patch"] == "subprocess"
    assert _omit(run) == ["docs/*"] + STANDARD
    assert run["data_file"] == ".coverage"
    assert not {"source", "dynamic_context", "include", "source_pkgs", "command_line", "context"} & set(run)
    for key in ("source", "data_file", "dynamic_context", "include", "source_pkgs", "command_line", "context"):
        assert any(f"[run] {key}" in n for n in notes), key


def test_setup_cfg_and_coveragerc_precedence(tmp_path):
    (tmp_path / "setup.cfg").write_text("[coverage:run]\nbranch = false\n")
    (tmp_path / ".coveragerc").write_text("[run]\nbranch = true\ntimid = yes\n")

    run, _, _ = _generate(tmp_path)

    assert run["branch"] == "true"
    assert run["timid"] == "true"


def test_ini_multiline_and_percent_values_round_trip(tmp_path):
    (tmp_path / ".coveragerc").write_text(
        "[run]\nomit =\n    docs/100%/*\n    gen/*\npatch =\n    subprocess\n    execv\n"
    )

    run, _, _ = _generate(tmp_path)

    assert _omit(run)[:2] == ["docs/100%/*", "gen/*"]
    assert run["patch"].split() == ["subprocess", "execv"]


def test_plugins_copied_only_when_user_config_lists_them(tmp_path):
    run, _, _ = _generate(tmp_path)
    assert "plugins" not in run

    (tmp_path / ".coveragerc").write_text("[run]\nplugins = my_plugin.cov\n")
    run, _, _ = _generate(tmp_path)
    assert run["plugins"] == "my_plugin.cov"


def test_unsupported_plugin_value_is_rejected(tmp_path):
    (tmp_path / ".coveragerc").write_text("[run]\nplugins = a; import os\n")

    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


def test_nul_in_value_is_rejected(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.coverage.run]\nomit = ["a\\u0000b"]\n')

    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


def test_nul_in_other_value_is_rejected(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.coverage.run]\nbranch = "tr\\u0000ue"\n')

    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


def test_newline_in_toml_omit_entry_is_rejected(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.coverage.run]\nomit = ["a\\n[evil]"]\n')

    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


def test_omit_entry_over_512_chars_is_rejected(tmp_path):
    (tmp_path / "pyproject.toml").write_text(f'[tool.coverage.run]\nomit = ["{"a" * 600}"]\n')

    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


def test_256_omit_entries_are_accepted_and_257_rejected(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[tool.coverage.run]\nomit = [" + ",".join(f'"d{i}/*"' for i in range(256)) + "]\n"
    )
    run, _, _ = _generate(tmp_path)
    assert len(_omit(run)) == 256 + len(STANDARD)

    (tmp_path / "pyproject.toml").write_text(
        "[tool.coverage.run]\nomit = [" + ",".join(f'"d{i}/*"' for i in range(257)) + "]\n"
    )
    with pytest.raises(UnsafeCoverageConfig):
        _generate(tmp_path)


@pytest.mark.parametrize("pattern", ["*", "**", "*/*", "**/*"])
def test_match_everything_patterns_are_neutralised_with_note(tmp_path, pattern):
    (tmp_path / "pyproject.toml").write_text(f'[tool.coverage.run]\nomit = ["{pattern}", "keep/*"]\n')

    run, notes, _ = _generate(tmp_path)

    assert _omit(run) == ["keep/*"] + STANDARD
    assert any("match-everything" in n for n in notes)


def test_rcfile_env_outside_root_is_ignored_with_escaped_note(tmp_path, tmp_path_factory):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path_factory.mktemp("outside") / "evil\x1b[31m.rc"
    outside.write_text("[run]\nbranch = true\ntimid = true\n")

    path, note = check_rcfile_env(str(project), {"COVERAGE_RCFILE": str(outside)})
    run, notes, _ = _generate(project, {"COVERAGE_RCFILE": str(outside)})

    assert path is None
    assert "outside the project root" in note and "\x1b" not in note and "\\x1b" in note
    assert "timid" not in run


def test_rcfile_env_inside_root_is_honoured(tmp_path):
    (tmp_path / "custom.rc").write_text("[run]\ntimid = true\n")

    run, notes, _ = _generate(tmp_path, {"COVERAGE_RCFILE": "custom.rc"})

    assert run["timid"] == "true"
    assert notes == []


def test_rcfile_env_symlink_out_of_root_is_ignored(tmp_path, tmp_path_factory):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path_factory.mktemp("outside") / "x.rc"
    outside.write_text("[run]\ntimid = true\n")
    (project / "link.rc").symlink_to(outside)

    path, note = check_rcfile_env(str(project), {"COVERAGE_RCFILE": "link.rc"})

    assert path is None and note


def test_symlinked_default_config_pointing_out_is_ignored(tmp_path, tmp_path_factory):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path_factory.mktemp("outside") / "rc"
    outside.write_text("[run]\ntimid = true\n")
    (project / ".coveragerc").symlink_to(outside)

    run, notes, _ = _generate(project)

    assert "timid" not in run
    assert any("outside the project root" in n for n in notes)


def test_planted_rc_symlink_is_refused_and_victim_untouched(tmp_path):
    (tmp_path / ".via").mkdir()
    victim = tmp_path / "users.coveragerc"
    victim.write_text("[run]\nuser = real\n")
    (tmp_path / ".via" / "coveragerc").symlink_to(victim)

    with pytest.raises(UnsafePathError):
        _generate(tmp_path)

    assert victim.read_text() == "[run]\nuser = real\n"


def test_symlinked_via_dir_is_refused(tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    (project / ".via").symlink_to(target)

    with pytest.raises(UnsafePathError):
        _generate(project)

    assert list(target.iterdir()) == []


def test_rc_is_regenerated_every_run(tmp_path):
    (tmp_path / ".via").mkdir()
    (tmp_path / ".via" / "coveragerc").write_text("[run]\nomit = stale/*\n")

    run, _, _ = _generate(tmp_path)

    assert "stale/*" not in run["omit"]
