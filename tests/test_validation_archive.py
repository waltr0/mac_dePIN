"""Run the paper's offline audit in continuous integration. No optional dependencies."""

import runpy
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "research" / "validation"


def test_archived_validation_tables() -> None:
    audit = runpy.run_path(str(STUDY / "report.py"))
    audit["verify"](STUDY / "results")


def test_challenge_mapping() -> None:
    classify = runpy.run_path(str(STUDY / "report.py"))["cell"]
    for labels, passed, challenged in (("0", "clear", "false_alarm"), ("6", "miss", "hit")):
        row = {"labelled": labels, "speed": "1", "accel": "1"}
        assert classify(row) == passed
        assert classify({**row, "speed": "0"}) == challenged
        assert classify({**row, "accel": "0"}) == challenged
