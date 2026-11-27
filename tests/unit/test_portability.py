"""The same pipeline must give byte-identical outputs on Windows (local) and Linux (container, CI).

Found 2026-11-26: pandas.to_csv and Path.write_text use the OS line ending, so a run on Windows wrote
CRLF and the container wrote LF: every generated report showed as changed although the content was equal.
Rule: every text writer in src/ fixes the line ending explicitly.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def calls(pattern):
    for p in SRC.rglob("*.py"):
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(pattern, line):
                yield f"{p.relative_to(SRC).as_posix()}:{i}", line


def test_to_csv_fixes_line_ending():
    bad = [loc for loc, line in calls(r"\.to_csv\(") if "lineterminator=" not in line]
    assert not bad, f"to_csv without lineterminator='\\n': {bad}"


def test_write_text_fixes_line_ending():
    bad = [loc for loc, line in calls(r"\.write_text\(") if "newline=" not in line]
    assert not bad, f"write_text without newline='\\n': {bad}"
