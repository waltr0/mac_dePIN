"""Tests for the environmental-sensing reference verifier.

A genuine batch must be accepted, and each deliberately malformed batch must be
rejected (or flagged) by *the intended check*, isolating one check family at a
time.
"""
from __future__ import annotations

from dataclasses import replace

from depin_popw.proofs import DeviceRegistration, SensorReading
from depin_popw.sensing import EnvironmentalSensingVerifier
from depin_popw.verdict import Decision


def _verifier() -> EnvironmentalSensingVerifier:
    return EnvironmentalSensingVerifier()


def test_genuine_batch_accepted(
    registration: DeviceRegistration, genuine_batch: list[SensorReading], now: float
) -> None:
    verdict = _verifier().verify(registration, genuine_batch, now=now)
    assert verdict.decision is Decision.ACCEPT, verdict.failed
    assert verdict.failed == ()


def test_empty_batch_rejected(registration: DeviceRegistration, now: float) -> None:
    verdict = _verifier().verify(registration, [], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("nonempty").passed is False


def test_out_of_bounds_temperature_rejected(
    registration: DeviceRegistration, genuine_batch: list[SensorReading], now: float
) -> None:
    batch = list(genuine_batch)
    batch[2] = replace(batch[2], temperature_c=500.0)  # signature now also invalid
    verdict = _verifier().verify(registration, batch, now=now)
    assert verdict.decision is Decision.REJECT
    # Tampering breaks the signature first (checked before bounds) -- that is
    # itself the correct, stronger rejection.
    assert verdict.check("signature").passed is False


def test_out_of_bounds_value_rejected_by_bounds(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    # A *properly signed* out-of-range reading isolates the bounds check.
    reading = make_reading(timestamp=now, humidity_pct=250.0, dew_point_c=5.0)
    verdict = _verifier().verify(registration, [reading], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("bounds").passed is False


def test_teleported_location_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    reading = make_reading(timestamp=now, lat=0.0, lon=0.0)
    verdict = _verifier().verify(registration, [reading], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("location_binding").passed is False


def test_future_timestamp_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    reading = make_reading(timestamp=now + 10_000.0)
    verdict = _verifier().verify(registration, [reading], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("cadence").passed is False


def test_cross_batch_replay_rejected(
    registration: DeviceRegistration, genuine_batch: list[SensorReading], now: float
) -> None:
    # Present a genuine batch, but tell the verifier the first reading's
    # (device, timestamp) was already seen. Internal spacing stays valid, so only
    # the replay check trips.
    first = genuine_batch[0]
    history = frozenset({(first.device_id, first.timestamp)})
    verdict = _verifier().verify(registration, genuine_batch, now=now, seen_reading_keys=history)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("replay").passed is False


def test_nonce_reuse_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    r0 = make_reading(timestamp=now - 60.0, nonce="abc")
    r1 = make_reading(timestamp=now, nonce="abc")
    verdict = _verifier().verify(registration, [r0, r1], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("replay").passed is False


def test_tampered_signature_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    reading = make_reading(timestamp=now)
    tampered = replace(reading, temperature_c=reading.temperature_c + 3.0)  # unsigned change
    verdict = _verifier().verify(registration, [tampered], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("signature").passed is False


def test_dew_point_exceeds_temperature_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    reading = make_reading(timestamp=now, temperature_c=15.0, dew_point_c=30.0)
    verdict = _verifier().verify(registration, [reading], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("cross_variable").passed is False


def test_impossible_rate_of_change_rejected(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    # +40 C over 60 s = 0.667 C/s, above the 0.5 C/s continuity ceiling, while
    # every other axis stays valid.
    r0 = make_reading(timestamp=now - 60.0, temperature_c=20.0, humidity_pct=55.0)
    r1 = make_reading(timestamp=now, temperature_c=60.0, humidity_pct=55.0)
    verdict = _verifier().verify(registration, [r0, r1], now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("continuity").passed is False


def test_too_clean_batch_flagged(
    registration: DeviceRegistration, make_reading, now: float
) -> None:
    # Five identical (but individually valid) readings -> zero variance -> the
    # statistical check flags rather than rejects (Class F frontier).
    batch = [make_reading(timestamp=now - 60.0 * (4 - i)) for i in range(5)]
    verdict = _verifier().verify(registration, batch, now=now)
    assert verdict.decision is Decision.FLAG
    assert verdict.check("statistical").passed is False
    # Nothing MAJOR/CRITICAL fired.
    assert all(r.passed for r in verdict.results if r.name != "statistical")
