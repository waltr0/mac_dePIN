"""Self-test CLI: exercise all three reference verifiers through the guard.

Run with ``python -m depin_popw.cli``. For each category it verifies a genuine
proof and a trivially malformed one, routing the (local) verifier through the
containment guard. The malformed cases here are simple physical violations for
demonstration -- not forgery clients. Real forgery modules arrive in later
stages and remain bound by the same guard.
"""
from __future__ import annotations

import math
from dataclasses import replace

from . import crypto
from .containment import LocalVerifierTarget, guard_target
from .coverage import (
    BeaconReport,
    ProofOfCoverageVerifier,
    WitnessReport,
    free_space_path_loss_db,
    helium_snr_ceiling_db,
)
from .detectors import DeviceSeries, StatisticalCorpusDetector
from .location import GpsFix, MobileDeviceRegistration, ProofOfLocationVerifier
from .proofs import Attestation, DeviceRegistration, SensorReading
from .sensing import EnvironmentalSensingVerifier, magnus_dew_point
from .verdict import Verdict

_NOW = 1_700_000_000.0
_LAT, _LON = 47.6062, -122.3321
_TXP, _FREQ, _GAIN = 27.0, 915.0, 6.0


def _print(label: str, verdict: Verdict) -> None:
    print(f"\n{label}: {verdict.decision.value.upper()}")
    for r in verdict.results:
        mark = "ok " if r.passed else "!! "
        print(f"  {mark}{r.name:<18} {r.detail}")


def _sensing_reading(priv: str, *, timestamp: float, lat: float = _LAT, lon: float = _LON,
                     temperature_c: float = 20.0, humidity_pct: float = 55.0) -> SensorReading:
    base = SensorReading(
        "dev-001", timestamp, lat, lon, temperature_c, humidity_pct, 1013.0,
        magnus_dew_point(temperature_c, humidity_pct), "", None,
    )
    return replace(base, signature_hex=crypto.sign(priv, base.signed_payload()))


def _witness(index: int, distance_km: float, *, beacon_id: str = "beacon-abc",
             rssi: float | None = None) -> tuple[DeviceRegistration, WitnessReport]:
    from .geo import haversine_km

    wlat = _LAT + distance_km / 111.0
    wpriv, wpub = crypto.generate_keypair()
    wid = f"w-{index}"
    wreg = DeviceRegistration(wid, wpub, wlat, _LON, Attestation.SOFTWARE_KEY)
    d = haversine_km(_LAT, _LON, wlat, _LON)
    r = _TXP + _GAIN - free_space_path_loss_db(d, _FREQ) - 8.0 if rssi is None else rssi
    s = helium_snr_ceiling_db(d) - 2.0
    wr = WitnessReport(beacon_id, wid, r, s, _NOW + 0.05, "")
    return wreg, replace(wr, signature_hex=crypto.sign(wpriv, wr.signed_payload()))


def _gps_fix(priv: str, *, timestamp: float, lat: float, accuracy_m: float = 4.9) -> GpsFix:
    base = GpsFix("gps-001", timestamp, lat, _LON, accuracy_m, 1.0, "", None)
    return replace(base, signature_hex=crypto.sign(priv, base.signed_payload()))


