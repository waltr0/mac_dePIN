"""Audit the paired comparison without installing packages. Uses only outcomes.csv."""

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent


class Score(NamedTuple):
    truth: int
    rules: dict
    key: tuple
    original_start: int


def load():
    sets = defaultdict(list)
    with (ROOT / "outcomes.csv").open(encoding="utf8", newline="") as stream:
        for r in csv.DictReader(stream):
            p = int(r["positive"])
            a = 1 - int(r["speed_pass"])
            b = 1 - int(r["accel_pass"])
            rules = {"speed": a, "acceleration": b, "joint": a | b}
            for col, v in r.items():
                if col.startswith("ssc_"):
                    rules[col[:-5]] = 1 - int(v)
            if p not in (0, 1) or any(x not in (0, 1) for x in rules.values()):
                raise ValueError("Unexpected values")
            key = (r["road"], r["sender"], r["condition"])
            name = r["sample"] + r["length"]
            sets[name].append(Score(p, rules, key, int(r["original_start"])))
    assert len(sets["primary6"]) == 4428
    for name, rows in sets.items():
        assert len({r.key for r in rows}) == len(rows)
        assert set(Counter(r.key[:2] for r in rows).values()) == {3}
        if name.startswith("nested"):
            assert len(rows) == 4113
            assert {r.key: r.truth for r in rows} == {
                r.key: r.truth for r in sets["nested12"]
            }
    return sets


def count(rows, test):
    hit = sum(r.rules[test] for r in rows if r.truth)
    false = sum(r.rules[test] for r in rows if not r.truth)
    return [hit, false]


def bootstrap(rows, left, right):
    # Resample the paired difference, keeping all three conditions together.
    grouped = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        v = grouped[r.key[:2]]
        idx = 0 if r.truth else 1
        v[idx] += 1
        v[idx + 2] += r.rules[left] - r.rules[right]
    strata = defaultdict(list)
    for (road, _), vals in sorted(grouped.items()):
        strata[road].append(tuple(vals))
    rng = random.Random(775)
    deltas = [[], []]
    for _ in range(5000):
        freq = Counter()
        for clusters in strata.values():
            freq.update(rng.choices(clusters, k=len(clusters)))
        p, n, dh, da = [sum(v[i] * f for v, f in freq.items()) for i in range(4)]
        deltas[0].append(100 * dh / p)
        deltas[1].append(100 * da / n)
    return [[round(sorted(d)[i], 4) for i in (124, 4874)] for d in deltas]


def comparison(rows, left, right):
    changes = [r for r in rows if r.rules[left] != r.rules[right]]
    return {
        "different_windows": len(changes),
        "different_senders": len({r.key[:2] for r in changes}),
        "left_only_challenges": count(changes, left),
        "right_only_challenges": count(changes, right),
        "intervals_pp": bootstrap(rows, left, right),
    }


def report():
    sets = load()
    output = {}
    for name, rows in sets.items():
        output[name] = {
            "positive": sum(r.truth for r in rows),
            "negative": sum(1 - r.truth for r in rows),
            "start_changed": sum(1 - r.original_start for r in rows),
            "hits_and_alarms": {rule: count(rows, rule) for rule in rows[0].rules},
        }
    base = sets["primary6"]
    assert count(base, "joint") == [296, 7]
    output["joint_minus_speed"] = comparison(base, "joint", "speed")
    output["ssc10_minus_joint"] = comparison(base, "ssc_10", "joint")
    output["road"] = {}
    for road in ("urban", "highway"):
        subset = [r for r in base if r.key[0] == road]
        output["road"][road] = {
            k: count(subset, k) for k in ("speed", "joint", "ssc_10")
        }
    output["by_condition"] = {}
    for cond in sorted({r.key[2] for r in base}):
        subset = [r for r in base if r.key[2] == cond]
        output["by_condition"][cond] = {
            k: count(subset, k) for k in ("speed", "joint", "ssc_10")
        }
    return output


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
