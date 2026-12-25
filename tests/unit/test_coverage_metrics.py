"""One definition of "low coverage": the classifier, the payload and the drawn zone all read the same constants."""

import pytest

from via.commands.coverage_metrics import (
    LOW_COVERED_SYMBOLS,
    LOW_SYMBOLS_PER_SECOND,
    classify_test,
    is_low_coverage,
    low_coverage_policy,
)


def _slow(cov, sps):
    return classify_test(1.0, cov, sps, uniq=1, contained=False, overlap_pct=0.0, mocks_only=False, slow_threshold=0.5)


@pytest.mark.parametrize('covered, per_second, low', [
    (LOW_COVERED_SYMBOLS, 1000.0, True),
    (LOW_COVERED_SYMBOLS + 1, 1000.0, False),
    (LOW_COVERED_SYMBOLS + 1, LOW_SYMBOLS_PER_SECOND - 0.1, True),
    (LOW_COVERED_SYMBOLS + 1, LOW_SYMBOLS_PER_SECOND, False),
    (LOW_COVERED_SYMBOLS + 1, None, False),
])
def test_the_classifier_applies_the_shared_low_coverage_rule(covered, per_second, low):
    assert is_low_coverage(covered, per_second) is low
    assert (_slow(covered, per_second) == 'slow-low') is low


def test_the_policy_published_to_the_report_is_the_rule_the_classifier_applies():
    policy = low_coverage_policy()

    assert policy == {'symbols': LOW_COVERED_SYMBOLS, 'per_second': LOW_SYMBOLS_PER_SECOND}
    assert _slow(policy['symbols'], 1e9) == 'slow-low'
    assert _slow(policy['symbols'] + 1, 1e9) == 'ok'
