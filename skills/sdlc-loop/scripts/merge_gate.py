#!/usr/bin/env python3
"""Decide if the sdlc-loop merge gate can turn on auto-merge for a pull request.

The script reads the last QA round file of a work unit and the changed file names of its pull request.
The result is clean only when QA left no MUST FIX finding in scope, each acceptance criterion has PASS,
the review read each file in full, and no instruction file changed.
When the script cannot read an input, the result is not clean.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROUND_FILE = re.compile(r"qa-round-(\d+)\.md")
SEPARATOR_CELL = re.compile(r":?-+:?")
CELL_BORDER = re.compile(r"(?<!\\)\|")
CRITERION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,30}")
NOT_READ = re.compile(r"not read in full:\s*(.+)", re.IGNORECASE)

UNITS_FILE = "units.md"
CODE_FENCES = ("```", "~~~")
IN_SCOPE_HEADING = "## in scope"
CRITERIA_HEADING = "## acceptance criteria"
GAPS_HEADING = "## gaps"
BLOCKING_PRIORITY = "MUST FIX"
OTHER_PRIORITIES = ("SHOULD FIX", "CONSIDER FIXING", "NIT PICK")
NO_PRIORITY = {"", "-", "–", "—"}
NO_FINDINGS = "no findings"
NO_FINDINGS_SECTIONS = (["No findings."], ["None."])
PASS = "PASS"
BLOCKING_RESULTS = ("FAIL", "UNVERIFIED")
INSTRUCTION_FILE_NAMES = {"agents.md", "claude.md", "contributing.md"}


def round_files(unit_dir: Path) -> list[tuple[int, Path]]:
    """Return the number and the path of each QA round file, the highest number last."""
    if not unit_dir.is_dir():
        return []
    matches = ((ROUND_FILE.fullmatch(path.name), path) for path in unit_dir.iterdir() if path.is_file())
    return sorted((int(match.group(1)), path) for match, path in matches if match)


def names_pull_request(unit_dir: Path, number: str) -> bool:
    """Return True if the units file of the run gives this pull request number in a URL."""
    link = re.compile(rf"/pull/{re.escape(number)}(?!\d)")
    for path in (unit_dir / UNITS_FILE, unit_dir.parent / UNITS_FILE):
        try:
            return bool(link.search(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
    return False


def section_lines(text: str, heading: str) -> list[str]:
    """Return the lines below each heading with this text, up to the next heading.

    A line in a code block is not a heading and is not in the result.
    """
    lines: list[str] = []
    inside = in_code = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(CODE_FENCES):
            in_code = not in_code
        elif in_code:
            continue
        elif stripped.startswith("#"):
            inside = stripped.lower() == heading
        elif inside:
            lines.append(stripped)
    return lines


def split_row(line: str) -> list[str]:
    """Return the cells of one Markdown table row, without emphasis and code marks."""
    cells = CELL_BORDER.split(line.strip().strip("|"))
    return [cell.replace("*", "").replace("`", "").strip() for cell in cells]


def table_rows(lines: list[str], column: str) -> list[dict[str, str]] | None:
    """Return the rows of the tables in these lines, or None if a table is not clear.

    Each table must start with a header that has this column, then a separator line.
    Each row maps a header in lowercase to its cell.
    """
    tables: list[list[list[str]]] = []
    previous = ""
    for line in lines:
        if line.startswith("|"):
            if not previous.startswith("|"):
                tables.append([])
            tables[-1].append(split_row(line))
        previous = line
    rows: list[dict[str, str]] = []
    for table in tables:
        header = [cell.lower() for cell in table[0]]
        if column not in header or len(table) < 2 or not all(SEPARATOR_CELL.fullmatch(cell) for cell in table[1]):
            return None
        rows += [dict(zip(header, cells)) for cells in table[2:]]
    return rows if tables else None


def finding_reasons(prefix: str, lines: list[str]) -> list[str]:
    """Return the reasons that the "In scope" section of a QA round stops auto-merge."""
    if [line for line in lines if line] in NO_FINDINGS_SECTIONS:
        return []
    rows = table_rows(lines, "priority")
    if rows is None:
        return [f'{prefix}: the gate cannot read the "In scope" table.']
    must_fix = 0
    unknown = 0
    for row in rows:
        priority = row.get("priority", "").upper()
        if BLOCKING_PRIORITY in priority:
            must_fix += 1
        elif priority.startswith(OTHER_PRIORITIES):
            continue
        elif priority in NO_PRIORITY and row.get("defect", "").lower() == NO_FINDINGS:
            continue
        else:
            unknown += 1
    reasons = []
    if must_fix:
        reasons.append(f"{prefix}: the count of MUST FIX findings in scope is {must_fix}.")
    if unknown:
        reasons.append(f"{prefix}: a finding has a priority that the gate does not know.")
    return reasons


def criterion_reasons(prefix: str, lines: list[str]) -> list[str]:
    """Return the reasons that the "Acceptance criteria" table stops auto-merge."""
    rows = table_rows(lines, "result")
    if not rows:
        return [f'{prefix}: the gate cannot read the "Acceptance criteria" table.']
    reasons = []
    for row in rows:
        name = row.get("criterion", "")
        if not CRITERION_ID.fullmatch(name):
            name = "a criterion"
        result = row.get("result", "").upper()
        if result == PASS:
            continue
        blocking = next((word for word in BLOCKING_RESULTS if word in result), None)
        if blocking:
            reasons.append(f"{prefix}: the result of {name} is {blocking}.")
        else:
            reasons.append(f"{prefix}: the result of {name} is not PASS.")
    return reasons


def qa_reasons(unit_dir: Path, pull_request: str) -> list[str]:
    """Return the reasons that the QA result of the unit is not clean."""
    rounds = round_files(unit_dir)
    if not rounds:
        return ["The run has no QA round file. QA did not run."]
    if not names_pull_request(unit_dir, pull_request):
        return ["The units file of the run does not name this pull request."]
    number, path = rounds[-1]
    prefix = f"QA round {number}"
    if any(other.stat().st_mtime > path.stat().st_mtime for _, other in rounds):
        return [f"{prefix}: a QA round file with a lower number is newer."]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [f"{prefix}: the gate cannot read the QA round file."]
    return (finding_reasons(prefix, section_lines(text, IN_SCOPE_HEADING))
            + criterion_reasons(prefix, section_lines(text, CRITERIA_HEADING)))


def changed_names(changed_files: Path) -> list[str]:
    """Return the changed file names, or an empty list if the file is not there."""
    try:
        text = changed_files.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def printable(name: str) -> str:
    """Return the name on one line, with each control character replaced."""
    return "".join(char if char.isprintable() else "?" for char in name)


def file_reasons(unit_dir: Path, names: list[str]) -> list[str]:
    """Return one reason for each file that a person must read before the merge.

    These are each changed instruction file, and each file of a `Not read in full:` line
    in the "Gaps" section of the last QA round file.
    """
    reasons = [f"The pull request changes an instruction file for agents: {printable(name)}."
               for name in names if name.rsplit("/", 1)[-1].lower() in INSTRUCTION_FILE_NAMES]
    try:
        text = round_files(unit_dir)[-1][1].read_text(encoding="utf-8")
    except (IndexError, OSError, UnicodeDecodeError):
        return reasons
    not_read = (NOT_READ.search(line) for line in section_lines(text, GAPS_HEADING))
    return reasons + [f"The review did not read this file in full: {printable(match.group(1).strip(' `'))}."
                      for match in not_read if match]


def main(argv: list[str] | None = None) -> int:
    """Print the result of the gate, and return 0 only for a clean result."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unit-dir", required=True, help="The directory with the qa-round-<N>.md files.")
    parser.add_argument("--pr", required=True, help="The number of the pull request.")
    parser.add_argument("--changed-files", required=True, help="A file with one changed file name on each line.")
    args = parser.parse_args(argv)

    unit_dir = Path(args.unit_dir).expanduser()
    qa = qa_reasons(unit_dir, args.pr)
    names = changed_names(Path(args.changed_files).expanduser())
    files = file_reasons(unit_dir, names)
    unread = [] if names else ["The gate cannot read the changed file names of the pull request."]
    clean = not qa and not files and not unread
    print(f"RESULT: {'clean' if clean else 'not clean'}")
    print(f"QA: {'not clean' if qa else 'clean'}")
    print(f"FILES: {'not clean' if files else 'clean' if names else 'not read'}")
    for reason in qa + files + unread:
        print(f"REASON: {reason}")
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
