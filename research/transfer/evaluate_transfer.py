"""Run fixed checks against six archived Test sets. No network access."""

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "validation"))
sys.path.insert(0, str(HERE.parent / "paired"))
import evaluate as ev  # noqa: E402
from paired import GRID, compare  # noqa: E402

HEADER = "road condition sender marked speed_pass accel_pass plane_speed plane_accel"
HEADER += "".join(f" ssc_{t}_pass" for t in GRID)
FLOW = "road condition copies transmissions senders eligible common mixed"


def digest(file):
    with file.open("rb") as fh:
        h = hashlib.sha256()
        for b in iter(lambda: fh.read(2**20), b""):
            h.update(b)
        return h.hexdigest()


def assess(file):
    """Deduplicate receiver copies and score without using labels to select windows."""
    logs = defaultdict(dict)
    copies = 0
    with ZipFile(file) as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith(".json"):
                continue
            for msg in json.loads(archive.read(name)):
                copies += 1
                sender = msg["sender"]
                xy = tuple(map(float, sender["pos"].split(",")[:2]))
                item = (xy, int(msg["attacker"]), float(sender["spd"]))
                if len(xy) != 2 or not all(map(math.isfinite, (*xy, item[2]))):
                    raise ValueError("Invalid measurements")
                if item[1] not in (0, 1):
                    raise ValueError("Invalid benchmark label")
                log = logs[msg["sender_id"]]
                if log.setdefault(msg["sendTime"], item) != item:
                    raise ValueError("Conflicting copies of a transmission")
    results = {}
    for key, log in sorted(logs.items()):
        trace = [(t, p, label) for t, (p, label, _) in sorted(log.items())]
        window = ev.first_run(trace, 6)
        if window:
            flags, plane = ev.movement([p for _, p, _ in window], planar=True)
            if flags != plane:
                raise ValueError("Motion decisions disagree with independent calculation")
            marked = sum(y for _, _, y in window)
            times = tuple(t for t, _, _ in window)
            results[key] = (times, [marked, *map(int, flags + plane), *compare(window, log)])
    return [copies, sum(map(len, logs.values())), len(logs), len(results)], results


def collect(archives, output):
    scored = {}
    for road in ev.ROADS:
        for kind in ev.CONDITIONS:
            path, checksum = archives[road, kind]
            if digest(path) != checksum:
                raise ValueError(f"Expected the extracted Test member for {path.name}")
            scored[road, kind] = assess(path)
            print(road, kind, scored[road, kind][0], flush=True)
    write_matched(scored, output)


def write_matched(scored, output):
    rows, flow = [], []
    for road in ev.ROADS:
        sets = {k: scored[road, k] for k in ev.CONDITIONS}
        common = set.intersection(*(set(s[1]) for s in sets.values()))
        if not common:
            raise ValueError("No matched senders")
        for key in common:
            if len({results[key][0] for _, results in sets.values()}) != 1:
                raise ValueError("Start times differ between conditions")
        for kind, (sizes, results) in sets.items():
            mixed = sum(0 < results[k][1][0] < 6 for k in common)
            flow.append([road, kind, *sizes, len(common), mixed])
            rows.extend([road, kind, k, *results[k][1]] for k in sorted(common))
    ev.write(output / "flow.csv", FLOW, flow)
    ev.write(output / "transfer.csv", HEADER, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="Folder holding the six extracted Test ZIPs")
    parser.add_argument("output", type=Path, help="Directory for reconstructed tables")
    args = parser.parse_args()
    with (HERE / "sources.csv").open(encoding="utf8", newline="") as f:
        index = {
            (row["road"], row["condition"]): (args.inputs / row["outer"], row["sha256"])
            for row in csv.DictReader(f)
        }
    collect(index, args.output)
