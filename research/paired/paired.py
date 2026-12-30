"""Rebuild matched windows from a pinned local checkout and data folder."""

import argparse
import csv
import io
import itertools
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

# Full threshold grid in van der Heijden et al., arXiv:1804.06701, Table 3.
# The middle entry (10 m/s) is the descriptive anchor. No fitting or tuning.
GRID = (2.5, 5, 7.5, 10, 15, 20, 25)


def received(path):
    """Local VeReMi NextGen archives only, deduplicated across receivers."""
    with ZipFile(path) as outer:
        [test] = [n for n in outer.namelist() if "/Test/" in n and n.endswith(".zip")]
        buf = io.BytesIO(outer.read(test))
    unique = defaultdict(dict)
    with ZipFile(buf) as z:
        for n in sorted(z.namelist()):
            if not n.endswith(".json"):
                continue
            for message in json.loads(z.read(n)):
                s = message["sender"]
                pos = tuple(map(float, s["pos"].split(",")[:2]))
                item = (pos, int(message["attacker"]), float(s["spd"]))
                if item[1] not in (0, 1) or not all(
                    map(math.isfinite, (*pos, item[2]))
                ):
                    raise ValueError("Bad message")
                log = unique[message["sender_id"]]
                if log.setdefault(message["sendTime"], item) != item:
                    raise ValueError("Disagreement between repeated copies")
    return unique


def compare(sample, log):
    # Adapt the simple speed check to one-second samples, pooling over a window.
    gaps = []
    for (old_t, a, _), (t, b, _) in itertools.pairwise(sample):
        if t - old_t != 1_000_000_000:
            raise ValueError("Unexpected interval")
        gaps.append(abs(math.dist(a, b) - log[t][2]))
    return [int(max(gaps) <= cutoff) for cutoff in GRID]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    study = args.checkout.resolve() / "research" / "validation"
    sys.path.insert(0, str(study))
    import evaluate as ev

    with (study / "results" / "senders.csv").open(encoding="utf8", newline="") as f:
        archive = {
            (r["road"], r["condition"], r["sender"], int(r["length"])): r
            for r in csv.DictReader(f)
        }
    grid = defaultdict(list)
    results = []
    for road in ev.ROADS:
        for condition in ev.CONDITIONS:
            filename = f"InTAS_{road}_2_{condition}.zip"
            ev.check_inputs(args.inputs, [filename])
            senders = received(args.inputs / filename)
            print(road, condition, len(senders), flush=True)
            for sender, log in sorted(senders.items()):
                trace = [(t, p, y) for t, (p, y, speed) in sorted(log.items())]
                first = ev.first_run(trace, 6)
                if first:
                    recorded = archive[road, condition, sender, 6]
                    test, alt = ev.movement([p for _, p, _ in first], True)
                    if test != alt or (
                        int(recorded["speed"]),
                        int(recorded["accel"]),
                        int(recorded["labelled"]),
                    ) != (*test, sum(t[2] for t in first)):
                        raise ValueError("Inconsistent primary decisions")
                    results.append(
                        [
                            "primary",
                            road,
                            condition,
                            sender,
                            6,
                            first[0][2],
                            *map(int, test),
                            1,
                            *compare(first, log),
                        ]
                    )
                long = ev.first_run(trace, 12)
                if not long:
                    continue
                if len({label for _, _, label in long}) != 1:
                    raise ValueError("Mixed label in a complete window")
                grid[road, sender].append(tuple(t for t, _, _ in long))
                for n in (3, 6, 12):
                    # All three prefixes begin at the same instant, independent of the label.
                    obs, check = ev.movement([p for _, p, _ in long[:n]], True)
                    if obs != check:
                        raise ValueError("Independent displacement check disagreed")
                    same = ev.first_run(trace, n)[0][0] == long[0][0]
                    mark = long[0][2]
                    if same:
                        r = archive[road, condition, sender, n]
                        if (int(r["speed"]), int(r["accel"]), int(r["labelled"])) != (
                            *obs,
                            n * mark,
                        ):
                            raise ValueError("Archived row mismatch")
                    results.append(
                        [
                            "nested",
                            road,
                            condition,
                            sender,
                            n,
                            mark,
                            *map(int, obs),
                            int(same),
                            *compare(long[:n], log),
                        ]
                    )
    if not all(
        len(records) == 3 and len(set(records)) == 1 for records in grid.values()
    ):
        raise ValueError("Nonidentical sender/time windows across benchmark conditions")
    print("Unique sender groups", len(grid))
    with args.output.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "sample",
                "road",
                "condition",
                "sender",
                "length",
                "positive",
                "speed_pass",
                "accel_pass",
                "original_start",
            ]
            + [f"ssc_{v}_pass" for v in GRID]
        )
        w.writerows(results)


if __name__ == "__main__":
    main()
