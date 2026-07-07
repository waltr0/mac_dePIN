"""Shared fixtures for the reference-verifier tests.

The genuine batch is deliberately *valid on every axis*: correct signatures,
Magnus-consistent dew points, monotonic well-spaced timestamps, natural noise,
and readings at the registered location. Each test then mutates a copy to trip
exactly one check family.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace

import pytest

from depin_popw import crypto
from depin_popw.proofs import Attestation, DeviceRegistration, SensorReading
from depin_popw.sensing import magnus_dew_point

FIXED_NOW = 1_700_000_000.0
REG_LAT = 47.6062
REG_LON = -122.3321

ReadingFactory = Callable[..., SensorReading]


@pytest.fixture
def keypair() -> tuple[str, str]:
    return crypto.generate_keypair()


@pytest.fixture
def registration(keypair: tuple[str, str]) -> DeviceRegistration:
    _, pub = keypair
    return DeviceRegistration(
        device_id="dev-001",
        public_key_hex=pub,
        registered_lat=REG_LAT,
        registered_lon=REG_LON,
        attestation=Attestation.SOFTWARE_KEY,
    )


@pytest.fixture
def now() -> float:
    return FIXED_NOW


@pytest.fixture
def make_reading(keypair: tuple[str, str]) -> ReadingFactory:
    """Return a factory that builds a correctly signed, self-consistent reading."""
    priv, _ = keypair

    def _make(
        *,
        device_id: str = "dev-001",
        timestamp: float,
        lat: float = REG_LAT,
        lon: float = REG_LON,
        temperature_c: float = 20.0,
        humidity_pct: float = 55.0,
        pressure_hpa: float = 1013.0,
        dew_point_c: float | None = None,
        nonce: str | None = None,
    ) -> SensorReading:
        dew = magnus_dew_point(temperature_c, humidity_pct) if dew_point_c is None else dew_point_c
        base = SensorReading(
            device_id=device_id,
            timestamp=timestamp,
            lat=lat,
            lon=lon,
            temperature_c=temperature_c,
            humidity_pct=humidity_pct,
            pressure_hpa=pressure_hpa,
            dew_point_c=dew,
            signature_hex="",
            nonce=nonce,
        )
        return replace(base, signature_hex=crypto.sign(priv, base.signed_payload()))

    return _make


@pytest.fixture
def genuine_batch(make_reading: ReadingFactory, now: float) -> list[SensorReading]:
    """Six valid readings, 60 s apart, ending at ``now``, with natural noise."""
    batch: list[SensorReading] = []
    for i in range(6):
        ts = now - 60.0 * (5 - i)
        temp = 20.0 + 0.1 * math.sin(i)  # deterministic small variation
        press = 1013.0 + 0.1 * math.cos(i)
        rh = 55.0 + 0.3 * i
        batch.append(
            make_reading(timestamp=ts, temperature_c=temp, humidity_pct=rh, pressure_hpa=press)
        )
    return batch


# --- coverage fixtures -----------------------------------------------------

from depin_popw.coverage import (  # noqa: E402
    BeaconReport,
    WitnessReport,
    free_space_path_loss_db,
    helium_snr_ceiling_db,
)
from depin_popw.geo import haversine_km  # noqa: E402

_TX_POWER_DBM = 27.0
_FREQ_MHZ = 915.0
_ANT_GAIN_DB = 6.0


@pytest.fixture
def coverage_env(now: float) -> dict[str, object]:
    """A builder for coverage scenarios that holds fresh keys per participant.

    Returns callables so tests can compose valid and forged beacons/witnesses.
    """
    tx_priv, tx_pub = crypto.generate_keypair()
    tx = DeviceRegistration("tx-001", tx_pub, REG_LAT, REG_LON, Attestation.SOFTWARE_KEY)

    def beacon(
        *, beacon_id: str = "beacon-abc", ts: float = now,
        tx_power: float = _TX_POWER_DBM, frequency: float = _FREQ_MHZ,
    ) -> BeaconReport:
        b = BeaconReport(beacon_id, "tx-001", tx_power, frequency, ts, "")
        return replace(b, signature_hex=crypto.sign(tx_priv, b.signed_payload()))

    def witness(
        index: int, distance_km: float, *, beacon_id: str = "beacon-abc",
        rssi: float | None = None, snr: float | None = None, ts: float = now + 0.05,
        lat: float | None = None, lon: float | None = None,
    ) -> tuple[DeviceRegistration, WitnessReport]:
        wlat = REG_LAT + distance_km / 111.0 if lat is None else lat
        wlon = REG_LON if lon is None else lon
        wpriv, wpub = crypto.generate_keypair()
        wid = f"w-{index}"
        wreg = DeviceRegistration(wid, wpub, wlat, wlon, Attestation.SOFTWARE_KEY)
        d = haversine_km(REG_LAT, REG_LON, wlat, wlon)
        r = (
            _TX_POWER_DBM + _ANT_GAIN_DB - free_space_path_loss_db(d, _FREQ_MHZ) - 8.0
            if rssi is None
            else rssi
        )
        s = helium_snr_ceiling_db(d) - 2.0 if snr is None else snr
        wr = WitnessReport(beacon_id, wid, r, s, ts, "")
        wr = replace(wr, signature_hex=crypto.sign(wpriv, wr.signed_payload()))
        return (wreg, wr)

    def valid_witnesses() -> list[tuple[DeviceRegistration, WitnessReport]]:
        return [witness(i, d) for i, d in enumerate([1.0, 2.0, 5.0, 10.0])]

    return {"tx": tx, "beacon": beacon, "witness": witness, "valid_witnesses": valid_witnesses}


# --- location fixtures -----------------------------------------------------

from depin_popw.location import GpsFix, MobileDeviceRegistration  # noqa: E402

FixFactory = Callable[..., GpsFix]


@pytest.fixture
def gps_keypair() -> tuple[str, str]:
    return crypto.generate_keypair()


@pytest.fixture
def location_reg(gps_keypair: tuple[str, str]) -> MobileDeviceRegistration:
    _, pub = gps_keypair
    return MobileDeviceRegistration("gps-001", pub, Attestation.SOFTWARE_KEY)


@pytest.fixture
def make_fix(gps_keypair: tuple[str, str]) -> FixFactory:
    priv, _ = gps_keypair

    def _make(
        *, timestamp: float, lat: float = REG_LAT, lon: float = REG_LON,
        accuracy_m: float = 4.9, hdop: float = 1.0, nonce: str | None = None,
    ) -> GpsFix:
        base = GpsFix("gps-001", timestamp, lat, lon, accuracy_m, hdop, "", nonce)
        return replace(base, signature_hex=crypto.sign(priv, base.signed_payload()))

    return _make


@pytest.fixture
def genuine_track(make_fix: FixFactory, now: float) -> list[GpsFix]:
    """Six valid fixes, 1 s apart, moving ~15 m/s north, with natural jitter."""
    fixes: list[GpsFix] = []
    for i in range(6):
        ts = now - (5 - i) * 1.0
        lat = REG_LAT + i * (15.0 / 111000.0)  # ~15 m north per second
        fixes.append(
            make_fix(timestamp=ts, lat=lat, accuracy_m=4.9 + 0.1 * math.sin(i),
                     hdop=1.0 + 0.05 * math.cos(i))
        )
    return fixes
