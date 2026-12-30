"""Confirm the headline cross-tabs via an independent SQL aggregation."""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path

from summarize import report

if not __debug__:
    raise SystemExit("Run the audit without -O or -OO so that assertions are enabled.")

root = Path(__file__).resolve().parent
if (root / "SHA256SUMS.txt").is_file():
    for line in (root / "SHA256SUMS.txt").read_text().splitlines():
        digest, f = line.split("  ")
        assert hashlib.sha256((root / f).read_bytes()).hexdigest() == digest, f

with (root / "outcomes.csv").open(encoding="utf-8", newline="") as fh:
    r = csv.DictReader(fh)
    db = sqlite3.connect(":memory:")
    cols = [
        "cohort TEXT",
        "road TEXT",
        "kind TEXT",
        "sender TEXT",
        "n INTEGER",
        "y INTEGER",
        "speed INTEGER",
        "accel INTEGER",
        "original INTEGER",
    ]
    cols += [f"cmp{i} INTEGER" for i in range(7)]
    db.execute(
        "CREATE TABLE t ("
        + ", ".join(cols)
        + ", PRIMARY KEY(cohort,road,kind,sender,n))"
    )
    db.executemany(
        "INSERT INTO t VALUES (" + ", ".join("?" * 16) + ")",
        (list(row.values()) for row in r),
    )
assert db.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 16767
expected = json.loads((root / "summary.json").read_text(encoding="utf8"))
assert report() == expected
for name, n in [("primary", 6), ("nested", 3), ("nested", 6), ("nested", 12)]:
    v = expected[name + str(n)]
    tests = ["speed", "accel", "speed*accel"] + [f"cmp{i}" for i in range(7)]
    keys = ["speed", "acceleration", "joint"] + [
        "ssc_" + i for i in ["2.5", "5", "7.5", "10", "15", "20", "25"]
    ]
    for field, col in zip(keys, tests, strict=True):
        sql = (
            f"SELECT sum(y), sum(1-y), sum(y*(1-({col}))), sum((1-y)*(1-({col}))) "
            "FROM t WHERE cohort=? AND n=?"
        )
        assert list(db.execute(sql, (name, n)).fetchone()) == [
            v["positive"],
            v["negative"],
            *v["hits_and_alarms"][field],
        ]
assert db.execute(
    "SELECT count(*),sum(y) FROM t WHERE cohort='primary' AND speed=1 AND accel=0"
).fetchone() == (5, 1)
assert db.execute(
    "SELECT count(*),sum(y) FROM t WHERE cohort='primary' AND speed*accel!=cmp3"
).fetchone() == (18, 6)
print("All 40 confusion matrices, paired decisions and bootstrap intervals verified.")