def main() -> None:
    # 1. Environmental sensing
    s_priv, s_pub = crypto.generate_keypair()
    s_reg = DeviceRegistration("dev-001", s_pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    s_verifier = EnvironmentalSensingVerifier()
    guard_target(LocalVerifierTarget(s_verifier.category))
    genuine = [
        _sensing_reading(
            s_priv, timestamp=_NOW - 60.0 * (5 - i), temperature_c=20.0 + 0.1 * math.sin(i)
        )
        for i in range(6)
    ]
    _print("[sensing] genuine", s_verifier.verify(s_reg, genuine, now=_NOW))
    forged = [_sensing_reading(s_priv, timestamp=_NOW, lat=0.0, lon=0.0)]
    _print("[sensing] forged location", s_verifier.verify(s_reg, forged, now=_NOW))

    # 2. Wireless coverage
    tx_priv, tx_pub = crypto.generate_keypair()
    tx = DeviceRegistration("tx-001", tx_pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    c_verifier = ProofOfCoverageVerifier()
    guard_target(LocalVerifierTarget(c_verifier.category))
    beacon_base = BeaconReport("beacon-abc", "tx-001", _TXP, _FREQ, _NOW, "")
    beacon = replace(beacon_base, signature_hex=crypto.sign(tx_priv, beacon_base.signed_payload()))
    good_w = [_witness(i, d) for i, d in enumerate([1.0, 2.0, 5.0, 10.0])]
    _print("[coverage] genuine", c_verifier.verify(tx, beacon, good_w, now=_NOW))
    bad_w = good_w + [_witness(4, 10.0, rssi=-30.0)]  # too strong for 10 km
    _print("[coverage] fabricated witness", c_verifier.verify(tx, beacon, bad_w, now=_NOW))

    # 3. Location / mapping
    g_priv, g_pub = crypto.generate_keypair()
    g_reg = MobileDeviceRegistration("gps-001", g_pub, Attestation.SOFTWARE_KEY)
    l_verifier = ProofOfLocationVerifier()
    guard_target(LocalVerifierTarget(l_verifier.category))
    track = [
        _gps_fix(g_priv, timestamp=_NOW - (5 - i) * 1.0, lat=_LAT + i * (15.0 / 111000.0),
                 accuracy_m=4.9 + 0.1 * math.sin(i))
        for i in range(6)
    ]
    _print("[location] genuine", l_verifier.verify(g_reg, track, now=_NOW))
    teleport = [
        _gps_fix(g_priv, timestamp=_NOW - 1.0, lat=_LAT),
        _gps_fix(g_priv, timestamp=_NOW, lat=_LAT + 1.0),  # ~111 km in 1 s
    ]
    _print("[location] teleport", l_verifier.verify(g_reg, teleport, now=_NOW))

    # 4. Corpus-level detection (Class F): individually-valid proofs that are
    #    collectively synthetic.
    _corpus_demo()


def _fleet(kind: str) -> list[DeviceSeries]:
    period, n, t = 60.0, 10, 20
    fvec = [
        ((999 * 2654435761 + (i + 1) * 40503) & 0xFFFFFFFF) % 100000 / 100000.0 for i in range(t)
    ]
    fleet: list[DeviceSeries] = []
    for k in range(n):
        off = ((k * 0.618) % 1.0) * period
        amp = 0.2 + 0.1 * k
        ts: list[float] = []
        vals: list[float] = []
        for i in range(t):
            noise = fvec[(i + k) % t] if kind == "homogeneous" else (
                ((k + 1) * 2654435761 + (i + 1) * 40503) & 0xFFFFFFFF
            ) % 100000 / 100000.0
            scale = 0.5 if kind == "homogeneous" else amp
            v = round((20.0 + 0.5 * math.sin(i / 3.0) + scale * (noise * 2 - 1)) / 0.1) * 0.1
            ts.append(i * period + off)
            vals.append(v)
        fleet.append(DeviceSeries(f"d-{k}", tuple(ts), tuple(vals)))
    return fleet


def _corpus_demo() -> None:
    det = StatisticalCorpusDetector()
    for kind, label in [("genuine", "[corpus] independent fleet"),
                        ("homogeneous", "[corpus] cloned-generator fleet")]:
        report = det.analyze(_fleet(kind))
        print(f"\n{label}: {'FLAGGED' if report.flagged else 'clean'}")
        for r in report.results:
            mark = "!! " if r.flagged else "ok "
            print(f"  {mark}{r.name:<24} score={r.score:.2f} (thr {r.threshold:.2f})")


if __name__ == "__main__":
    main()
