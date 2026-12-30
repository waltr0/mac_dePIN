"""Rebuild the paper's results from the released tables using the standard library."""

import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def total(rows, skip):
    values = Counter()
    for row in rows:
        values.update({k: int(v) for k, v in row.items() if k not in skip})
    return dict(values)


def cell(r):
    # FP and FN refer to the decision to challenge a trace.
    bad = int(r["labelled"]) > 0
    accepted = r["speed"] == "1" and r["accel"] == "1"
    return ("miss" if accepted else "hit") if bad else ("clear" if accepted else "false_alarm")


def matrix(rows):
    counts = Counter(map(cell, rows))
    return {k: counts[k] for k in ("hit", "miss", "false_alarm", "clear")}


def cluster_intervals(groups, draw_count):
    """Preserve the three conditions and the road totals in every draw."""
    strata = defaultdict(list)
    for (road, _), rows in sorted(groups.items()):
        strata[road].append(tuple(matrix(rows).values()))
    rng = random.Random(775)
    sens, fallout = [], []
    for _ in range(draw_count):
        freq = Counter()
        for clusters in strata.values():
            freq.update(rng.choices(clusters, k=len(clusters)))
        hit, miss, fp, tn = [sum(v[i] * n for v, n in freq.items()) for i in range(4)]
        sens.append(hit / (hit + miss))
        fallout.append(fp / (fp + tn))
    # Inverse empirical CDF, no normality assumption.
    return {
        k: [round(100 * sorted(vals)[j * draw_count // 1000 - 1], 3) for j in (25, 975)]
        for k, vals in (("sensitivity", sens), ("false_alarm", fallout))
    }


def accounts(folder):
    """Recompute net balances from the signed-case study, in rational units."""
    inputs = read(folder / "profiles.csv")
    saved = {r["case"]: r for r in read(folder / "accounting.csv")}
    decisions = {r["case"]: r for r in read(folder / "decisions.csv")}
    results = Counter()
    require(len(saved) == len(inputs) == len({r["case"] for r in inputs}) == 6, "accounts")
    for row in inputs:
        name = row["case"]
        verdict = decisions[name]
        n = int(row["units"])
        if verdict["initial"] == "REJECT":
            days = Fraction(1, 24)
        elif verdict["collection"] == "FLAG":
            days = Fraction(14)
        else:
            require(verdict["initial"] == "ACCEPT", "status outside model")
            days = Fraction(90)
        penalty = 50 * n if days < 90 else 0
        receipts = n * 24 * days / 10
        operating = n * days / 20
        setup = 250 if name == "C3" else 1
        choices = {
            "assigned": setup,
            "key_replacement": 120,
            "key_floor": max(setup, 120),
            "physical": 250,
        }
        for label, amount in choices.items():
            net = receipts - n * amount - operating - penalty
            require(abs(net - Fraction(saved[name][label])) <= Fraction(1, 10**9), name)
            results[label] += int(net > 0)
    return dict(results)


def summarise(root):
    raw = read(root / "senders.csv")
    flow = read(root / "flow.csv")
    expected = Counter({(r["road"], r["condition"], r["length"]): int(r["included"]) for r in flow})
    require(len(expected) == len(flow) == 18, "flow coverage")
    actual = Counter((r["road"], r["condition"], r["length"]) for r in raw)
    require(actual == expected, "retention counts")
    master = {}
    for size in (3, 6, 12):
        rows = [r for r in raw if int(r["length"]) == size]
        groups = defaultdict(list)
        for r in rows:
            require(0 <= int(r["labelled"]) <= size, "bad labels")
            require(
                all(r[k] in {"0", "1"} for k in ("speed", "accel", "euclid_speed", "euclid_accel")),
                "bad decision",
            )
            groups[r["road"], r["sender"]].append(r)
        require(
            all(len(g) == len({r["condition"] for r in g}) == 3 for g in groups.values()),
            "condition missing or repeated",
        )
        stats = {
            "rows": len(rows),
            "clusters": len(groups),
            "matrix": matrix(rows),
            "mixed": sum(0 < int(r["labelled"]) < size for r in rows),
            "different": sum(
                (r["speed"], r["accel"]) != (r["euclid_speed"], r["euclid_accel"]) for r in rows
            ),
            "by_road": {
                road: matrix([r for r in rows if r["road"] == road])
                for road in ("highway", "urban")
            },
            "by_condition": {
                c: matrix([r for r in rows if r["condition"] == c])
                for c in sorted({r["condition"] for r in rows})
            },
        }
        if size == 6:
            stats["intervals_percent"] = cluster_intervals(groups, 5000)
            # Single exposure per sender as a sensitivity check. Selection ignores truth.
            single = []
            for k, g in sorted(groups.items()):
                ix = int(hashlib.sha256("/".join(k).encode()).hexdigest(), 16) % 3
                single.append(sorted(g, key=lambda r: r["condition"])[ix])
            stats["one_per_sender"] = matrix(single)
            stats["pooled_passes"] = stats["matrix"]["clear"] + stats["matrix"]["miss"]
            stats["labelled_share_of_passes_percent"] = round(
                100 * stats["matrix"]["miss"] / stats["pooled_passes"], 3
            )
        master[str(size)] = stats
    hours = read(root / "hours.csv")
    master["sensing"] = {
        str(y): total([r for r in hours if r["date"].startswith(str(y))], {"date"})
        for y in (2024, 2025)
    }
    master["location"] = total(read(root / "drives.csv"), {"drive"})
    master["wireless"] = total(read(root / "links.csv"), {"gateway", "unit"})
    packets = read(root / "packets.csv")
    master["packets"] = {
        "total": sum(int(r["packets"]) for r in packets),
        "max": max(int(r["logged"]) for r in packets),
    }
    require(
        sum(int(r["logged"]) * int(r["packets"]) for r in packets) == master["wireless"]["links"],
        "links and packets",
    )
    require(
        sum(int(r["eligible"]) * int(r["packets"]) for r in packets) == master["wireless"]["all"],
        "eligible links",
    )
    master["positive_accounts"] = accounts(HERE.parent / "depin")
    return master


def verify(root):
    release = HERE / "results"
    lines = (release / "SHA256SUMS.txt").read_text().splitlines()
    names = {
        "senders.csv",
        "flow.csv",
        "hours.csv",
        "packets.csv",
        "links.csv",
        "drives.csv",
        "summary.json",
    }
    require({s.split("  ")[1] for s in lines} == names, "incomplete manifest")
    for line in lines:
        expected, name = line.split("  ")
        source = release if name == "summary.json" else root
        data = (source / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(data).hexdigest() == expected, name)
    saved = json.loads((release / "summary.json").read_text(encoding="utf8"))
    require(summarise(root) == saved, "report differs from saved results")
    print("Verified table digests, all confusion matrices, intervals and field totals.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=HERE / "results")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.folder)
    else:
        print(json.dumps(summarise(args.folder), indent=2, sort_keys=True))
