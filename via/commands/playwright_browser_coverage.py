"""Admission for the two managed Chromium JavaScript pilot cases."""

from dataclasses import dataclass
from pathlib import Path

from via.core.playwright_source import PILOT_CASES, PILOT_SPEC, read_app_source, source_digest
from via.core.untrusted_json import UntrustedJsonError, is_int_in, parse_untrusted_json, read_file_under

APP_URL = 'http://localhost:18765/static/app.js'
PILOT_DIR_ENV = 'VIA_PLAYWRIGHT_JS_DIR'
PILOT_ID_ENV = 'VIA_PLAYWRIGHT_JS_RUN'
_MAX_ARTIFACT = 256 * 1024
_MAX_SNAPSHOTS = 8


@dataclass(frozen=True)
class BrowserSourceCapture:
    directory: Path
    capture_id: str
    source: bytes | None

    @property
    def source_digest(self) -> str | None:
        return source_digest(self.source)


def load_browser_lines(root: Path, details: dict, capture: BrowserSourceCapture | None) -> tuple[str, set[int]]:
    """Check managed origin, configured test/attempt, exact source and bounded line data."""
    name = PILOT_CASES.get(tuple(details['title_path']))
    if (capture is None or name is None or details['project'] != 'chromium'
            or details['spec_path'] != PILOT_SPEC or details['repeat_index'] != 0):
        return 'not-collected', set()
    if capture.source is None or read_app_source(root) != capture.source:
        return 'unavailable', set()
    if len(details['attempts']) != 1 or details['attempts'][0]['retry'] != 0:
        return 'unavailable', set()
    try:
        raw = read_file_under(str(capture.directory), f'{name}.json', _MAX_ARTIFACT)
        artifact = parse_untrusted_json(raw, max_depth=5)
    except UntrustedJsonError:
        return 'unavailable', set()
    if (not isinstance(artifact, dict) or not is_int_in(artifact.get('version'), 1, 1)
            or artifact.get('capture') != capture.capture_id):
        return 'unavailable', set()
    entries = artifact.get('sources')
    if not isinstance(entries, list) or not 1 <= len(entries) <= _MAX_SNAPSHOTS:
        return 'unavailable', set()
    digest = capture.source_digest
    max_line = capture.source.count(b'\n') + 1
    lines = set()
    for row in entries:
        if (not isinstance(row, dict) or row.get('url') != APP_URL or row.get('sha256') != digest
                or not isinstance(row.get('lines'), list) or len(row['lines']) > max_line
                or any(not is_int_in(line, 1, max_line) for line in row['lines'])):
            return 'unavailable', set()
        lines.update(row['lines'])
    return 'measured', lines
