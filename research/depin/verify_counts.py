"""Verify the local result tables using only the Python standard library."""

import csv
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(name: str) -> list[dict[str, str]]:
    with (HERE / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def check(condition: bool) -> None:
    if not condition:
        raise ValueError("Unexpected study data. Check the tables against the source.")


for entry in (HERE / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    digest, name = entry.split("  ")
    data = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
    check(hashlib.sha256(data).hexdigest() == digest)

accepted = [r for r in rows("decisions.csv") if r["initial"] == "ACCEPT"]
check(len(rows("decisions.csv")) == 9 and len(accepted) == 5)
check(sum(r["collection"] != "FLAG" for r in accepted) == 4)
check(len(rows("controls.csv")) == 8 and len(rows("profiles.csv")) == 6)
balances = rows("accounting.csv")
check(len(balances) == 6)
for key, count in (("assigned", 3), ("key_replacement", 4), ("key_floor", 3), ("physical", 0)):
    check(sum(float(r[key]) > 0 for r in balances) == count)
first = next(r for r in rows("participation.csv") if r["terms"] == "1")
net = float(first["receipts"]) - float(first["allocated_setup"]) - float(first["operating_cost"])
check(net == float(first["honest_net"]) == float(first["unearned_net"]) == -38.5)
print("9 cases | 5 initial acceptances | 4 unflagged | 3 of 6 positive balances | -38.5 units each")
