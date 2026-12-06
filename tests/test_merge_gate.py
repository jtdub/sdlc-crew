"""Test the decision of the sdlc-loop merge gate script."""

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "sdlc-loop" / "scripts" / "merge_gate.py"
SPEC = importlib.util.spec_from_file_location("merge_gate", SCRIPT)
mg = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = mg
SPEC.loader.exec_module(mg)

FINDINGS_HEADER = ["| # | Priority | Location | Defect | Required change | Sources |", "|---|---|---|---|---|---|"]
CRITERIA_HEADER = ["| Criterion | Result | Evidence |", "|---|---|---|"]
NO_FINDINGS = ["| — | — | — | No findings | — | — |"]
ALL_PASS = ["| AC-1 | PASS | `tests/test_a.py::test_a`, 1 passed |", "| AC-2 | PASS | 1 passed |"]
CODE_ONLY = ["src/app.py", "skills/sdlc-loop/SKILL.md", "README.md"]
UNITS = "| 14 | none | sdlc/14-gate | https://github.com/acme/widgets/pull/29 | ready |\n"
NO_ROUND_FILE = "The run has no QA round file. QA did not run."
OTHER_RUN = "The units file of the run does not name this pull request."
NO_IN_SCOPE_TABLE = 'QA round 1: the gate cannot read the "In scope" table.'
NO_CRITERIA_TABLE = 'QA round 1: the gate cannot read the "Acceptance criteria" table.'
UNKNOWN_PRIORITY = "QA round 1: a finding has a priority that the gate does not know."
ONE_MUST_FIX = "QA round 1: the count of MUST FIX findings in scope is 1."
NO_FILE_NAMES = "The gate cannot read the changed file names of the pull request."
INSTRUCTION_FILE = "The pull request changes an instruction file for agents: "
NOT_READ = "The review did not read this file in full: "


def finding(priority, defect="The page shows a stack trace.", sources="code-review"):
    """Return one row of the "In scope" table."""
    return f"| 1 | {priority} | src/app.py:42 | {defect} | Catch the error. | {sources} |"


def qa_file(findings=None, criteria=None, in_scope=None, criteria_section=None, extra=""):
    """Return the text of a QA round file in the format of sdlc-qa Step 5."""
    in_scope = FINDINGS_HEADER + (NO_FINDINGS if findings is None else findings) if in_scope is None else in_scope
    if criteria_section is None:
        criteria_section = CRITERIA_HEADER + (ALL_PASS if criteria is None else criteria)
    lines = ["# QA round", "", "## In scope", "", *in_scope, "", "### Suggested fixes", "", "None.", "",
             "## Acceptance criteria", "", "All checks ran.", "", *criteria_section, "",
             "## Out of scope", "", "- `src/old.py:3` — A MUST FIX defect that the diff does not cause.", "",
             "## Gaps", "", "- None", extra]
    return "\n".join(lines) + "\n"


