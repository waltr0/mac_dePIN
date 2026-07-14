"""Canonical serialization: byte-stability and that every proof model uses it."""
from __future__ import annotations

from depin_popw.coverage import BeaconReport, WitnessReport
from depin_popw.location import GpsFix
from depin_popw.proofs import SensorReading
from depin_popw.serialization import canonical_json


def test_canonical_json_sorted_and_compact() -> None:
    assert canonical_json({"b": 1, "a": 2}) == b'{"a":2,"b":1}'


def test_canonical_json_key_order_independent() -> None:
    assert canonical_json({"a": 1, "b": 2}) == canonical_json({"b": 2, "a": 1})


def test_sensor_reading_signed_payload_is_canonical() -> None:
    r = SensorReading("d", 1.0, 47.0, -122.0, 20.0, 55.0, 1013.0, 10.0, "sig-ignored", "n1")
    assert r.signed_payload() == canonical_json(
        {
            "device_id": "d",
            "timestamp": 1.0,
            "lat": 47.0,
            "lon": -122.0,
            "temperature_c": 20.0,
            "humidity_pct": 55.0,
            "pressure_hpa": 1013.0,
            "dew_point_c": 10.0,
            "nonce": "n1",
        }
    )


def test_signed_payload_excludes_signature_field() -> None:
    # Two readings differing only in the signature must sign the same bytes.
    a = GpsFix("d", 1.0, 47.0, -122.0, 4.9, 1.0, "sig-A", None)
    b = GpsFix("d", 1.0, 47.0, -122.0, 4.9, 1.0, "sig-B", None)
    assert a.signed_payload() == b.signed_payload()


def test_beacon_and_witness_payloads_are_stable() -> None:
    beacon = BeaconReport("b1", "tx", 27.0, 915.0, 0.0, "sig")
    witness = WitnessReport("b1", "w1", -100.0, 5.0, 0.0, "sig")
    # deterministic across calls
    assert beacon.signed_payload() == beacon.signed_payload()
    assert witness.signed_payload() == witness.signed_payload()
    # beacon_id present in both, byte-stable
    assert b'"beacon_id":"b1"' in beacon.signed_payload()
    assert b'"beacon_id":"b1"' in witness.signed_payload()
