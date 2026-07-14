"""Self-test CLI: exercise all three reference verifiers through the guard.

Run with ``python -m depin_popw.cli``. For each category it verifies a genuine
proof and a trivially malformed one, routing the (local) verifier through the
containment guard. The malformed cases here are simple physical violations for
demonstration -- not forgery clients. Real forgery modules arrive in later
stages and remain bound by the same guard.
"""
from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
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
from .detectors import CorpusReport, DeviceSeries, StatisticalCorpusDetector
from .geo import haversine_km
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


def _verifier_sections() -> list[tuple[str, Verdict]]:
    """Build the per-proof self-test scenarios and their verdicts, in order.

    Each verifier is resolved through the containment guard before use, exactly
    as a real caller must. Construction is deterministic, so the verdicts (and
    hence the rendered output) are identical on every run.
    """
    sections: list[tuple[str, Verdict]] = []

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
    sections.append(("[sensing] genuine", s_verifier.verify(s_reg, genuine, now=_NOW)))
    forged = [_sensing_reading(s_priv, timestamp=_NOW, lat=0.0, lon=0.0)]
    sections.append(("[sensing] forged location", s_verifier.verify(s_reg, forged, now=_NOW)))

    # 2. Wireless coverage
    tx_priv, tx_pub = crypto.generate_keypair()
    tx = DeviceRegistration("tx-001", tx_pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    c_verifier = ProofOfCoverageVerifier()
    guard_target(LocalVerifierTarget(c_verifier.category))
    beacon_base = BeaconReport("beacon-abc", "tx-001", _TXP, _FREQ, _NOW, "")
    beacon = replace(beacon_base, signature_hex=crypto.sign(tx_priv, beacon_base.signed_payload()))
    good_w = [_witness(i, d) for i, d in enumerate([1.0, 2.0, 5.0, 10.0])]
    sections.append(("[coverage] genuine", c_verifier.verify(tx, beacon, good_w, now=_NOW)))
    bad_w = good_w + [_witness(4, 10.0, rssi=-30.0)]  # too strong for 10 km
    sections.append(
        ("[coverage] fabricated witness", c_verifier.verify(tx, beacon, bad_w, now=_NOW))
    )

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
    sections.append(("[location] genuine", l_verifier.verify(g_reg, track, now=_NOW)))
    teleport = [
        _gps_fix(g_priv, timestamp=_NOW - 1.0, lat=_LAT),
        _gps_fix(g_priv, timestamp=_NOW, lat=_LAT + 1.0),  # ~111 km in 1 s
    ]
    sections.append(("[location] teleport", l_verifier.verify(g_reg, teleport, now=_NOW)))
    return sections


def _selftest_json(
    sections: Sequence[tuple[str, Verdict]],
    corpus: Sequence[tuple[str, CorpusReport]],
) -> dict[str, object]:
    """Structured (machine-readable) form of the self-test results."""
    return {
        "per_proof": [
            {
                "scenario": label,
                "decision": v.decision.value,
                "checks": [
                    {
                        "name": r.name,
                        "passed": r.passed,
                        "severity": r.severity.value,
                        "detail": r.detail,
                    }
                    for r in v.results
                ],
            }
            for label, v in sections
        ],
        "corpus": [
            {
                "fleet": label,
                "flagged": report.flagged,
                "detectors": [
                    {
                        "name": r.name,
                        "score": r.score,
                        "threshold": r.threshold,
                        "flagged": r.flagged,
                        "detail": r.detail,
                    }
                    for r in report.results
                ],
            }
            for label, report in corpus
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(
        prog="depin-popw-selftest",
        description=(
            "Self-test the three reference verifiers and the corpus detectors "
            "against genuine and trivially-forged proofs, all in-process through "
            "the containment guard. No network is ever contacted."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable JSON instead of the annotated text report",
    )
    ns = parser.parse_args(argv)

    sections = _verifier_sections()
    corpus = _corpus_sections()

    if ns.json:
        print(json.dumps(_selftest_json(sections, corpus), indent=2))
        return 0

    for label, verdict in sections:
        _print(label, verdict)
    # Corpus-level detection (Class F): individually-valid proofs that are
    # collectively synthetic.
    for label, report in corpus:
        _print_corpus(label, report)
    return 0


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


def _corpus_sections() -> list[tuple[str, CorpusReport]]:
    det = StatisticalCorpusDetector()
    return [
        (label, det.analyze(_fleet(kind)))
        for kind, label in [
            ("genuine", "[corpus] independent fleet"),
            ("homogeneous", "[corpus] cloned-generator fleet"),
        ]
    ]


def _print_corpus(label: str, report: CorpusReport) -> None:
    print(f"\n{label}: {'FLAGGED' if report.flagged else 'clean'}")
    for r in report.results:
        mark = "!! " if r.flagged else "ok "
        print(f"  {mark}{r.name:<24} score={r.score:.2f} (thr {r.threshold:.2f})")


if __name__ == "__main__":
    raise SystemExit(main())
