"""Source-root validation and shared exclusions (Sprint 29, ADR-29-10, C9/C19).

TLDR:
    One pure validator for every measurement root, whether discovered from the
    index or typed on the command line, plus the exclusion list shared by the
    whole-project fallback and the report's module-coverage reader.
"""

import os
import re
import unicodedata
from typing import Tuple

WHOLE_PROJECT = '.'
MAX_ROOT_LENGTH = 4096
MAX_ROOTS = 64
_FORBIDDEN_CHARS = frozenset(',:=\\')
_FORBIDDEN_SEGMENTS = frozenset({'node_modules', '.git', '.via'})

# Directory patterns omitted from whole-project measurement (fixed literals).
STANDARD_OMIT_PATTERNS: Tuple[str, ...] = (
    'tests/*', '.venv/*', 'venv/*', 'node_modules/*', '.git/*', '.via/*',
    'build/*', 'dist/*', '*.egg-info/*', '.tox/*',
)
# The single list of directory names that are never production source (used by
# discovery, the whole-project fallback and the report's module-coverage reader).
NON_SOURCE_DIRS = frozenset({
    'tests', 'test', 'testing', '.venv', 'venv', 'env', 'node_modules', 'site-packages',
    'build', 'dist', '__pycache__', '.git', '.via', '.tox',
})
_DOTTED_NAME = re.compile(r'^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+$')


class InvalidSourceRoot(ValueError):
    """Raised when a source root is unsafe or unusable; the message never echoes the value."""


def is_excluded_path(rel_path: str) -> bool:
    """True when a project-relative POSIX path is in the standard exclusion set (any mode)."""
    dirs = [p for p in rel_path.replace('\\', '/').split('/') if p][:-1]
    if not dirs:
        return False
    return (
        dirs[0] in NON_SOURCE_DIRS
        or any((d.startswith('.') and d != '..') or d.endswith('.egg-info') for d in dirs)
    )


def _check_characters(value: str) -> None:
    if not value:
        raise InvalidSourceRoot('empty source root')
    if len(value) > MAX_ROOT_LENGTH:
        raise InvalidSourceRoot('source root too long')
    if value.startswith('-'):
        raise InvalidSourceRoot('source root must not start with "-"')
    for ch in value:
        if ch in _FORBIDDEN_CHARS or ch.isspace() or ch == '\x7f' or unicodedata.category(ch) in ('Cc', 'Cf', 'Zl', 'Zp'):
            raise InvalidSourceRoot('source root contains a forbidden character')
    if value.startswith('/'):
        raise InvalidSourceRoot('absolute source roots are not allowed')


def _check_segments(value: str) -> None:
    for segment in value.split('/'):
        if segment in ('', '.', '..'):
            raise InvalidSourceRoot('source root has an empty, "." or ".." segment')
        if segment in _FORBIDDEN_SEGMENTS:
            raise InvalidSourceRoot('source root names an excluded directory')


def _candidates(value: str) -> list[str]:
    options = [value, value + '.py']
    if _DOTTED_NAME.match(value):
        dotted = value.replace('.', '/')
        options += [dotted, dotted + '.py']
    return options


def validate_source_root(value: str, project_root: str, allow_whole_project: bool = False) -> str:
    """Validate one Python source root and return its normalised project-relative form.

    Rejects `..`, absolute paths, NUL, drive letters, `, : =`, whitespace, control
    characters and a leading `-`. The literal `.` is accepted only when
    *allow_whole_project* is set. The resolved path (symlinks followed) must be
    inside *project_root* and exist as a directory or a `.py` module.
    """
    if allow_whole_project and value == WHOLE_PROJECT:
        return WHOLE_PROJECT
    _check_characters(value)
    if value.endswith('/') and not value.endswith('//'):
        value = value[:-1]
    _check_segments(value)
    root_real = os.path.realpath(project_root)
    for option in _candidates(value):
        path = os.path.join(root_real, option)
        if not os.path.lexists(path):
            continue
        real = os.path.realpath(path)
        if os.path.commonpath([real, root_real]) != root_real:
            raise InvalidSourceRoot('source root resolves outside the project')
        if os.path.isdir(real) or (os.path.isfile(real) and real.endswith('.py')):
            return value
        raise InvalidSourceRoot('source root is not a directory or module')
    raise InvalidSourceRoot('source root not found in the project')
