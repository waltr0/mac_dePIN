"""Tests for the location / mapping (Proof-of-Location) reference verifier."""
from __future__ import annotations

from dataclasses import replace

from depin_popw.location import GpsFix, MobileDeviceRegistration, ProofOfLocationVerifier
from depin_popw.verdict import Decision


def _v() -> ProofOfLocationVerifier:
    return ProofOfLocationVerifier()


def test_genuine_track_accepted(
    location_reg: MobileDeviceRegistration, genuine_track: list[GpsFix], now: float
) -> None:
    verdict = _v().verify(location_reg, genuine_track, now=now)
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_empty_track_rejected(location_reg: MobileDeviceRegistration, now: float) -> None:
    verdict = _v().verify(location_reg, [], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("nonempty").passed is False


def test_teleport_rejected(location_reg: MobileDeviceRegistration, make_fix, now: float) -> None:
    # Two fixes 1 s apart but ~1 degree of latitude (~111 km) apart -> impossible speed.
    f0 = make_fix(timestamp=now - 1.0, lat=47.6062)
    f1 = make_fix(timestamp=now, lat=48.6062)
    verdict = _v().verify(location_reg, [f0, f1], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("speed_plausibility").passed is False


def test_implausible_accuracy_rejected(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    fix = make_fix(timestamp=now, accuracy_m=0.001)  # sub-mm from a phone: implausible
    verdict = _v().verify(location_reg, [fix], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("accuracy_bounds").passed is False


def test_future_fix_rejected(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    fix = make_fix(timestamp=now + 10_000.0)
    verdict = _v().verify(location_reg, [fix], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("cadence").passed is False


def test_nonce_reuse_rejected(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    f0 = make_fix(timestamp=now - 1.0, nonce="n1")
    f1 = make_fix(timestamp=now, lat=47.60634, nonce="n1")
    verdict = _v().verify(location_reg, [f0, f1], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("replay").passed is False


def test_tampered_fix_signature_rejected(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    fix = make_fix(timestamp=now)
    tampered = replace(fix, lat=fix.lat + 0.5)  # unsigned change
    verdict = _v().verify(location_reg, [tampered], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("signature").passed is False


def test_impossible_acceleration_rejected(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    # Slow step then a fast step, each within the speed cap, but the change in
    # speed over 1 s exceeds the acceleration limit.
    f0 = make_fix(timestamp=now - 2.0, lat=47.60620)
    f1 = make_fix(timestamp=now - 1.0, lat=47.606218)  # ~2 m -> 2 m/s
    f2 = make_fix(timestamp=now, lat=47.606668)  # ~50 m -> 50 m/s
    verdict = _v().verify(location_reg, [f0, f1, f2], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("acceleration").passed is False


def test_too_constant_accuracy_flagged(
    location_reg: MobileDeviceRegistration, make_fix, now: float
) -> None:
    # Five valid fixes with identical reported accuracy -> zero variance -> flag.
    fixes = [
        make_fix(timestamp=now - (4 - i) * 1.0, lat=47.6062 + i * (15.0 / 111000.0),
                 accuracy_m=4.9, hdop=1.0)
        for i in range(5)
    ]
    verdict = _v().verify(location_reg, fixes, now=now)
    assert verdict.decision is Decision.FLAG
    assert verdict.check("statistical").passed is False
    assert all(r.passed for r in verdict.results if r.name != "statistical")
