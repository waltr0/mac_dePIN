"""Check archived counts, rule disagreements, clustered intervals and loss comparisons."""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "paired"))
from summarize import Score, comparison, count, load  # noqa: E402

LIMITS = ("2.5", "5", "7.5", "10", "15", "20", "25")
RULES = ["speed", "acceleration", "joint"] + [f"ssc_{t}" for t in LIMITS]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(directory, name):
    with (directory / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def read_scores(directory):
    rows = read(directory, "transfer.csv")
    flow = read(directory, "flow.csv")
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE t(road,kind,sender,n INTEGER,s INTEGER,a INTEGER,"
        "p INTEGER,q INTEGER,"
        + ",".join(f"x{i} INTEGER" for i in range(7))
        + ",PRIMARY KEY (road,kind,sender))"
    )
    db.executemany(
        "INSERT INTO t VALUES(" + ",".join("?" for _ in range(15)) + ")",
        (list(r.values()) for r in rows),
    )
    check(
        db.execute("SELECT COUNT(*) FROM t WHERE s<>p OR a<>q").fetchone() == (0,),
        "independent decisions",
    )
    labels = defaultdict(set)
    scores = []
    for r in rows:
        n = int(r["marked"])
        check(0 <= n <= 6, "label range")
        a, b = 1 - int(r["speed_pass"]), 1 - int(r["accel_pass"])
        checks = {"speed": a, "acceleration": b, "joint": max(a, b)}
        checks.update({f"ssc_{t}": 1 - int(r[f"ssc_{t}_pass"]) for t in LIMITS})
        check(set(checks.values()) <= {0, 1}, "non-binary outcome")
        flags = [checks[f"ssc_{t}"] for t in LIMITS]
        check(flags == sorted(flags, reverse=True), "non-monotone grid")
        labels[r["road"], r["sender"]].add(r["condition"])
        key = (r["road"], r["sender"], r["condition"])
        scores.append(Score(int(n > 0), checks, key, 1))
    check(len(flow) == 6, "flow rows")
    kinds = {"constantPositionOffset", "randomPositionOffset", "positionMirroring"}
    check(all(s == kinds for s in labels.values()), "unmatched condition")
    check(
        {(v["road"], v["condition"]) for v in flow}
        == {(r, k) for r in ["urban", "highway"] for k in kinds},
        "flow conditions",
    )
    for v in flow:
        sizes = [int(v[f]) for f in ("copies", "transmissions", "senders", "eligible", "common")]
        check(sizes == sorted(sizes, reverse=True) and sizes[-1] > 0, "sample flow")
        result = db.execute(
            "SELECT COUNT(*),sum(n BETWEEN 1 AND 5) FROM t WHERE road=? AND kind=?",
            (v["road"], v["condition"]),
        ).fetchone()
        check(result == (int(v["common"]), int(v["mixed"])), "flow mismatch")
    expressions = ["s", "a", "s*a"] + [f"x{i}" for i in range(7)]
    for rule, expression in zip(RULES, expressions, strict=True):
        sql = f"SELECT sum((n>0)*(1-{expression})), sum((n=0)*(1-{expression})) FROM t"
        check(list(db.execute(sql).fetchone()) == count(scores, rule), rule)
    db.close()
    return scores


def totals(rows):
    p = sum(r.truth for r in rows)
    return {
        "groups": len({r.key[:2] for r in rows}),
        "positive": p,
        "negative": len(rows) - p,
        "challenged": {name: count(rows, name) for name in RULES},
    }


def loss_regions(table):
    """Solve all pairwise linear inequalities for a nonnegative missed/false cost ratio."""
    regions = {}
    for name, (hit, alarm) in table.items():
        low, high = Fraction(0), None
        feasible = True
        for other_hit, other_alarm in table.values():
            dh, df = hit - other_hit, alarm - other_alarm
            if dh == 0:
                feasible &= df <= 0
            elif dh > 0:
                low = max(low, Fraction(df, dh))
            else:
                threshold = Fraction(df, dh)
                high = threshold if high is None else min(high, threshold)
        if feasible and (high is None or low <= high):
            regions[name] = [str(low), None if high is None else str(high)]
    return regions


def results(rows):
    output = totals(rows)
    for index, label in [(0, "road"), (2, "condition")]:
        output[label] = {
            k: totals([r for r in rows if r.key[index] == k])
            for k in sorted({r.key[index] for r in rows})
        }
    output["joint_minus_speed"] = comparison(rows, "joint", "speed")
    output["ssc10_minus_joint"] = comparison(rows, "ssc_10", "joint")
    # Two limiting policies anchor the descriptive loss comparison.
    table = {
        "pass_all": [0, 0],
        **output["challenged"],
        "challenge_all": [output["positive"], output["negative"]],
    }
    output["loss_regions"] = loss_regions(table)
    # Prevent a single condition from concealing a change of sign among the others.
    output["joint_misses_by_condition"] = dict(
        sorted(Counter(str(r.key[2]) for r in rows if r.truth and not r.rules["joint"]).items())
    )
    return output


def analyze(directory):
    base = load()["primary6"]
    new = read_scores(directory)
    return {"02": results(base), "07": results(new)}


def verify(root, tables):
    for line in (root / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
        digest, name = line.split("  ")
        path = (tables if name in ("transfer.csv", "flow.csv") else root) / name
        check(hashlib.sha256(path.read_bytes()).hexdigest() == digest, name)
    computed = analyze(tables)
    check(computed == json.loads((root / "summary.json").read_text()), "summary differs")
    print("Both samples, all 10 rules, paired intervals and loss regions verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables", type=Path, nargs="?", default=HERE)
    parser.add_argument("--print", dest="dump", action="store_true")
    args = parser.parse_args()
    if args.dump:
        print(json.dumps(analyze(args.tables), indent=2))
    else:
        verify(HERE, args.tables)
