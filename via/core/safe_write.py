"""Safe creation of generated files under the project's `.via/` directory and at the project root (Sprint 29, C6/C17).

TLDR:
    A repository may ship a hostile `.via/` (a symlinked directory, or a
    symlinked file pointing at `~/.bashrc`). Writing "fresh" through such a
    link would overwrite an arbitrary file. `write_via_file` refuses symlinked
    or foreign-owned directories, removes any existing regular file, and
    creates the new one with O_EXCL|O_NOFOLLOW at mode 0600. `write_root_file`
    gives a checked-in root file (mode 0644) the same exclusive-create guarantees.
"""

import os
import stat
from pathlib import Path
from typing import Tuple, Union

VIA_DIR_NAME = '.via'
FILE_MODE = 0o600
ROOT_FILE_MODE = 0o644  # checked-in project files are readable like any other tracked file
DIR_MODE = 0o700


class UnsafePathError(Exception):
    """Raised when a generated-file location is not safe to write to."""


def _current_uid() -> int | None:
    return os.getuid() if hasattr(os, 'getuid') else None


def _ensure_real_dir(path: Path, root_real: str) -> None:
    """Create *path* if missing; require it to be a real, own-by-us directory inside root."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        os.mkdir(path, DIR_MODE)
        info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise UnsafePathError(f'refusing symlinked directory: {path.name}')
    if not stat.S_ISDIR(info.st_mode):
        raise UnsafePathError(f'not a directory: {path.name}')
    uid = _current_uid()
    if uid is not None and info.st_uid != uid:
        raise UnsafePathError(f'directory not owned by current user: {path.name}')
    real = os.path.realpath(path)
    if os.path.commonpath([real, root_real]) != root_real:
        raise UnsafePathError(f'directory resolves outside project root: {path.name}')


def _remove_existing_file(target: Path) -> None:
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        raise UnsafePathError(f'refusing symlink at {target.name}')
    if not stat.S_ISREG(info.st_mode):
        raise UnsafePathError(f'refusing non-regular file at {target.name}')
    os.unlink(target)


def ensure_via_dir(project_root: Union[str, Path]) -> Path:
    """Create `<root>/.via` if needed and verify it is a real, own-by-us directory inside the root.

    Raises `UnsafePathError` for a symlinked, foreign-owned or out-of-root `.via`.
    Call this before anything (indexing, deleting, writing) touches `.via`.
    """
    root_real = os.path.realpath(project_root)
    directory = Path(root_real) / VIA_DIR_NAME
    _ensure_real_dir(directory, root_real)
    return directory


def ensure_via_subdir(project_root: Union[str, Path], relative_parts: Tuple[str, ...]) -> Path:
    """Create `<root>/.via/<parts...>` (each level a real, own-by-us directory inside the root) and return it."""
    if not relative_parts or any(
        not part or part in ('.', '..') or '/' in part or '\\' in part or '\x00' in part
        for part in relative_parts
    ):
        raise UnsafePathError('invalid generated-directory path')
    root_real = os.path.realpath(project_root)
    directory = ensure_via_dir(project_root)
    for part in relative_parts:
        directory = directory / part
        _ensure_real_dir(directory, root_real)
    return directory


def write_via_file(
    project_root: Union[str, Path],
    relative_parts: Tuple[str, ...],
    data: Union[str, bytes],
) -> Path:
    """Write *data* to `<root>/.via/<relative_parts...>` safely and return the path.

    Every directory on the way (`.via` and any intermediate ones) must be a real
    directory owned by the current user and inside the project root. An
    existing target is replaced (never reused); a symlink or special file at
    the target is refused. Raises `UnsafePathError` on any violation.
    """
    if not relative_parts or any(
        not part or part in ('.', '..') or '/' in part or '\\' in part or '\x00' in part
        for part in relative_parts
    ):
        raise UnsafePathError('invalid generated-file path')
    root_real = os.path.realpath(project_root)
    directory = ensure_via_dir(project_root)
    for part in relative_parts[:-1]:
        directory = directory / part
        _ensure_real_dir(directory, root_real)
    return _write_new_file(directory / relative_parts[-1], data, FILE_MODE)


def write_root_file(project_root: Union[str, Path], name: str, data: Union[str, bytes]) -> Path:
    """Write *data* to `<root>/<name>`, a file meant to be checked in, with the same guarantees as `write_via_file`.

    *name* is one plain file name (no directory part). The root must be a real directory; an existing target is
    replaced, and a symlink or special file at the target is refused. Raises `UnsafePathError` on any violation.
    """
    if not name or name in ('.', '..') or '/' in name or '\\' in name or '\x00' in name:
        raise UnsafePathError('invalid project file name')
    root_real = os.path.realpath(project_root)
    if not os.path.isdir(root_real):
        raise UnsafePathError('project root is not a directory')
    return _write_new_file(Path(root_real) / name, data, ROOT_FILE_MODE)


def _write_new_file(target: Path, data: Union[str, bytes], mode: int) -> Path:
    """Replace *target* with a freshly created regular file (O_EXCL|O_NOFOLLOW) holding *data*."""
    _remove_existing_file(target)
    payload = data.encode('utf-8') if isinstance(data, str) else data
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(target, flags, mode)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise UnsafePathError(f'not a regular file: {target.name}')
        if hasattr(os, 'fchmod'):
            os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb') as handle:
            fd = -1
            handle.write(payload)
    finally:
        if fd != -1:
            os.close(fd)
    return target
