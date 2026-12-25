"""Validation of retained coverage-breadth bands.

The projection computes the twenty five-point breadth bands; run history retains them. A retained band set is
untrusted input, so it is kept whole and exact or not at all. Nothing here reads source or runs tests.
"""

import math
from typing import Any, List, Optional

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


def clean_breadth_bands(value: Any) -> Optional[List[List[Any]]]:
    """The twenty `[count, seconds, missing]` bands as copies, or None when any band is invalid."""
    if isinstance(value, list) and len(value) == 20 and all(_valid_bin(row) for row in value):
        return [list(row) for row in value]
    return None
