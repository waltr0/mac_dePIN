"""Check the published paired evaluation in an isolated standard-library process."""

import shutil
import subprocess
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "research" / "paired"
COMMAND = [sys.executable, "-B", "-E", "-S", "check.py"]


def test_paired_archive() -> None:
    subprocess.run(COMMAND, cwd=STUDY, check=True)


def test_altered_outcome_rejected(tmp_path: Path) -> None:
    copy = shutil.copytree(STUDY, tmp_path / "study")
    with (copy / "outcomes.csv").open("ab") as file:
        file.write(b"\n")
    result = subprocess.run(COMMAND, cwd=copy, capture_output=True, text=True)
    assert result.returncode != 0
    assert "AssertionError: outcomes.csv" in result.stderr
