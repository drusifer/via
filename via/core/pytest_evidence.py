"""Lightweight fingerprint protocol shared by managed coverage and the pytest plugin."""

import hashlib
from dataclasses import dataclass
from typing import Callable

from .untrusted_json import UntrustedJsonError, is_clean_string, parse_untrusted_json, read_file_under

PYTEST_EVIDENCE_CAPTURE_ENV = 'VIA_PYTEST_EVIDENCE_CAPTURE'
PYTEST_EVIDENCE_PLAN_ENV = 'VIA_PYTEST_EVIDENCE_PLAN'
MAX_EVIDENCE_SOURCE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class PytestEvidenceCapture:
    """Private managed-run provenance for an attempted default-scope pytest capture."""

    capture_id: str
    plan: dict[str, tuple[str, ...]]
    revisions: dict[str, str]

    def matches(self, outcome: dict) -> bool:
        return (
            bool(self.revisions) and outcome.get('evidence_complete') is True
            and outcome.get('evidence_capture_id') == self.capture_id
            and outcome.get('evidence_revisions') == self.revisions
        )


def evidence_revision(paths: tuple[str, ...], read: Callable[[str], bytes | None]) -> str | None:
    digest = hashlib.sha256()
    for path in paths:
        source = read(path)
        if source is None:
            return None
        digest.update(path.encode() + b'\0' + hashlib.sha256(source).digest())
    return digest.hexdigest()


def pytest_session_revisions(root: str, plan_json: str) -> dict[str, str]:
    """Recompute the bounded parent-supplied capture plan without importing application code."""
    if len(plan_json) > 16_384:
        return {}
    try:
        plan = parse_untrusted_json(plan_json, max_depth=4)
    except UntrustedJsonError:
        return {}
    if not isinstance(plan, dict) or len(plan) > 32:
        return {}
    contents: dict[str, bytes | None] = {}

    def read(path: str) -> bytes | None:
        if path not in contents:
            try:
                contents[path] = read_file_under(root, path, MAX_EVIDENCE_SOURCE_BYTES)
            except UntrustedJsonError:
                contents[path] = None
        return contents[path]

    revisions = {}
    for key, paths in plan.items():
        if not is_clean_string(key, 1024) or not isinstance(paths, list) or not 1 <= len(paths) <= 8:
            return {}
        if not all(is_clean_string(path, 1024) and ':' not in path and '\\' not in path for path in paths):
            return {}
        if len(set(contents).union(paths)) > 16:
            return {}
        revision = evidence_revision(tuple(paths), read)
        if revision is not None:
            revisions[key] = revision
    return revisions
