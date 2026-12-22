"""Common quality signal policy for scoped symbol measurements."""


def classify_test(
    dur: float, cov: int, sps: float | None, uniq: int, contained: bool, overlap_pct: float,
    mocks_only: bool, slow_threshold: float, has_smell: bool = False, shared_fixture_cov: bool = False,
) -> str:
    if dur >= slow_threshold and cov == 0:
        if shared_fixture_cov:
            return 'smelly-assert' if has_smell else 'ok'
        return 'slow-zero'
    if dur >= slow_threshold and (cov <= 15 or (sps is not None and sps < 25.0)):
        return 'slow-low'
    if dur >= slow_threshold and (contained or overlap_pct >= 85.0):
        return 'slow-overlap'
    if dur >= slow_threshold and uniq == 0:
        return 'slow-0uniq'
    if mocks_only:
        return 'mocks-only'
    return 'smelly-assert' if has_smell else 'ok'
