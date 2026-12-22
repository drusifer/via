"""Compact coverage-breadth bands from the report's existing symbol links.

The scoring and identities match the report JavaScript: per-language full
inventories, geometric symbol/file shares, and the exact VIA bookkeeping
exclusion. No source reads, indexing, or test execution occurs here.
"""

import math
from collections import defaultdict
from typing import Any, Dict, List, Optional

LANGUAGES = ('python', 'javascript')
MAX_SAFE_COUNT = 2 ** 53 - 1


def _finite_number(value: Any) -> bool:
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def _valid_bin(row: Any) -> bool:
    if not isinstance(row, list) or len(row) != 3:
        return False
    count, seconds, missing = row
    if type(count) is not int or type(missing) is not int or not 0 <= missing <= count <= MAX_SAFE_COUNT:
        return False
    if seconds is None:
        return missing < count  # An unavailable sum must not turn an empty/all-missing bin into evidence.
    if not _finite_number(seconds) or seconds < 0:
        return False
    return seconds == 0 or missing < count


def clean_breadth_by_lang(value: Any) -> Dict[str, List[List[Any]]]:
    """Keep whole, exact 20-band arrays only; never return a silently partial language."""
    if not isinstance(value, dict):
        return {}
    return {
        lang: [list(row) for row in value[lang]] for lang in LANGUAGES
        if isinstance(value.get(lang), list) and len(value[lang]) == 20 and all(_valid_bin(row) for row in value[lang])
    }


def clean_breadth_bands(value: Any) -> Optional[List[List[Any]]]:
    if isinstance(value, list) and len(value) == 20 and all(_valid_bin(row) for row in value):
        return [list(row) for row in value]
    return None


def _symbol_identity(row: Any, language: str) -> Optional[tuple]:
    if not isinstance(row, list) or len(row) < 3 or not isinstance(row[0], str):
        return None
    if row[1] not in ('function', 'class', 'method') or not isinstance(row[2], list):
        return None
    if (row[3] if len(row) > 3 else 'python') != language:
        return None
    file, separator, name = row[0].partition(':')
    file = file.replace('\\', '/')
    if file.startswith('./'):
        file = file[2:]
    if not file or not separator or not name or (language == 'python' and file == 'via/pytest_plugin.py'):
        return None
    return file, file + ':' + name


def _link_index(value: Any, count: int) -> Optional[int]:
    if not _finite_number(value) or value != int(value) or not 0 <= value < count:
        return None
    return int(value)


def _symbol_evidence(tests: List[Dict[str, Any]], symbols: List[List[Any]], language: str) -> tuple:
    inventory, links = {}, defaultdict(set)
    for row in symbols:
        identity = _symbol_identity(row, language)
        if identity is None:
            continue
        file, key = identity
        inventory[key] = file
        for value in row[2]:
            index = _link_index(value, len(tests))
            if index is not None and tests[index].get('lang', 'python') == language:
                links[index].add(key)
    return inventory, links


def _passing(test: Dict[str, Any]) -> bool:
    named = isinstance(test.get('test_id'), str) and bool(test['test_id'])
    return (
        named and test.get('status') == 'pass' and not test.get('failed') and not test.get('skipped')
        and test.get('flag') not in ('failed', 'skipped')
    )


def _language_bins(tests: List[Dict[str, Any]], symbols: List[List[Any]], language: str) -> List[List[Any]]:
    inventory, links = _symbol_evidence(tests, symbols, language)
    file_count = len(set(inventory.values()))
    ranked = []
    for index, covered in links.items():
        test = tests[index]
        if not _passing(test):
            continue
        files = {inventory[key] for key in covered}
        score = 100 * math.sqrt((len(covered) / len(inventory)) * (len(files) / file_count))
        # JavaScript string comparisons order UTF-16 code units, including non-BMP test names.
        ranked.append((score, test['test_id'].encode('utf-16-be', errors='surrogatepass'), test.get('dur')))
    bins = [[0, 0, 0] for _ in range(20)]
    for score, _, duration in sorted(ranked, key=lambda entry: (entry[0], entry[1])):
        row = bins[min(19, math.floor(score / 5))]
        row[0] += 1
        if not _finite_number(duration) or duration < 0:
            row[2] += 1
        elif row[1] is not None:
            total = row[1] + duration
            row[1] = total if _finite_number(total) else None
    return bins


def build_breadth_by_lang(
    tests: List[Dict[str, Any]], symbols: List[List[Any]], languages: List[Dict[str, Any]],
) -> Dict[str, List[List[Any]]]:
    """Twenty `[count, recorded_seconds, missing_count]` rows, narrow to broad.

    Only current measured languages are present; a measured language with no
    rankable tests has twenty zero rows. A duration-sum overflow is null, never
    fabricated as zero or Infinity.
    """
    current = {
        entry.get('id') for entry in languages
        if entry.get('id') in LANGUAGES and entry.get('ran') is True and entry.get('status') in (None, 'ran')
    }
    return clean_breadth_by_lang({lang: _language_bins(tests, symbols, lang) for lang in LANGUAGES if lang in current})
