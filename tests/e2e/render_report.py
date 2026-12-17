"""Render a test-quality report page from a payload (JSON file) for the Playwright report spec.

usage: python tests/e2e/render_report.py PAYLOAD.json OUT.html
"""

import json
import sys
from pathlib import Path

from via.commands.coverage_report import render_test_quality_html

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
Path(sys.argv[2]).write_text(render_test_quality_html(payload), encoding="utf-8")
