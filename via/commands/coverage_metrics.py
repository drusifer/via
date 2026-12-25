"""Common quality signal policy for scoped symbol measurements."""

LOW_COVERED_SYMBOLS = 15
LOW_SYMBOLS_PER_SECOND = 25.0


def is_low_coverage(covered: int, symbols_per_second: float | None) -> bool:
    """True for a test that covers few symbols outright or too few per second of its runtime."""
    return covered <= LOW_COVERED_SYMBOLS or (
        symbols_per_second is not None and symbols_per_second < LOW_SYMBOLS_PER_SECOND
    )


def low_coverage_policy() -> dict:
    """The thresholds `is_low_coverage` applies, for the report to draw the same region."""
    return {'symbols': LOW_COVERED_SYMBOLS, 'per_second': LOW_SYMBOLS_PER_SECOND}


def classify_test(
    dur: float, cov: int, sps: float | None, uniq: int, contained: bool, overlap_pct: float,
    mocks_only: bool, slow_threshold: float, has_smell: bool = False, shared_fixture_cov: bool = False,
) -> str:
    if dur >= slow_threshold and cov == 0:
        if shared_fixture_cov:
            return 'smelly-assert' if has_smell else 'ok'
        return 'slow-zero'
    if dur >= slow_threshold and is_low_coverage(cov, sps):
        return 'slow-low'
    if dur >= slow_threshold and (contained or overlap_pct >= 85.0):
        return 'slow-overlap'
    if dur >= slow_threshold and uniq == 0:
        return 'slow-0uniq'
    if mocks_only:
        return 'mocks-only'
    return 'smelly-assert' if has_smell else 'ok'
