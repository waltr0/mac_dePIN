"""Evaluate frozen physical checks on archives. All inputs and outputs are local.
No signatures, transmitted proofs, key material, or label-dependent thresholds.
"""

import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

import independent as ref

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from depin_popw.coverage import BeaconReport, ProofOfCoverageVerifier, WitnessReport  # noqa: E402
from depin_popw.defenses import external_reference_sensing  # noqa: E402
from depin_popw.location import GpsFix, ProofOfLocationVerifier  # noqa: E402
from depin_popw.proofs import Attestation, DeviceRegistration, SensorReading  # noqa: E402
from depin_popw.sensing import EnvironmentalSensingVerifier  # noqa: E402

location = ProofOfLocationVerifier()
coverage = ProofOfCoverageVerifier()
sensor = EnvironmentalSensingVerifier()
GATEWAYS = ((42.46972, -9.01345), (42.49955, -9.00654), (42.50893, -9.04902))
ROADS = ("highway", "urban")
CONDITIONS = ("constantPositionOffset", "positionMirroring", "randomPositionOffset")


def check_inputs(root, names):
    with (HERE / "sources.csv").open(encoding="utf8", newline="") as f:
        idx = {r["file"]: r for r in csv.DictReader(f)}
    for name in names:
        digest = hashlib.sha256()
        with (root / name).open("rb") as f:
            for b in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(b)
        if digest.hexdigest() != idx[name]["sha256"]:
            raise ValueError("Unexpected source bytes: " + name)


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(rows)


def register(key, position=(0.0, 0.0)):
    # Empty credentials are deliberate. This study evaluates physical predicates.
    return DeviceRegistration(key, "", *position, Attestation.SOFTWARE_KEY)


def movement(points, planar):
    if planar:
        # Change coordinates only, retaining scale. Recenter each window at the equator.
        x0, y0 = points[0]
        ll = [
            (math.degrees((y - y0) / 6371008.8), math.degrees((x - x0) / 6371008.8))
            for x, y in points
        ]
    else:
        ll = points
    # Unused telemetry fields are missing. They never enter the two methods.
    fixes = [GpsFix("archive", float(i), *pos, math.nan, math.nan, "") for i, pos in enumerate(ll)]
    observed = (location._check_speed(fixes).passed, location._check_acceleration(fixes).passed)
    return observed, ref.motion(points, planar=planar)


def first_run(trace, size):
    """Earliest complete 1 Hz window of length size. No use of labels."""
    run = []
    for t, point, truth in trace:
        if run and t - run[-1][0] != 1_000_000_000:
            run = []
        run.append((t, point, truth))
        if len(run) == size:
            return run
    return []


def vehicle_archive(path):
    with ZipFile(path) as z:
        [name] = [n for n in z.namelist() if "/Test/" in n and n.endswith(".zip")]
        contents = io.BytesIO(z.read(name))
    logged = {}
    copies = 0
    with ZipFile(contents) as z:
        for name in sorted(z.namelist()):
            if not name.endswith(".json"):
                continue
            for msg in json.loads(z.read(name)):
                copies += 1
                sender = msg["sender_id"]
                pair = (sender, msg["sendTime"])
                pos = tuple(map(float, msg["sender"]["pos"].split(",")[:2]))
                item = pos, int(msg["attacker"])
                if item[1] not in (0, 1) or not all(map(math.isfinite, pos)):
                    raise ValueError("Bad trajectory or label")
                if logged.setdefault(pair, item) != item:
                    raise ValueError("Disagreeing copies of the same transmission")
    by_vehicle = defaultdict(list)
    for (sender, t), (point, truth) in logged.items():
        by_vehicle[sender].append((t, point, truth))
    return copies, len(logged), {k: sorted(v) for k, v in by_vehicle.items()}


