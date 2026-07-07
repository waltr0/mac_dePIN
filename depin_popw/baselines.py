"""Genuine reference deployments, used to measure the *cost* of each defence.

A defence is only useful if it catches forgery without rejecting honest
participants. These generators produce genuine proofs -- values drawn from the
ground-truth field, hardware-attested keys, independently attested witnesses,
real co-presence -- so the harness can check that each defence's false-positive
rate on honest deployments is zero (on the modelled baseline; real deployments
with genuine microclimates or sparse infrastructure are exactly where the costs
in ``defenses.py`` bite).
"""
from __future__ import annotations

import math
from dataclasses import replace

from . import crypto
from .coverage import BeaconReport, WitnessReport, free_space_path_loss_db, helium_snr_ceiling_db
from .defenses import CoPresenceWitness, SyntheticReferenceField
from .geo import haversine_km
from .location import GpsFix, MobileDeviceRegistration
from .proofs import Attestation, DeviceRegistration, SensorReading

__all__ = [
    "reference_field",
    "genuine_sensing",
    "genuine_sensing_fleet",
    "genuine_coverage",
    "genuine_location",
]

_PERIOD = 60.0
_LAT, _LON = 47.6062, -122.3321
_TX_POWER_DBM, _FREQ_MHZ, _ANT_GAIN_DB = 27.0, 915.0, 6.0

SensingFleet = list[tuple[DeviceRegistration, list[SensorReading]]]
CoverageProof = tuple[
    DeviceRegistration, BeaconReport, list[tuple[DeviceRegistration, WitnessReport]]
]
LocationProof = tuple[MobileDeviceRegistration, list[GpsFix], list[CoPresenceWitness]]

_FIELD = SyntheticReferenceField()


def reference_field() -> SyntheticReferenceField:
    """The shared ground-truth field genuine data is drawn from."""
    return _FIELD


def _noise(seed: int, i: int) -> float:
    h = ((seed + 1) * 2654435761 + (i + 1) * 40503 + 12345) & 0xFFFFFFFF
    return (h % 100000) / 100000.0 * 2.0 - 1.0


def genuine_sensing() -> tuple[DeviceRegistration, list[SensorReading]]:
    """A genuine sensor: hardware-attested, values from the true field plus noise."""
    priv, pub = crypto.generate_keypair()
    reg = DeviceRegistration("gen-sensor", pub, _LAT, _LON, Attestation.HARDWARE_ATTESTED)
    readings: list[SensorReading] = []
    for i in range(6):
        ts = float(i * _PERIOD)
        temp = round((_FIELD.temperature_c(_LAT, _LON, ts) + 0.2 * _noise(1, i)) / 0.1) * 0.1
        rh = 55.0 + 2.0 * math.cos(i / 4.0)
        press = 1013.0 + 0.2 * _noise(2, i)
        dew = _magnus(temp, rh)
        base = SensorReading("gen-sensor", ts, _LAT, _LON, temp, rh, press, dew, "", f"gen-{i}")
        readings.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
    return reg, readings


def genuine_sensing_fleet(*, size: int = 10, n: int = 12) -> SensingFleet:
    """A genuine, diverse, hardware-attested fleet drawn from the true field."""
    fleet: SensingFleet = []
    for k in range(size):
        priv, pub = crypto.generate_keypair()
        reg = DeviceRegistration(f"gen-f{k}", pub, _LAT, _LON, Attestation.HARDWARE_ATTESTED)
        offset = ((k * 0.6180339887) % 1.0) * _PERIOD
        amp = 0.1 + 0.05 * k
        readings: list[SensorReading] = []
        for i in range(n):
            ts = i * _PERIOD + offset
            temp = round((_FIELD.temperature_c(_LAT, _LON, ts) + amp * _noise(k, i)) / 0.1) * 0.1
            rh = 55.0 + 2.0 * math.cos(i / 4.0)
            press = 1013.0 + amp * _noise(k + 100, i)
            dew = _magnus(temp, rh)
            base = SensorReading(
                f"gen-f{k}", ts, _LAT, _LON, temp, rh, press, dew, "", f"gen-f{k}-{i}"
            )
            readings.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
        fleet.append((reg, readings))
    return fleet


def genuine_coverage() -> CoverageProof:
    """A genuine coverage proof: dispersed, independently hardware-attested witnesses."""
    tx_priv, tx_pub = crypto.generate_keypair()
    tx = DeviceRegistration("gen-tx", tx_pub, _LAT, _LON, Attestation.HARDWARE_ATTESTED)
    beacon_base = BeaconReport("gen-beacon", "gen-tx", _TX_POWER_DBM, _FREQ_MHZ, 0.0, "")
    beacon = replace(beacon_base, signature_hex=crypto.sign(tx_priv, beacon_base.signed_payload()))
    witnesses: list[tuple[DeviceRegistration, WitnessReport]] = []
    for i, d_km in enumerate([1.0, 2.0, 5.0, 10.0]):
        wlat, wlon = _LAT + d_km / 111.0, _LON
        wpriv, wpub = crypto.generate_keypair()
        wid = f"gen-w{i}"
        wreg = DeviceRegistration(wid, wpub, wlat, wlon, Attestation.HARDWARE_ATTESTED)
        dist = haversine_km(_LAT, _LON, wlat, wlon)
        rssi = _TX_POWER_DBM + _ANT_GAIN_DB - free_space_path_loss_db(dist, _FREQ_MHZ) - 8.0
        snr = helium_snr_ceiling_db(dist) - 2.0
        wr = WitnessReport("gen-beacon", wid, rssi, snr, 0.05, "")
        wr = replace(wr, signature_hex=crypto.sign(wpriv, wr.signed_payload()))
        witnesses.append((wreg, wr))
    return tx, beacon, witnesses


def genuine_location() -> LocationProof:
    """A genuine trajectory with independent co-presence corroboration."""
    priv, pub = crypto.generate_keypair()
    reg = MobileDeviceRegistration("gen-loc", pub, Attestation.HARDWARE_ATTESTED)
    fixes: list[GpsFix] = []
    copresence: list[CoPresenceWitness] = []
    for i in range(6):
        lat = _LAT + i * (15.0 / 111000.0)
        acc = 4.9 + 0.1 * math.sin(i)
        hdop = 1.0 + 0.05 * math.cos(i)
        base = GpsFix("gen-loc", float(i), lat, _LON, acc, hdop, "", f"gen-loc-{i}")
        fixes.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
        copresence.append(CoPresenceWitness(float(i), attested=True))
    return reg, fixes, copresence


def _magnus(temp_c: float, rh_pct: float) -> float:
    a, b = 17.625, 243.04
    rh = max(min(rh_pct, 100.0), 1e-3) / 100.0
    gamma = math.log(rh) + (a * temp_c) / (b + temp_c)
    return (b * gamma) / (a - gamma)
