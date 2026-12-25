"""CAP-1.1: `via install coverage` (generated capture files, Taskfile include, safe writes)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from via.commands import capture_install
from via.commands.capture_install import CoverageInstallTarget, write_generated
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import missing_js_setup, missing_playwright
from via.core.safe_write import UnsafePathError

INCLUDE = "includes:\n  via:\n    taskfile: .via/js/Taskfile.via.yml\n"
SETUP_LINE = "setupFiles: ['./.via/js/via_vitest_setup.mjs']"


def make_project(tmp_path: Path) -> Path:
    (tmp_path / 'pkg').mkdir()
    return tmp_path


def install(root: Path) -> int:
    return CoverageInstallTarget(str(root)).install()


# --- safe writes (AC6, H1) ---------------------------------------------------------------------

def test_failed_replace_removes_the_temp_file(tmp_path, monkeypatch):
    root = make_project(tmp_path)

    def boom(*_args):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(capture_install.os, 'replace', boom)
    assert install(root) == EXIT_ERROR
    assert list((root / '.via' / 'js').iterdir()) == []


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
        assert err.strip().endswith('Fix: make `.via/js` writable.')
    finally:
        (root / '.via' / 'js').chmod(0o700)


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


def test_symlinked_taskfile_is_refused_and_target_untouched(tmp_path, capsys):
    real = tmp_path / 'real.yml'
    real.write_text("version: '3'\ntasks: {}\n")
    root = tmp_path / 'proj'
    root.mkdir()
    (root / 'Taskfile.yml').symlink_to(real)
    assert install(root) == EXIT_ERROR
    assert 'symlink' in capsys.readouterr().err
    assert real.read_text() == "version: '3'\ntasks: {}\n"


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


# --- wiring ------------------------------------------------------------------------------------

def test_via_install_with_no_target_installs_coverage_only(tmp_path, monkeypatch):
    from via.__main__ import _create_parser, _dispatch_subcommand
    root = make_project(tmp_path)
    monkeypatch.chdir(root)
    parser = _create_parser()
    args = parser.parse_args(['install'])
    assert args.target == 'coverage'
    assert _dispatch_subcommand(args, parser) == EXIT_SUCCESS
    assert not (root / '.mcp.json').exists()
    assert (root / '.via' / 'js' / 'via_vitest_setup.mjs').is_file()


def test_status_reports_whether_the_capture_files_exist(tmp_path, capsys):
    root = make_project(tmp_path)
    target = CoverageInstallTarget(str(root))
    assert target.status() == EXIT_ERROR
    assert 'absent' in capsys.readouterr().out
    install(root)
    assert target.status() == EXIT_SUCCESS
    assert 'present' in capsys.readouterr().out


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