def labelled(root, out):
    rows = []
    flows = []
    for road in ROADS:
        for condition in CONDITIONS:
            name = f"InTAS_{road}_2_{condition}.zip"
            check_inputs(root, [name])
            copies, unique, vehicles = vehicle_archive(root / name)
            print(name, copies, unique, len(vehicles), flush=True)
            for size in (3, 6, 12):
                used = 0
                for k, v in sorted(vehicles.items()):
                    sample = first_run(v, size)
                    if not sample:
                        continue
                    used += 1
                    obs, other = movement([p for t, p, a in sample], True)
                    label = sum(a for t, p, a in sample)
                    rows.append([road, condition, size, k, label, *map(int, obs), *map(int, other)])
                flows.append([road, condition, size, copies, unique, len(vehicles), used])
    write(
        out / "senders.csv",
        "road condition length sender labelled speed accel euclid_speed euclid_accel",
        rows,
    )
    write(out / "flow.csv", "road condition length copies transmissions senders included", flows)


def vehicles(root, out):
    check_inputs(root, ["trajectories.zip"])
    results = []
    with ZipFile(root / "trajectories.zip") as z:
        for i in range(1, 5):

            def series(part, drive=i):
                name = f"trajectories/trajectory_{drive:02}/{part}_gnss.csv"
                log = {}
                for r in list(csv.reader(io.TextIOWrapper(z.open(name))))[1:]:
                    t = float(r[1])
                    if not t.is_integer():
                        continue
                    key = int(r[0]) * 604800 + int(t)
                    ll = tuple(map(float, r[3:5]))
                    if not all(map(math.isfinite, ll)) or ll == (0, 0):
                        continue
                    if key in log:
                        raise ValueError("Duplicate GPS second")
                    log[key] = ll
                return log

            measured = series("precision")
            base = series("reference")
            keys = sorted(set(measured) & set(base))
            stats = Counter(precision=len(measured), reference=len(base), matched=len(keys))
            for t in keys:
                if t % 6:
                    continue
                times = range(t, t + 6)
                if any(j not in measured or j not in base for j in times):
                    continue
                trace = [measured[j] for j in times]
                target = [base[j] for j in times]
                obs, second = movement(trace, False)
                dist = max(ref.metres(a, b) for a, b in zip(trace, target, strict=False))
                stats["windows"] += 1
                stats["pass"] += int(all(obs))
                stats["different"] += int(obs != second)
                stats["reference_pass"] += int(all(ref.motion(target, planar=False)))
                for bound in (10, 50):
                    if dist > bound:
                        stats[f"far{bound}"] += 1
                        stats[f"far{bound}_pass"] += int(all(obs))
            results.append([i, *[stats[k] for k in GPS_COLUMNS.split()]])
    write(out / "drives.csv", "drive " + GPS_COLUMNS, results)


GPS_COLUMNS = (
    "precision reference matched windows pass different reference_pass "
    "far10 far10_pass far50 far50_pass"
)


def wireless(root, out):
    check_inputs(root, ["radio.csv"])
    groups = defaultdict(Counter)
    packets = Counter()
    unique = set()
    with (root / "radio.csv").open(encoding="utf8", newline="") as f:
        for r in list(csv.reader(f))[1:]:
            pos = tuple(map(float, r[9:11]))
            key = (r[0], r[8])
            if key in unique:
                raise ValueError("Repeated packet")
            unique.add(key)
            count = 0
            passed = 0
            for j, gw in enumerate(GATEWAYS):
                rssi, snr = map(float, r[1 + 2 * j : 3 + 2 * j])
                if rssi == snr == 0:
                    continue
                count += 1
                # Only the first three tests enter the counts. Times are unavailable.
                b = BeaconReport("", "", 14.0, 868.0, 0.0, "")
                w = WitnessReport("", "", rssi, snr, 0.0, "")
                a = coverage._analyze(j, register("tx", pos), b, register("rx", gw), w, 0.0)
                checks = (a.distance_ok, a.fspl_ok, a.snr_ok)
                alt = ref.reception(pos, gw, rssi, snr)
                c = groups[(r[0], j + 1)]
                c["links"] += 1
                c["distance"] += int(checks[0])
                c["power"] += int(checks[1])
                c["snr"] += int(checks[2])
                c["both"] += int(checks[0] and checks[2])
                c["all"] += int(all(checks))
                c["different"] += int(checks != alt)
                passed += int(all(checks))
            packets[count, passed] += 1
    cols = "links distance power snr both all different"
    write(
        out / "links.csv",
        "unit gateway " + cols,
        [[*k, *[c[h] for h in cols.split()]] for k, c in sorted(groups.items())],
    )
    write(
        out / "packets.csv",
        "logged eligible packets",
        [[*k, v] for k, v in sorted(packets.items())],
    )


