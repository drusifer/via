"""What VIA needs but was not given, and how to produce it (shared by the CLI, report and web API).

TLDR:
    `MissingInput` is one piece of guidance (what is missing, why it matters, the command that produces
    it). `index_missing_inputs(store)` derives that guidance from index state alone, so the report and
    the web UI call one function and never re-word it. Lives in `via.core` so `via.web` and
    `via.commands` can both import it without depending on each other.
"""

from dataclasses import dataclass
from typing import Dict, List

CORE_NOTE = (
    "Also set COVERAGE_CORE=ctrace (or `[run] core = ctrace`): the default core can skip test contexts"
)
HOW_COVERAGE = (
    "pytest --cov=<pkg> --cov-context=test   (replace <pkg> with your package; writes .coverage, one context per test)\n"
    "unittest: set dynamic_context = test_function under [run] in .coveragerc, then coverage run -m unittest discover\n"
    + CORE_NOTE
)
HOW_COVERAGE_CI = "coverage json --show-contexts -o coverage.json"
HOW_COVERAGE_JSON = "coverage json --show-contexts -o coverage.json   (run it on a .coverage recorded with --cov-context=test)"
HOW_JUNIT = "pytest --junitxml=junit.xml"
HOW_BOTH = "pytest --cov=<pkg> --cov-context=test --junitxml=junit.xml   (one run writes both files)\n" + CORE_NOTE
IMPORT_STEP = "Then import it: via coverage import-contexts"


@dataclass(frozen=True)
class MissingInput:
    """One thing VIA needs but was not given, with how to produce it."""

    what: str
    why: str
    how: str
    blocking: bool = True
    also: str = ''  # an alternative way to produce the same input, rendered as "For a CI artifact:"
    repair: bool = False  # a non-blocking Note whose how is a repair, not an addition

    def render(self) -> str:
        label = 'Fix' if self.blocking or self.repair else 'To add them'  # a plain Note offers an addition
        lines = [f"{'Missing' if self.blocking else 'Note'}: {self.what}", f"  Why: {self.why}"]
        pad = ' ' * (len(label) + 4)
        lines += [
            f"  {label}: {line}" if i == 0 else f"{pad}{line}"
            for i, line in enumerate(self.how.splitlines())
        ]
        if self.also:
            lines.append(f"  For a CI artifact: {self.also}")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, object]:
        """Fields plus the pre-rendered `text`, so a UI shows it as plain text and never re-words it."""
        return {
            'what': self.what, 'why': self.why, 'how': self.how, 'blocking': self.blocking,
            'also': self.also, 'text': self.render(),
        }


SETUP_FILES_LINE = "setupFiles: ['./.via/js/via_vitest_setup.mjs']"
SOURCE_HINT = '[tool.via.coverage]\nsource = ["<your package>"]'


def missing_js_setup(run_command: str) -> MissingInput:
    """AC5: Vitest data is absent, so say how to get the setup file and the one line the owner adds."""
    return MissingInput(
        what="JavaScript per-test data (the Vitest setup file has not recorded anything)",
        why="VIA reads which lines each Vitest test runs from .via/js/cov, written by the setup file only when "
            "VIA_CAPTURE is set (the via:vitest task sets it).",
        how=f"via install   (writes .via/js/via_vitest_setup.mjs)\nAdd this once to your Vitest config: {SETUP_FILES_LINE}\n"
            f"Then run: {run_command}",
        blocking=False,
    )


def missing_source() -> MissingInput:
    """AC2: `[tool.via.coverage] source` is unseeded, so say how to set it."""
    return MissingInput(
        what="source packages ([tool.via.coverage] source is not set in pyproject.toml)",
        why="VIA reports on the Python code under these packages; without them it cannot tell which code is yours.",
        how=f"via install   (seeds it from your coverage or build config)\nor add it by hand:\n{SOURCE_HINT}\n"
            "or pass --source for this run",
    )


def missing_playwright(run_command: str) -> MissingInput:
    return MissingInput(
        what="Playwright results (.via/js/playwright.json not found)",
        why="VIA reports browser test outcomes from the Playwright JSON report; they are optional.",
        how=run_command,
        blocking=False,
    )


def playwright_not_imported(reason: str) -> MissingInput:
    """A Playwright report was found but could not be imported; say why in plain words and how to fix it."""
    if reason == 'invalid-project':
        why = "the report has no named project, and VIA needs the project name to tell browsers apart."
        how = "name a project in your Playwright config, e.g. projects: [{ name: 'chromium' }], then run the Playwright task again"
    else:
        why = "the report is incomplete or is not in the format the Playwright JSON reporter writes."
        how = "run the Playwright task again so the JSON reporter writes a full report"
    return MissingInput(
        what="Playwright results (.via/js/playwright.json could not be imported)", why=why, how=how, blocking=False,
    )


def index_missing_inputs(store) -> List[MissingInput]:
    """What the index lacks for a useful report, from stored state alone (no files are read).

    The report and the web UI know database state, not files, so both call this one function and
    differ only in the store they pass. Every Fix ends with the `via coverage import-contexts` step.
    Returns [] when per-test coverage and test results are both present.
    """
    has_edges, has_runs = store.index_has_inputs()
    if has_edges and has_runs:
        return []
    if not has_edges and not has_runs:
        item = MissingInput(
            what="per-test coverage data (nothing has been imported into this index)",
            why="VIA maps tests to the code they exercise; that needs coverage recorded per test (coverage.py dynamic contexts).",
            how=HOW_BOTH + "\n" + IMPORT_STEP,
        )
    elif not has_edges:
        item = MissingInput(
            what="per-test contexts (test results are imported but no test is linked to any code)",
            why="no test is recorded against any line, so VIA cannot say which test covers what.",
            how=HOW_COVERAGE + "\n" + IMPORT_STEP,
        )
    else:
        item = MissingInput(
            what="test results (coverage is imported without pass/fail or duration)",
            why="VIA records status and duration per test from a JUnit XML report; slow-test and failing-test views stay empty without it.",
            how=HOW_JUNIT + "\n" + IMPORT_STEP,
            blocking=False,
        )
    return [item]
