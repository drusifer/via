"""Write the per-test results a project's own test run reports: a JUnit XML file, the one results format."""

from pathlib import Path
from xml.etree import ElementTree as ET

_CHILD = {"fail": "failure", "error": "error", "skip": "skipped"}


def write_junit(path, runs: dict) -> Path:
    """Write `{test_id: {status, duration_seconds, last_run_at}}` as JUnit XML (`file::[Class::]name` ids)."""
    path = Path(path)
    suites: dict[str, ET.Element] = {}
    for test_id, run in runs.items():
        file, *middle, name = test_id.split("::")
        stamp = str(run.get("last_run_at") or "2026-01-01T00:00:00")
        suite = suites.setdefault(stamp, ET.Element("testsuite", timestamp=stamp))
        dotted = ".".join([Path(file).with_suffix("").as_posix().replace("/", "."), *middle])
        case = ET.SubElement(
            suite, "testcase", classname=dotted, name=name, file=file, time=str(run.get("duration_seconds", 0.0)),
        )
        if run.get("status") in _CHILD:
            ET.SubElement(case, _CHILD[run["status"]])
    root = ET.Element("testsuites")
    root.extend(suites.values())
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return path