class Station:
    def __init__(self, rows):
        self.rows = rows

    def temperature_c(self, lat, lon, t):
        return self.rows[int(t // 600)][0]


def station(root, site, year):
    filename = f"mpi_{site}_{year}.zip"
    check_inputs(root, [filename])
    series = {}
    with ZipFile(root / filename) as z:
        f = io.TextIOWrapper(z.open(filename.replace(".zip", ".csv")), encoding="latin1")
        for row in csv.DictReader(f):
            stamp = datetime.strptime(row["Date Time"], "%d.%m.%Y %H:%M:%S")
            # The timestamp labels the end of the ten minute interval.
            rel = int((stamp - datetime(year, 1, 1)).total_seconds()) - 600
            vals = tuple(float(row[k]) for k in ("T (degC)", "rh (%)", "p (mbar)", "Tdew (degC)"))
            if not all(math.isfinite(x) and x > -900 for x in vals):
                continue
            if rel in series or rel % 600:
                raise ValueError("Check archive grid")
            series[rel] = vals
    return {
        t // 3600: [series[j] for j in range(t, t + 3600, 600)]
        for t in sorted(series)
        if t % 3600 == 0 and all(j in series for j in range(t, t + 3600, 600))
    }


def sensing(root, out):
    table = []
    cols = (
        "paired physical different aligned aligned_physical legacy_diff corrected_diff "
        "eligible base_pass same_pass day_pass week_pass"
    )
    for yr in (2024, 2025):
        roof = station(root, "roof", yr)
        river = station(root, "saale", yr)
        days = defaultdict(Counter)
        for t in sorted(set(roof) & set(river)):
            c = days[(datetime(yr, 1, 1) + timedelta(hours=t)).date()]
            c["paired"] += 1
            vals = roof[t]
            rows = [
                SensorReading("station", i * 600.0, 0.0, 0.0, *v, "") for i, v in enumerate(vals)
            ]
            tests = (
                sensor._check_bounds(rows).passed,
                sensor._check_cross_variable(rows).passed,
                sensor._check_continuity(rows).passed,
                sensor._check_statistical(rows).passed,
            )
            c["physical"] += int(all(tests))
            c["different"] += int(tests != ref.air(vals))

            def match(other, readings=rows):
                return not external_reference_sensing(
                    register("station"), readings, Station(other)
                ).catches

            aligned = match(river[t])
            c["aligned"] += int(aligned)
            c["aligned_physical"] += int(all(tests) and aligned)
            exact = ref.corroborated([v[0] for v in vals], [v[0] for v in river[t]])
            old = sum(abs(x[0] - y[0]) for x, y in zip(vals, river[t], strict=True)) / 6 <= 3
            c["legacy_diff"] += int(old != exact)
            c["corrected_diff"] += int(aligned != exact)
            # Negative comparison of archived pairs only. No change to a report.
            if t - 24 in river and t - 168 in river:
                c["eligible"] += 1
                c["base_pass"] += int(all(tests))
                c["same_pass"] += int(all(tests) and aligned)
                c["day_pass"] += int(all(tests) and match(river[t - 24]))
                c["week_pass"] += int(all(tests) and match(river[t - 168]))
        for day, c in sorted(days.items()):
            table.append([day, *[c[k] for k in cols.split()]])
    write(out / "hours.csv", "date " + cols, table)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for task in (sensing, wireless, vehicles, labelled):
        print(task.__name__, flush=True)
        task(args.data, args.output)