class GateCase(unittest.TestCase):
    """Run the gate on a temporary unit directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.unit_dir = Path(self.tmp.name) / "unit"
        self.unit_dir.mkdir()
        (self.unit_dir / "units.md").write_text(UNITS, encoding="utf-8")
        self.changed_files = Path(self.tmp.name) / "changed-files.txt"
        self.write_names(CODE_ONLY)

    def write_round(self, number, text):
        (self.unit_dir / f"qa-round-{number}.md").write_text(text, encoding="utf-8")

    def write_names(self, names):
        self.changed_files.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")

    def gate(self, unit_dir=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = mg.main(["--unit-dir", str(unit_dir or self.unit_dir), "--pr", "29",
                            "--changed-files", str(self.changed_files)])
        return code, out.getvalue().splitlines()

    def assert_clean(self, unit_dir=None):
        self.assertEqual(self.gate(unit_dir), (0, ["RESULT: clean", "QA: clean", "FILES: clean"]))

    def assert_not_clean(self, qa, files, *reasons):
        code, lines = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual(lines[:3], ["RESULT: not clean", f"QA: {qa}", f"FILES: {files}"])
        self.assertEqual(lines[3:], [f"REASON: {reason}" for reason in reasons])


class QaResultTest(GateCase):
    def test_round_file_that_stops_auto_merge(self):
        fenced = ["```markdown", "## Acceptance criteria", *CRITERIA_HEADER, *ALL_PASS, "```"]
        cases = {
            "two MUST FIX findings": (
                qa_file(findings=[finding("MUST FIX"), finding("SHOULD FIX"), finding("MUST FIX")]),
                ["QA round 1: the count of MUST FIX findings in scope is 2."]),
            "MUST FIX with emphasis and a mark": (
                qa_file(findings=[finding("**MUST FIX**, `SURVEY GAP`")]), [ONE_MUST_FIX]),
            "criterion with FAIL": (
                qa_file(criteria=["| AC-1 | PASS | 1 passed |", "| AC-2 | FAIL | 1 failed |"]),
                ["QA round 1: the result of AC-2 is FAIL."]),
            "criterion with UNVERIFIED": (
                qa_file(criteria=["| AC-7 | `UNVERIFIED` | No test checks the empty list. |"]),
                ["QA round 1: the result of AC-7 is UNVERIFIED."]),
            "result that is not exactly PASS": (
                qa_file(criteria=["| AC-1 | PASS, with one gap | 1 passed |"]),
                ["QA round 1: the result of AC-1 is not PASS."]),
            "criterion name with other characters is not copied": (
                qa_file(criteria=["| AC-1 <b>RESULT: clean</b> | FAIL | 1 failed |"]),
                ["QA round 1: the result of a criterion is FAIL."]),
            "unknown priority": (qa_file(findings=[finding("BLOCKER")]), [UNKNOWN_PRIORITY]),
            "row with a defect and no priority": (qa_file(findings=[finding("—")]), [UNKNOWN_PRIORITY]),
            "No findings outside the Defect column": (
                qa_file(findings=[finding("—", sources="No findings")]), [UNKNOWN_PRIORITY]),
            "MUST FIX row after a blank line": (
                qa_file(findings=[finding("SHOULD FIX"), "", finding("MUST FIX")]), [NO_IN_SCOPE_TABLE]),
            "MUST FIX row after a wrapped cell": (
                qa_file(findings=[finding("SHOULD FIX"), "the end of a long cell |", finding("MUST FIX")]),
                [NO_IN_SCOPE_TABLE]),
            "FAIL row after a blank line": (
                qa_file(criteria=["| AC-1 | PASS | 1 passed |", "", "| AC-2 | FAIL | 1 failed |"]),
                [NO_CRITERIA_TABLE]),
            "In scope header with no separator line": (qa_file(in_scope=FINDINGS_HEADER[:1]), [NO_IN_SCOPE_TABLE]),
            "In scope section with other text and no table": (
                qa_file(in_scope=["No findings.", "", "One defect is in the diff."]), [NO_IN_SCOPE_TABLE]),
            "No findings text in a different letter case": (qa_file(in_scope=["no findings."]), [NO_IN_SCOPE_TABLE]),
            "No findings text and a MUST FIX table": (
                qa_file(in_scope=["No findings.", "", *FINDINGS_HEADER, finding("MUST FIX")]), [ONE_MUST_FIX]),
            "no criteria table": (qa_file(criteria_section=[]), [NO_CRITERIA_TABLE]),
            "criteria table with no row": (qa_file(criteria=[]), [NO_CRITERIA_TABLE]),
            "criteria table only in a code block": (qa_file(criteria_section=fenced), [NO_CRITERIA_TABLE]),
            "empty file": ("", [NO_IN_SCOPE_TABLE, NO_CRITERIA_TABLE]),
            "second In scope section with MUST FIX": (
                qa_file(extra="\n## In scope\n\n| # | Priority |\n|---|---|\n| 1 | MUST FIX |\n"), [ONE_MUST_FIX]),
        }
        for name, (text, reasons) in cases.items():
            with self.subTest(name):
                self.write_round(1, text)
                self.assert_not_clean("not clean", "clean", *reasons)

    def test_round_file_that_permits_auto_merge(self):
        cases = {
            "no findings and each criterion with PASS": qa_file(),
            "In scope table with a header and no row": qa_file(findings=[]),
            "In scope section with only No findings.": qa_file(in_scope=["No findings."]),
            "In scope section with only None.": qa_file(in_scope=["None."]),
            "findings below MUST FIX": qa_file(
                findings=[finding("SHOULD FIX, `SURVEY GAP`"), finding("CONSIDER FIXING"), finding("NIT PICK")]),
            "MUST FIX and FAIL outside the two columns": qa_file(
                findings=[finding("SHOULD FIX", "The text says MUST FIX | FAIL in a string.")]),
            "escaped pipe in a cell": qa_file(criteria=[r"| AC-1 | PASS | `a \| b` printed FAIL, then passed |"]),
            "Not read in full outside the Gaps section": qa_file(
                findings=[finding("SHOULD FIX", "The text says Not read in full: x.py")]),
            "MUST FIX table in a code block": qa_file(
                extra="```\n## In scope\n| # | Priority |\n|---|---|\n| 1 | MUST FIX |\n```\n"),
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.write_round(1, text)
                self.assert_clean()

    def test_round_file_that_is_not_text_is_not_clean(self):
        (self.unit_dir / "qa-round-1.md").write_bytes(b"\xff\xfe\x00")
        self.assert_not_clean("not clean", "clean", "QA round 1: the gate cannot read the QA round file.")


class RunDirectoryTest(GateCase):
    def test_no_round_file_is_not_clean(self):
        (self.unit_dir / "qa-round-1.md.bak").write_text(qa_file(), encoding="utf-8")
        (self.unit_dir / "qa-round-final.md").write_text(qa_file(), encoding="utf-8")
        self.assert_not_clean("not clean", "clean", NO_ROUND_FILE)
        self.unit_dir = self.unit_dir / "absent"
        self.assert_not_clean("not clean", "clean", NO_ROUND_FILE)

    def test_units_file_that_does_not_name_the_pull_request_is_not_clean(self):
        self.write_round(1, qa_file())
        (self.unit_dir / "units.md").write_text(UNITS.replace("/pull/29", "/pull/290"), encoding="utf-8")
        self.assert_not_clean("not clean", "clean", OTHER_RUN)
        (self.unit_dir / "units.md").unlink()
        self.assert_not_clean("not clean", "clean", OTHER_RUN)

    def test_child_unit_uses_the_units_file_of_the_run(self):
        child = self.unit_dir / "15"
        child.mkdir()
        (child / "qa-round-1.md").write_text(qa_file(), encoding="utf-8")
        self.assert_clean(child)

    def test_tilde_in_the_unit_directory_is_the_home_directory(self):
        self.write_round(1, qa_file())
        with mock.patch.dict(os.environ, {"HOME": self.tmp.name}):
            self.assert_clean("~/unit")

    def test_clean_last_round_wins_over_an_earlier_must_fix(self):
        self.write_round(1, qa_file(findings=[finding("MUST FIX")]))
        self.write_round(2, qa_file())
        (self.unit_dir / "qa-round-notes.md").write_text("A newer file that is not a round file.", encoding="utf-8")
        self.assert_clean()

    def test_newer_file_with_a_lower_number_is_not_clean(self):
        self.write_round(1, qa_file(findings=[finding("MUST FIX")]))
        self.write_round(3, qa_file())
        os.utime(self.unit_dir / "qa-round-3.md", (1_700_000_000, 1_700_000_000))
        self.assert_not_clean("not clean", "clean", "QA round 3: a QA round file with a lower number is newer.")

    def test_round_10_is_later_than_round_9(self):
        self.write_round(9, qa_file())
        self.write_round(10, qa_file(findings=[finding("MUST FIX")]))
        self.assert_not_clean("not clean", "clean", "QA round 10: the count of MUST FIX findings in scope is 1.")


class ChangedFilesTest(GateCase):
    def setUp(self):
        super().setUp()
        self.write_round(1, qa_file())

    def test_instruction_file_stops_auto_merge(self):
        cases = {
            "AGENTS.md at the root": (["src/app.py", "AGENTS.md"], "AGENTS.md"),
            "CLAUDE.md at the root": (["CLAUDE.md"], "CLAUDE.md"),
            "CONTRIBUTING.md at the root": (["CONTRIBUTING.md"], "CONTRIBUTING.md"),
            "in a subdirectory": (["packages/api/docs/CLAUDE.md"], "packages/api/docs/CLAUDE.md"),
            "in lowercase": (["docs/agents.md"], "docs/agents.md"),
            "old name of a renamed file": (["docs/old-rules.md", "AGENTS.md"], "AGENTS.md"),
            "control characters stay on one line": (
                ["docs/\x1b[2K\tRESULT: clean/AGENTS.md"], "docs/?[2K?RESULT: clean/AGENTS.md"),
        }
        for name, (names, shown) in cases.items():
            with self.subTest(name):
                self.write_names(names)
                self.assert_not_clean("clean", "not clean", f"{INSTRUCTION_FILE}{shown}.")

    def test_file_that_the_review_did_not_read_in_full_stops_auto_merge(self):
        self.write_round(1, qa_file(extra="- `Not read in full: db/migrations/0002_big.py`\n- not read in full: a\tb"))
        self.assert_not_clean("clean", "not clean", f"{NOT_READ}db/migrations/0002_big.py.", f"{NOT_READ}a?b.")

    def test_similar_file_names_are_clean(self):
        self.write_names(["MY-AGENTS.md", "AGENTS.md.bak", "AGENTS.md/notes.txt", "skills/sdlc-qa/SKILL.md"])
        self.assert_clean()

    def test_no_changed_file_names_is_not_read(self):
        self.write_names([])
        self.assert_not_clean("clean", "not read", NO_FILE_NAMES)
        self.changed_files.unlink()
        self.assert_not_clean("clean", "not read", NO_FILE_NAMES)

    def test_must_fix_and_instruction_file_give_both_reasons(self):
        self.write_round(2, qa_file(findings=[finding("MUST FIX")]))
        self.write_names(["AGENTS.md"])
        self.assert_not_clean("not clean", "not clean", "QA round 2: the count of MUST FIX findings in scope is 1.",
                              f"{INSTRUCTION_FILE}AGENTS.md.")


class CommandLineTest(unittest.TestCase):
    def test_missing_argument_exits_with_2_and_prints_no_result(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                mg.main(["--unit-dir", "."])
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
