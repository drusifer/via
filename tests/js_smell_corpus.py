"""Sprint 29 Task 5.1: loader and generators for the JS assertion-smell fixture corpus.

The corpus lives in ``tests/fixtures/js_smells/`` (see its README.md). This module is the
single place that knows its layout, so Task 5.2/5.3 tests do not re-derive it. It contains
no analyzer logic: ``manifest.json`` is the oracle.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

CORPUS_DIR = Path(__file__).parent / 'fixtures' / 'js_smells'
VARIANT_EXT = {'js': 'js', 'ts': 'ts', 'tsx': 'tsx'}
DEEP_KINDS = (
    'nested_if',
    'nested_describe',
    'nested_parens',
    'member_chain_selfcompare',
    'nested_callbacks',
    'long_binary',
)

Row = Tuple[str, int, List[str], List[str]]


def load_manifest() -> dict:
    """Return the parsed ``manifest.json``."""
    return json.loads((CORPUS_DIR / 'manifest.json').read_text(encoding='utf-8'))


def variant_path(base: str, variant: str) -> Path:
    """Path of fixture ``base`` in variant ``js`` | ``ts`` | ``tsx``."""
    return CORPUS_DIR / variant / f'{base}.test.{VARIANT_EXT[variant]}'


def iter_cases() -> Iterator[Tuple[str, str, Path, List[Row]]]:
    """Yield ``(base, variant, path, rows)`` for every manifest file in every committed variant."""
    for base, spec in load_manifest()['files'].items():
        for variant in VARIANT_EXT:
            yield base, variant, variant_path(base, variant), [tuple(r) for r in spec['rows']]


def sweep_copy(base: str, dest_dir: Path, ext: str) -> Path:
    """Copy the plain-JS fixture ``base`` to ``dest_dir`` under ``.<ext>`` (grammar sweep: same bytes, other grammar)."""
    dest = dest_dir / f'{base}.sweep.test.{ext}'
    shutil.copyfile(variant_path(base, 'js'), dest)
    return dest


def build_deep(kind: str, depth: int = 10_000) -> str:
    """Return the source of a ``depth``-deep nesting fixture of ``kind`` (C26: iterative walks)."""
    if kind == 'nested_if':
        core = 'if (a) {' * depth + 'expect(1 + 1).toBe(2);' + '}' * depth
    elif kind == 'nested_describe':
        return (
            "describe('d', () => {" * depth
            + "it('leaf', () => { expect(1 + 1).toBe(2); });"
            + '});' * depth
            + '\n'
        )
    elif kind == 'nested_parens':
        core = 'expect(' + '(' * depth + '1 + 1' + ')' * depth + ').toBe(2);'
    elif kind == 'member_chain_selfcompare':
        chain = 'a' + '.b' * depth
        core = f'expect({chain}).toBe({chain});'
    elif kind == 'nested_callbacks':
        core = 'run(() => {' * depth + 'expect(1 + 1).toBe(2);' + '});' * depth
    elif kind == 'long_binary':
        core = 'expect(1' + ' + 1' * depth + ').toBe(2);'
    else:
        raise ValueError(f'unknown deep kind: {kind!r}')
    return f"describe('deep', () => {{ it('{kind}', () => {{ {core} }}); }});\n"


def expected_deep() -> Dict[str, dict]:
    """Manifest expectations for the deep kinds."""
    return load_manifest()['deep']['kinds']
