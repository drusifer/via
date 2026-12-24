"""CAP-1.1: `via install coverage` (source seeding, Taskfile include, safe writes) and the config reader."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from via.commands import capture_install
from via.commands.capture_install import CoverageInstallTarget, load_capture_config, write_generated
from via.commands.source_roots import InvalidSourceRoot
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import missing_js_setup, missing_playwright
from via.core.safe_write import UnsafePathError

INCLUDE = "includes:\n  via:\n    taskfile: .via/js/Taskfile.via.yml\n"
SETUP_LINE = "setupFiles: ['./.via/js/via_vitest_setup.mjs']"
needs_non_root = pytest.mark.skipif(hasattr(os, 'geteuid') and os.geteuid() == 0, reason='root ignores file modes')


def make_project(tmp_path: Path, pyproject: str | None = '[tool.coverage.run]\nsource = ["pkg"]\n') -> Path:
    (tmp_path / 'pkg').mkdir()
    if pyproject is not None:
        (tmp_path / 'pyproject.toml').write_text(pyproject)
    return tmp_path


def install(root: Path) -> int:
    return CoverageInstallTarget(str(root)).install()


def table(root: Path) -> str:
    return (root / 'pyproject.toml').read_text()


# --- source seeding (AC2) -----------------------------------------------------------------------

def test_seeds_source_from_coverage_run_and_keeps_owner_text(tmp_path, capsys):
    original = '[project]\nname = "x"\n\n[tool.coverage.run]\nsource = ["pkg"]'  # no trailing newline
    root = make_project(tmp_path, original)
    assert install(root) == EXIT_SUCCESS
    text = table(root)
    assert text.startswith(original)
    assert text.endswith('\n[tool.via.coverage]\nsource = ["pkg"]\n')
    assert load_capture_config(str(root)) == ['pkg']


def test_seeds_from_source_pkgs_then_setuptools_then_index_guess(tmp_path, monkeypatch):
    root = make_project(tmp_path, '[tool.coverage.run]\nsource_pkgs = ["pkg"]\n')
    install(root)
    assert 'source = ["pkg"]' in table(root)

    root2 = tmp_path / 'b'
    root2.mkdir()
    make_project(root2, '[tool.setuptools.packages.find]\ninclude = ["pkg*"]\n')
    install(root2)
    assert 'source = ["pkg"]' in table(root2)

    root3 = tmp_path / 'c'
    root3.mkdir()
    make_project(root3, '[project]\nname = "x"\n')
    monkeypatch.setattr(capture_install, 'discover_source_packages', lambda _root: ['pkg'])
    install(root3)
    assert 'source = ["pkg"]' in table(root3)


def test_unseeded_writes_nothing_and_says_how_to_set_source(tmp_path, capsys, monkeypatch):
    root = make_project(tmp_path, '[project]\nname = "x"\n')
    monkeypatch.setattr(capture_install, 'discover_source_packages', lambda _root: [])
    assert install(root) == EXIT_SUCCESS
    assert table(root) == '[project]\nname = "x"\n'
    assert 'set [tool.via.coverage] source' in capsys.readouterr().out


def test_invalid_seed_values_are_dropped(tmp_path, monkeypatch):
    root = make_project(tmp_path, '[tool.coverage.run]\nsource = ["../outside", "pkg"]\n')
    install(root)
    assert 'source = ["pkg"]' in table(root)


def test_existing_table_is_a_note_not_a_failure_and_stays_byte_identical(tmp_path, capsys):
    original = '[tool.via.coverage]\nsource = ["mine"]\n'
    root = make_project(tmp_path, original)
    assert install(root) == EXIT_SUCCESS
    assert table(root) == original
    assert 'Note: [tool.via.coverage] already present, left unchanged.' in capsys.readouterr().out


def test_table_is_detected_by_parsing_not_by_substring(tmp_path):
    root = make_project(tmp_path, '# [tool.via.coverage] is not set yet\n[tool.coverage.run]\nsource = ["pkg"]\n')
    install(root)
    assert table(root).count('\n[tool.via.coverage]\n') == 1


def test_second_install_leaves_every_file_unchanged(tmp_path):
    root = make_project(tmp_path)
    (root / 'Taskfile.yml').write_text("version: '3'\ntasks: {}\n")
    install(root)
    first = (table(root), (root / 'Taskfile.yml').read_text())
    install(root)
    assert (table(root), (root / 'Taskfile.yml').read_text()) == first


def test_unparseable_pyproject_is_left_alone_and_instructions_are_printed(tmp_path, capsys):
    root = make_project(tmp_path, '[tool.coverage.run\nsource = ')
    assert install(root) == EXIT_SUCCESS
    assert table(root) == '[tool.coverage.run\nsource = '
    assert '[tool.via.coverage]' in capsys.readouterr().out


def test_append_that_would_make_invalid_toml_writes_nothing_and_prints_the_lines(tmp_path, capsys):
    original = '[tool]\nvia = { other = 1 }\n[tool.coverage.run]\nsource = ["pkg"]\n'
    root = make_project(tmp_path, original)
    assert install(root) == EXIT_SUCCESS
    assert table(root) == original
    out = capsys.readouterr().out
    assert '[tool.via.coverage]' in out and 'source = ["pkg"]' in out


def test_missing_pyproject_is_not_created(tmp_path, capsys):
    root = make_project(tmp_path, None)
    assert install(root) == EXIT_SUCCESS
    assert not (root / 'pyproject.toml').exists()
    assert '[tool.via.coverage]' in capsys.readouterr().out


# --- safe writes (AC6, H1) ---------------------------------------------------------------------

@needs_non_root
def test_read_only_pyproject_fails_with_the_exact_error_and_leaves_nothing_behind(tmp_path, capsys):
    root = make_project(tmp_path)
    path = root / 'pyproject.toml'
    path.chmod(0o444)
    assert install(root) == EXIT_ERROR
    err = capsys.readouterr().err
    assert err.startswith(f'Error: cannot write {path}: ')
    assert err.strip().endswith('Fix: make it writable, or set [tool.via.coverage] source by hand.')
    assert path.read_text() == '[tool.coverage.run]\nsource = ["pkg"]\n'
    assert sorted(p.name for p in root.iterdir()) == ['pkg', 'pyproject.toml']


def test_symlinked_pyproject_is_refused_and_target_untouched(tmp_path, capsys):
    real = tmp_path / 'real.toml'
    real.write_text('[tool.coverage.run]\nsource = ["pkg"]\n')
    root = tmp_path / 'proj'
    (root / 'pkg').mkdir(parents=True)
    (root / 'pyproject.toml').symlink_to(real)
    assert install(root) == EXIT_ERROR
    assert 'symlink' in capsys.readouterr().err
    assert real.read_text() == '[tool.coverage.run]\nsource = ["pkg"]\n'


def test_failed_replace_removes_the_temp_file(tmp_path, monkeypatch):
    root = make_project(tmp_path)

    def boom(*_args):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(capture_install.os, 'replace', boom)
    assert install(root) == EXIT_ERROR
    assert sorted(p.name for p in root.iterdir()) == ['pkg', 'pyproject.toml']


def test_write_generated_replaces_atomically_and_refuses_symlinked_via(tmp_path):
    root = make_project(tmp_path)
    path = write_generated(str(root), 'a.mjs', 'one')
    write_generated(str(root), 'a.mjs', 'two')
    assert path.read_text() == 'two'
    assert [p.name for p in path.parent.iterdir()] == ['a.mjs']

    other = tmp_path / 'elsewhere'
    other.mkdir()
    evil = tmp_path / 'evil'
    evil.mkdir()
    (evil / '.via').symlink_to(other)
    with pytest.raises(UnsafePathError):
        write_generated(str(evil), 'a.mjs', 'x')
    assert list(other.iterdir()) == []


# --- Taskfile include (AC4, H2) ----------------------------------------------------------------

def test_taskfile_gets_one_includes_entry_and_owner_tasks_are_untouched(tmp_path):
    root = make_project(tmp_path)
    owner = "version: '3'\ntasks:\n  test:\n    cmds: [pytest]\n"
    (root / 'Taskfile.yml').write_text(owner)
    install(root)
    assert (root / 'Taskfile.yml').read_text() == owner + INCLUDE


@pytest.mark.parametrize('owner', [
    "version: '3'\nincludes:\n  other: ./o.yml\n",          # owner already has includes: cannot merge without a YAML parser
    "version: '3'\nincludes: {other: ./o.yml}\n",
    "---\nversion: '3'\n---\nversion: '3'\n",               # multi-document
    "{version: '3'}\n",                                      # flow mapping root
    "version: '3'\n\ttabs: bad\n",
])
def test_taskfile_that_is_not_the_simple_shape_is_left_alone_and_commands_are_printed(tmp_path, capsys, owner):
    root = make_project(tmp_path)
    (root / 'Taskfile.yml').write_text(owner)
    assert install(root) == EXIT_SUCCESS
    assert (root / 'Taskfile.yml').read_text() == owner
    assert '.via/js/Taskfile.via.yml' in capsys.readouterr().out


def test_commented_includes_does_not_count_as_present(tmp_path):
    root = make_project(tmp_path)
    owner = "version: '3'\n# includes:\n#   via:\n"
    (root / 'Taskfile.yml').write_text(owner)
    install(root)
    assert (root / 'Taskfile.yml').read_text() == owner + INCLUDE


def test_no_taskfile_prints_the_commands_and_creates_nothing(tmp_path, capsys):
    root = make_project(tmp_path)
    install(root)
    out = capsys.readouterr().out
    assert not (root / 'Taskfile.yml').exists()
    for command in capture_install.CAPTURE_COMMANDS:
        assert command in out


def test_setup_files_line_is_printed_on_every_run(tmp_path, capsys):
    root = make_project(tmp_path)
    install(root)
    install(root)
    assert capsys.readouterr().out.count(SETUP_LINE) == 2


# --- config reader (AC2 runtime, H4) -----------------------------------------------------------

def test_load_capture_config_absent_or_empty_is_none(tmp_path):
    root = make_project(tmp_path, '[project]\nname = "x"\n')
    assert load_capture_config(str(root)) is None
    assert load_capture_config(str(tmp_path / 'nowhere')) is None
    (root / 'pyproject.toml').write_text('[tool.via.coverage]\nsource = []\n')
    assert load_capture_config(str(root)) is None


def test_load_capture_config_accepts_string_or_list(tmp_path):
    root = make_project(tmp_path, '[tool.via.coverage]\nsource = "pkg"\n')
    assert load_capture_config(str(root)) == ['pkg']


@pytest.mark.parametrize('value', ['"../x"', '"/etc"', '["pkg", "../x"]', '5', '[1]', '"missing"'])
def test_load_capture_config_rejects_untrusted_source(tmp_path, value):
    root = make_project(tmp_path, f'[tool.via.coverage]\nsource = {value}\n')
    with pytest.raises(InvalidSourceRoot):
        load_capture_config(str(root))


# --- wiring ------------------------------------------------------------------------------------

def test_via_install_with_no_target_installs_coverage_only(tmp_path, monkeypatch):
    from via.__main__ import _create_parser, _run_install_command
    root = make_project(tmp_path)
    monkeypatch.chdir(root)
    args = _create_parser().parse_args(['install'])
    assert args.target == 'coverage'
    assert _run_install_command(args) == EXIT_SUCCESS
    assert not (root / '.mcp.json').exists()
    assert '[tool.via.coverage]' in table(root)


# --- generated artifacts (CAP-1.2, AC3/AC5) ----------------------------------------------------

DATA_JS = Path(capture_install.__file__).resolve().parents[1] / 'data' / 'js'


def test_install_generates_the_three_files_from_the_packaged_sources(tmp_path):
    root = make_project(tmp_path)
    assert install(root) == EXIT_SUCCESS
    js = root / '.via' / 'js'
    for name in ('via_vitest_setup.mjs', 'via_v8_ranges.mjs'):
        assert (js / name).read_bytes() == (DATA_JS / name).read_bytes()
    assert (js / 'Taskfile.via.yml').read_text() == capture_install.taskfile_text()


def test_install_regenerates_stale_generated_files_every_run(tmp_path):
    root = make_project(tmp_path)
    install(root)
    stale = root / '.via' / 'js' / 'via_vitest_setup.mjs'
    stale.write_text('// old version')
    install(root)
    assert stale.read_bytes() == (DATA_JS / 'via_vitest_setup.mjs').read_bytes()


def test_generated_taskfile_runs_exactly_the_shared_commands():
    text = capture_install.taskfile_text()
    assert text.startswith("version: '3'\ntasks:\n")
    for name, command in zip(capture_install.TASK_NAMES, capture_install.CAPTURE_COMMANDS):
        assert f'  {name}:\n' in text
        assert f'      - {json.dumps(command)}\n' in text


@pytest.mark.skipif(shutil.which('task') is None, reason='go-task not installed')
def test_generated_taskfile_is_accepted_by_task_through_the_include(tmp_path):
    root = make_project(tmp_path)
    (root / 'Taskfile.yml').write_text("version: '3'\ntasks:\n  mine:\n    cmds: [echo hi]\n")
    install(root)
    listing = subprocess.run(['task', '--list-all'], cwd=root, capture_output=True, text=True, check=True).stdout
    assert 'via:pytest' in listing and 'via:vitest' in listing and 'via:playwright' in listing and 'mine' in listing


def test_unwritable_generated_dir_fails_with_the_exact_error(tmp_path, capsys):
    root = make_project(tmp_path)
    install(root)
    (root / '.via' / 'js').chmod(0o500)
    try:
        if os.access(root / '.via' / 'js', os.W_OK):
            pytest.skip('directory modes are not enforced for this user')
        assert install(root) == EXIT_ERROR
        err = capsys.readouterr().err
        assert err.startswith(f'Error: cannot write {root / ".via" / "js"}')
        assert err.strip().endswith('Fix: make it writable, or set [tool.via.coverage] source by hand.')
    finally:
        (root / '.via' / 'js').chmod(0o700)


def test_missing_setup_guidance_says_install_and_the_one_setup_files_line():
    item = missing_js_setup(capture_install.how_to_run(None, 1))
    text = item.render()
    assert 'via install' in text and SETUP_LINE in text
    assert not item.blocking
    assert 'VIA_CAPTURE' in text


def guidance(root):
    return (missing_js_setup(capture_install.how_to_run(str(root), 1)).render()
            + missing_playwright(capture_install.how_to_run(str(root), 2)).render())


def test_guidance_names_the_task_only_when_the_include_exists(tmp_path):
    root = make_project(tmp_path)
    (root / 'Taskfile.yml').write_text("version: '3'\ntasks: {}\n")

    without = guidance(root)
    assert 'task via:' not in without
    assert capture_install.CAPTURE_COMMANDS[1] in without and capture_install.CAPTURE_COMMANDS[2] in without

    install(root)
    with_include = guidance(root)
    assert 'task via:vitest' in with_include and 'task via:playwright' in with_include
    assert capture_install.CAPTURE_COMMANDS[1] not in with_include


def test_only_the_vitest_command_turns_capture_on():
    on = [c for c in capture_install.CAPTURE_COMMANDS if 'VIA_CAPTURE=1' in c]
    assert len(on) == 1 and 'vitest run' in on[0]
