"""Revision-scoped links between stable test identities and asserted targets."""

from dataclasses import dataclass

from via.core.untrusted_json import is_clean_string, is_int_in


@dataclass(frozen=True)
class TestEvidence:
    __test__ = False

    runner: str
    test_id: str
    target_kind: str
    target_key: str
    target_revision: str
    evidence_kind: str
    source: str
    source_path: str
    source_line: int
    source_revision: str
    run_key: str
    attempt: int
    capture_scope: str
    test_result: str
    assertion_result: str
    expected_failure: bool = False
    flaky: bool = False

    def __post_init__(self) -> None:
        for value, maximum in (
            (self.runner, 32), (self.test_id, 4096), (self.target_key, 1024),
            (self.source, 64), (self.source_path, 1024), (self.run_key, 200),
        ):
            if not is_clean_string(value, maximum):
                raise ValueError("invalid test evidence identity")
        if (
            self.target_kind not in ('requirement', 'element')
            or self.evidence_kind not in ('assertion', 'interaction', 'presence')
            or self.capture_scope not in ('complete', 'partial')
            or self.test_result not in ('pass', 'fail', 'error', 'skip')
            or self.assertion_result not in ('passed', 'failed', 'unverified')
            or not is_int_in(self.source_line, 1, 1_000_000)
            or not is_int_in(self.attempt, -1, 255)
            or any(not is_clean_string(rev, 64) or len(rev) != 64
                   or any(ch not in '0123456789abcdef' for ch in rev)
                   for rev in (self.target_revision, self.source_revision))
            or self.source_path.startswith('/')
            or any(ch in self.source_path for ch in ':\\')
            or any(part in ('', '.', '..') for part in self.source_path.split('/'))
            or any(type(flag) is not bool for flag in (self.expected_failure, self.flaky))
        ):
            raise ValueError("invalid test evidence details")

    def verifies_assertion(self) -> bool:
        """Whether the observation can verify an assertion once freshness is established."""
        return (
            self.evidence_kind == 'assertion' and self.capture_scope == 'complete'
            and self.assertion_result == 'passed' and self.test_result == 'pass'
            and not self.expected_failure
        )
