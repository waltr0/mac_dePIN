"""Verify the frozen transfer analysis and loss intervals without network access."""

import json
import subprocess
import sys
from fractions import Fraction
from itertools import combinations, pairwise
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "research" / "transfer"


def test_transfer_archive() -> None:
    subprocess.run([sys.executable, "-E", "-S", "-B", "audit.py"], cwd=STUDY, check=True)


def test_loss_regions_against_all_intersections() -> None:
    """Independently score every boundary, open interval and unbounded tail."""
    data = json.loads((STUDY / "summary.json").read_text(encoding="utf8"))
    assert set(data) == {"02", "07"}
    for sample in data.values():
        lines = {
            **sample["challenged"],
            "pass_all": [0, 0],
            "challenge_all": [sample["positive"], sample["negative"]],
        }
        crossings = {Fraction(0)}
        for (h, a), (k, b) in combinations(lines.values(), 2):
            if h != k and (a - b) * (h - k) >= 0:
                crossings.add(Fraction(a - b, h - k))
        mids = {(x + y) / 2 for x, y in pairwise(sorted(crossings))}
        for ratio in crossings | mids | {max(crossings) + 1}:
            losses = {
                rule: (sample["positive"] - detected) * ratio + alarms
                for rule, (detected, alarms) in lines.items()
            }
            expected = {k for k, v in losses.items() if v == min(losses.values())}
            listed = {
                rule
                for rule, (low, high) in sample["loss_regions"].items()
                if Fraction(low) <= ratio and (high is None or ratio <= Fraction(high))
            }
            assert expected == listed
