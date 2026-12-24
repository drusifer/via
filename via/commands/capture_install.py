"""`via install coverage`: the one-time setup that lets the project's own test runs produce what VIA reads.

TLDR:
    Seeds `[tool.via.coverage] source` in pyproject.toml (only when the table is absent), adds one
    `includes:` entry to an existing Taskfile.yml (only when absent), and prints what the owner does by
    hand. Owner files are only ever appended to, through a same-directory temp file and `os.replace`;
    a symlinked target or `.via` is refused. A file that is not the simple shape we can edit safely is
    left alone and the commands are printed instead. `load_capture_config` is the runtime reader and
    treats `source` as untrusted. VIA validates inputs; it never judges coverage.
"""

import errno
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from importlib import resources
from pathlib import Path
from typing import Any, List, Optional

from via.commands.coverage_rc import UnsafeCoverageConfig, _read_bounded
from via.commands.install import InstallTarget
from via.commands.source_roots import InvalidSourceRoot, discover_source_packages, validate_source_root
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import SETUP_FILES_LINE, SOURCE_HINT
from via.core.safe_write import UnsafePathError, ensure_via_subdir

PYPROJECT = 'pyproject.toml'
TASKFILE = 'Taskfile.yml'
GENERATED_TASKFILE = '.via/js/Taskfile.via.yml'
INCLUDE_BLOCK = f"includes:\n  via:\n    taskfile: {GENERATED_TASKFILE}\n"
# The one list of commands: printed when there is no Taskfile and written into the generated Taskfile.
# Vitest has no CLI flag for `setupFiles` (verified against vitest 5.1), hence the one owner-added line.
TASK_NAMES = ('pytest', 'vitest', 'playwright')


def vitest_flags(results_path: str) -> tuple:
    """The Vitest flags capture needs; `via coverage run` passes the same ones with an absolute results path."""
    return ('--pool=forks', '--isolate', '--reporter=default', '--reporter=json',
            f'--outputFile.json={results_path}', '--coverage.enabled=false')


CAPTURE_COMMANDS = (
    "COVERAGE_CORE=ctrace pytest --cov --cov-context=test --junitxml=junit.xml",
    "rm -rf .via/js/cov && VIA_CAPTURE=1 npx vitest run " + ' '.join(vitest_flags('.via/js/results.json')),
    "PLAYWRIGHT_JSON_OUTPUT_FILE=.via/js/playwright.json npx playwright test --reporter=json",
)
GENERATED_FILES = ('via_vitest_setup.mjs', 'via_v8_ranges.mjs')
FIX_SOURCE = 'make it writable, or set [tool.via.coverage] source by hand.'
FIX_INCLUDE = f'make it writable, or add the includes entry by hand ({GENERATED_TASKFILE}).'


def taskfile_text() -> str:
    """`.via/js/Taskfile.via.yml`: one task per runner, included into the owner's Taskfile as `via:<name>`."""
    tasks = ''.join(
        f'  {name}:\n    desc: {name} run that records what VIA reads\n    cmds:\n      - {json.dumps(command)}\n'
        for name, command in zip(TASK_NAMES, CAPTURE_COMMANDS)
    )
    return f"version: '3'\ntasks:\n{tasks}"


def how_to_run(project_root: Optional[str], index: int) -> str:
    """`task via:<name>` when the generated include is in the owner's Taskfile, else the command `via install` printed."""
    try:
        included = _taskfile_edit((Path(project_root) / TASKFILE).read_text(encoding='utf-8')) == 'present'
    except (TypeError, OSError, ValueError):
        included = False
    return f'task via:{TASK_NAMES[index]}' if included else CAPTURE_COMMANDS[index]


def _dig(data: Any, *keys: str) -> Any:
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def _strings(value: Any) -> List[str]:
    if isinstance(value, str):
        return [value]
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _read_toml(path: Path) -> Optional[dict]:
    """The parsed file, or None when it is missing, too large or does not parse."""
    try:
        return tomllib.loads(_read_bounded(str(path)).decode('utf-8'))
    except (OSError, ValueError, UnsafeCoverageConfig):
        return None


def load_capture_config(project_root: str) -> Optional[List[str]]:
    """The validated `[tool.via.coverage] source` list, or None when unset (the import then says how to set it).

    The value comes from the project's own file, so it is untrusted: each entry must be a relative,
    existing source root inside the project (no `..`, absolute path or odd characters). Anything else
    raises `InvalidSourceRoot`, whose message never echoes the value.
    """
    raw = _dig(_read_toml(Path(project_root) / PYPROJECT), 'tool', 'via', 'coverage', 'source')
    if raw in (None, [], ''):
        return None
    values = [raw] if isinstance(raw, str) else raw
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise InvalidSourceRoot('source must be a string or a list of strings')
    return [validate_source_root(value, project_root) for value in values]


def _setuptools_packages(data: dict) -> List[str]:
    packages = _dig(data, 'tool', 'setuptools', 'packages')
    names = _strings(packages) if isinstance(packages, list) else _strings(_dig(packages, 'find', 'include'))
    return [name.rstrip('*.') for name in names]


def _seed_source(data: dict, project_root: str) -> List[str]:
    """Source packages for the new table: coverage.py's own setting, else the build config, else the index."""
    run = _dig(data, 'tool', 'coverage', 'run')
    candidates = (
        _strings(_dig(run, 'source')) or _strings(_dig(run, 'source_pkgs'))
        or _setuptools_packages(data) or discover_source_packages(project_root)
    )
    valid = []
    for candidate in candidates:
        try:
            valid.append(validate_source_root(candidate, project_root))
        except InvalidSourceRoot:
            pass
    return valid


