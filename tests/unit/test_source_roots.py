"""validate_source_root accepts only in-project, shell/argv-safe roots (C9/C19)."""

import os

import pytest

from via.commands.source_roots import (
    InvalidSourceRoot,
    is_excluded_path,
    validate_source_root,
)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "src" / "lib").mkdir(parents=True)
    (tmp_path / "mod.py").write_text("x = 1\n")
    return tmp_path


@pytest.mark.parametrize("value", ["pkg", "pkg/sub", "src/lib", "pkg/", "mod", "src.lib"])
def test_accepts_in_project_roots(project, value):
    assert validate_source_root(value, str(project))


@pytest.mark.parametrize(
    "value",
    [
        "a,b",            # comma
        "a:b",            # colon (also drive letters)
        "C:pkg",
        "a=b",            # equals
        "my pkg",         # space
        "pkg\t",          # tab
        "pkg\x1b[0m",     # control
        "pkg\n",          # newline
        "pkg\x00",        # NUL
        "-pkg",           # leading dash (argv option injection)
        "--cov-config=x",
        "../outside",     # traversal
        "pkg/../src",
        "/etc",           # absolute
        "a\\b",           # backslash
        "pkg//sub",       # empty segment
        "./pkg",          # dot segment
        ".",              # whole-project only when explicitly allowed
        "",
        "x" * 5000,
        "node_modules",
        "pkg/.git",
        ".via",
        "does-not-exist",
    ],
)
def test_rejects_hostile_or_unusable_roots(project, value):
    with pytest.raises(InvalidSourceRoot):
        validate_source_root(value, str(project))


def test_dot_is_accepted_only_as_whole_project(project):
    assert validate_source_root(".", str(project), allow_whole_project=True) == "."


def test_symlink_out_of_project_is_rejected(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    os.symlink(outside, project / "escape")

    with pytest.raises(InvalidSourceRoot):
        validate_source_root("escape", str(project))


def test_symlink_inside_project_is_accepted(project):
    os.symlink(project / "pkg", project / "alias")

    assert validate_source_root("alias", str(project)) == "alias"


def test_error_message_never_echoes_the_value(project):
    with pytest.raises(InvalidSourceRoot) as info:
        validate_source_root("evil\x1b[31m,x", str(project))

    assert "evil" not in str(info.value)


@pytest.mark.parametrize(
    "rel, excluded",
    [
        ("tests/test_a.py", True),
        (".venv/lib/x.py", True),
        ("venv/x.py", True),
        ("node_modules/a/b.js", True),
        (".git/x.py", True),
        (".via/x.py", True),
        ("build/x.py", True),
        ("dist/x.py", True),
        ("foo.egg-info/x.py", True),
        (".tox/x.py", True),
        (".hidden/x.py", True),
        ("pkg/core.py", False),
        ("pkg/tests/helper.py", False),
        ("setup.py", False),
        ("../site-packages/x.py", False),
    ],
)
def test_is_excluded_path(rel, excluded):
    assert is_excluded_path(rel) is excluded
