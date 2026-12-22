"""The exact local source used by the Chromium JavaScript pilot."""

import hashlib
from pathlib import Path

from .untrusted_json import UntrustedJsonError, read_file_under

APP_PATH = 'via/web/static/app.js'
APP_SOURCE_LIMIT = 256 * 1024
PILOT_SPEC = 'tests/e2e/app.spec.js'
PILOT_CASES = {
    ('Query Flow', 'glob query returns matching result card'): 'query',
    ('Status Bar', 'loads and shows indexed directory info'): 'status',
}


def read_app_source(root: str | Path) -> bytes | None:
    try:
        return read_file_under(str(root), APP_PATH, APP_SOURCE_LIMIT)
    except UntrustedJsonError:
        return None


def source_digest(source: bytes | None) -> str | None:
    return hashlib.sha256(source).hexdigest() if source is not None else None