def _write_atomic(path: Path, text: str) -> None:
    """Replace *path* with *text* via a same-directory temp file; refuse a symlink; no half-written file."""
    if path.is_symlink():
        raise UnsafePathError('refusing symlink')
    exists = path.exists()
    if exists and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.via-tmp-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:
            handle.write(text)
        if exists:
            shutil.copymode(path, temp)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def write_generated(project_root: str, name: str, text: str) -> Path:
    """Write a VIA-owned file into `.via/js/`, replacing any earlier one atomically (refuses a symlinked `.via`)."""
    target = ensure_via_subdir(project_root, ('js',)) / name
    _write_atomic(target, text)
    return target


def generate_files(project_root: str) -> None:
    """Regenerate the VIA-owned files in `.via/js` so they always match the installed version."""
    files = {name: (resources.files('via') / 'data' / 'js' / name).read_text(encoding='utf-8')
             for name in GENERATED_FILES}
    files['Taskfile.via.yml'] = taskfile_text()
    for name, text in files.items():
        write_generated(project_root, name, text)


def _guarded(path: Path, fix: str, action) -> bool:
    """Run *action*; on a write failure print the AC6 error for *path* and return False."""
    try:
        action()
    except (OSError, UnsafePathError, ValueError) as exc:
        reason = getattr(exc, 'strerror', None) or str(exc)
        print(f'Error: cannot write {path}: {reason}. Fix: {fix}', file=sys.stderr)
        return False
    return True


def _joined(text: str, addition: str) -> str:
    return text + ('' if text.endswith('\n') or not text else '\n') + addition


def _append(path: Path, addition: str, fix: str) -> bool:
    """Append *addition* to the owner file *path*; on failure print the AC6 error and return False."""
    def action() -> None:
        _write_atomic(path, _joined(path.read_text(encoding='utf-8'), addition))
    return _guarded(path, fix, action)


def _taskfile_edit(text: str) -> str:
    """'present', 'append' or 'manual': the only shapes decided without a YAML parser.

    'present' is exactly the entry VIA writes. 'append' needs a plain single-document block mapping with
    no `includes` key of its own, so adding a top-level key cannot clash. Anything else is 'manual'.
    """
    if re.search(r'^includes\s*:', text, re.M):
        return 'present' if re.search(r'^' + re.escape(INCLUDE_BLOCK), text, re.M) else 'manual'
    first = next((line for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')), '')
    if re.search(r'^(---|\.\.\.)', text, re.M) or re.search(r'^ *\t', text, re.M) or first.startswith(('{', '[')):
        return 'manual'
    return 'append'


class CoverageInstallTarget(InstallTarget):
    """`via install coverage`: owner-visible setup only; the VIA-owned files live in gitignored `.via/js/`."""

    def __init__(self, project_root: Optional[str] = None):
        self.root = Path(project_root).resolve() if project_root else Path.cwd().resolve()

    def _install_source(self) -> bool:
        path = self.root / PYPROJECT
        if not path.is_file():
            print(f'Note: no {PYPROJECT}. Add it by hand:\n{SOURCE_HINT}')
            return True
        data = _read_toml(path)
        if data is None:
            print(f'Note: {PYPROJECT} could not be read as TOML, left unchanged. Add it by hand:\n{SOURCE_HINT}')
            return True
        if 'coverage' in (_dig(data, 'tool', 'via') or {}):
            print('Note: [tool.via.coverage] already present, left unchanged.')
            return True
        source = _seed_source(data, str(self.root))
        if not source:
            print(f'Note: no source packages found; set [tool.via.coverage] source by hand:\n{SOURCE_HINT}')
            return True
        addition = f'[tool.via.coverage]\nsource = {json.dumps(source)}\n'
        try:
            tomllib.loads(_joined(path.read_text(encoding='utf-8'), addition))
        except (OSError, ValueError):  # e.g. an inline `tool.via` table: appending would make invalid TOML
            print(f'Note: {PYPROJECT} left unchanged (the table cannot be appended safely). Add it by hand:\n{addition}')
            return True
        return _append(path, addition, FIX_SOURCE)

    def _install_generated(self) -> bool:
        return _guarded(self.root / '.via' / 'js', FIX_SOURCE, lambda: generate_files(str(self.root)))

    def _install_taskfile(self) -> bool:
        path = self.root / TASKFILE
        try:
            action = _taskfile_edit(path.read_text(encoding='utf-8')) if path.is_file() else 'none'
        except (OSError, ValueError):
            action = 'manual'
        if action == 'append':
            return _append(path, INCLUDE_BLOCK, FIX_INCLUDE)
        if action == 'manual':
            print(f'Note: {TASKFILE} left unchanged. Add this entry to it by hand:\n{INCLUDE_BLOCK}')
        elif action == 'none':
            print(f'Note: no {TASKFILE}. Run these from your own task or CI:')
            print('\n'.join(f'  {command}' for command in CAPTURE_COMMANDS))
        return True

    def install(self, global_install: bool = False) -> int:
        if not (self._install_source() and self._install_generated() and self._install_taskfile()):
            return EXIT_ERROR
        print(f'Add this to your Vitest config once: {SETUP_FILES_LINE}')
        return EXIT_SUCCESS

    def uninstall(self, global_install: bool = False) -> int:
        print(f'Note: VIA never removes owner files. Delete [tool.via.coverage] from {PYPROJECT} and the '
              f'{GENERATED_TASKFILE} include from {TASKFILE} by hand.')
        return EXIT_SUCCESS

    def status(self) -> int:
        data = _read_toml(self.root / PYPROJECT)
        installed = 'coverage' in (_dig(data, 'tool', 'via') or {})
        print(f'via coverage status: [tool.via.coverage] {"present" if installed else "absent"}')
        return EXIT_SUCCESS if installed else EXIT_ERROR
