"""write_via_file refuses symlinks and creates files exclusively at 0600 (C6/C17)."""

import os
import stat

import pytest

from via.core.safe_write import UnsafePathError, write_root_file, write_via_file


def test_writes_file_with_mode_0600(tmp_path):
    path = write_via_file(tmp_path, ("coveragerc",), "data")

    assert path.read_text() == "data"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / ".via").stat().st_mode) == 0o700


def test_existing_regular_file_is_replaced_with_a_new_inode(tmp_path):
    (tmp_path / ".via").mkdir()
    old = tmp_path / ".via" / "coveragerc"
    old.write_text("stale")
    os.chmod(old, 0o644)
    old_inode = old.stat().st_ino
    hardlink = tmp_path / "hardlink"
    os.link(old, hardlink)

    path = write_via_file(tmp_path, ("coveragerc",), "fresh")

    assert path.read_text() == "fresh"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.stat().st_ino != old_inode
    assert hardlink.read_text() == "stale"  # unlink + O_EXCL never writes through the old inode


def test_symlinked_via_dir_is_refused(tmp_path):
    victim = tmp_path / "victim"
    victim.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    (project / ".via").symlink_to(victim)

    with pytest.raises(UnsafePathError):
        write_via_file(project, ("coveragerc",), "x")

    assert list(victim.iterdir()) == []


def test_symlinked_target_is_refused_and_victim_untouched(tmp_path):
    (tmp_path / ".via").mkdir()
    victim = tmp_path / "bashrc"
    victim.write_text("precious")
    (tmp_path / ".via" / "coveragerc").symlink_to(victim)

    with pytest.raises(UnsafePathError):
        write_via_file(tmp_path, ("coveragerc",), "x")

    assert victim.read_text() == "precious"


def test_symlinked_subdirectory_is_refused(tmp_path):
    (tmp_path / ".via").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / ".via" / "js").symlink_to(outside)

    with pytest.raises(UnsafePathError):
        write_via_file(tmp_path, ("js", "setup.mjs"), "x")

    assert list(outside.iterdir()) == []


def test_directory_at_target_is_refused(tmp_path):
    (tmp_path / ".via" / "coveragerc").mkdir(parents=True)

    with pytest.raises(UnsafePathError):
        write_via_file(tmp_path, ("coveragerc",), "x")


@pytest.mark.parametrize("parts", [(), ("",), ("..", "x"), ("a/b",), (".",), ("a\\b",)])
def test_invalid_relative_parts_are_refused(tmp_path, parts):
    with pytest.raises(UnsafePathError):
        write_via_file(tmp_path, parts, "x")


def test_ensure_via_dir_refuses_symlink_and_creates_real_dir(tmp_path):
    from via.core.safe_write import ensure_via_dir

    (tmp_path / "ok").mkdir()
    assert ensure_via_dir(tmp_path / "ok").is_dir()

    victim = tmp_path / "victim"
    victim.mkdir()
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / ".via").symlink_to(victim)
    with pytest.raises(UnsafePathError):
        ensure_via_dir(tmp_path / "bad")


# --- write_root_file: a checked-in file at the project root ----------------------------------------------

def test_a_root_file_is_written_at_mode_0644_without_creating_dot_via(tmp_path):
    path = write_root_file(tmp_path, "coverage-history.json", "data")

    assert path == tmp_path / "coverage-history.json" and path.read_text() == "data"
    assert stat.S_IMODE(path.stat().st_mode) == 0o644
    assert not (tmp_path / ".via").exists()


def test_a_root_file_replaces_an_existing_file_with_a_new_inode_and_leaves_hardlinks_alone(tmp_path):
    old = tmp_path / "coverage-history.json"
    old.write_text("stale")
    hardlink = tmp_path / "hardlink"
    os.link(old, hardlink)

    write_root_file(tmp_path, "coverage-history.json", "fresh")

    assert old.read_text() == "fresh" and hardlink.read_text() == "stale"


def test_a_root_file_refuses_a_symlink_and_never_writes_through_it(tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("keep")
    (tmp_path / "coverage-history.json").symlink_to(victim)

    with pytest.raises(UnsafePathError):
        write_root_file(tmp_path, "coverage-history.json", "x")

    assert victim.read_text() == "keep"


@pytest.mark.parametrize("name", ["", ".", "..", "a/b", "..\\x", "x\x00y"])
def test_a_root_file_needs_one_plain_file_name(tmp_path, name):
    with pytest.raises(UnsafePathError):
        write_root_file(tmp_path, name, "x")
