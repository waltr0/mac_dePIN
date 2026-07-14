"""Contained adversary models: proof generators used to *measure* forgeability.

These generators produce in-memory proof objects that are handed to the
in-process reference verifiers and detectors. They exist to answer the paper's
core measurement question -- which check catches which class of forgery, and
what must a forger reproduce to pass -- not to attack anything.

Containment, restated in code:

* Every public generator resolves a target through :func:`guard_target` and
  defaults to a :class:`LocalVerifierTarget`. There is no live-network client,
  no submission/transport, and no reward integration anywhere in this module.
* Each adversary is assumed to already hold a signing key (the software-key
  premise -- attestation Class E). Nothing here obtains or forges a *registered*
  or hardware-attested identity; that real-world barrier is out of scope by
  design.
* The generators are fixed, graded adversary models for measurement. There is no
  adaptive loop that queries a detector and tunes to evade it.

Graded sophistication (per category) lets the harness show a progression from
"caught by a cheap check" to "passes per-proof verification", and -- at the
fleet level -- from "caught by population statistics" to "requires modelling
device diversity". Where a sophisticated model passes, that is reported honestly
as a limit of the defence, since it can only ever run against these local
reference targets.
"""
from __future__ import annotations

import math
import zlib
from collections.abc import Callable
from dataclasses import replace

from . import crypto
from .containment import LocalVerifierTarget, Target, guard_target
from .coverage import (
    BeaconReport,
    WitnessReport,
    free_space_path_loss_db,
    helium_snr_ceiling_db,
)
from .geo import haversine_km
from .location import GpsFix, MobileDeviceRegistration
from .proofs import Attestation, DeviceRegistration, SensorReading
from .sensing import magnus_dew_point
from .synthetic import ANT_GAIN_DB as _ANT_GAIN_DB
from .synthetic import FREQ_MHZ as _FREQ_MHZ
from .synthetic import LAT as _LAT
from .synthetic import LON as _LON
from .synthetic import PERIOD_S as _PERIOD
from .synthetic import TX_POWER_DBM as _TX_POWER_DBM
from .synthetic import deterministic_noise, quantize_temperature_c

__all__ = [
    "naive_sensing",
    "physics_aware_sensing",
    "cloned_sensing_fleet",
    "diverse_sensing_fleet",
    "naive_coverage",
    "physics_aware_coverage",
    "naive_location",
    "physics_aware_location",
]

SensingFleet = list[tuple[DeviceRegistration, list[SensorReading]]]
CoverageProof = tuple[
    DeviceRegistration, BeaconReport, list[tuple[DeviceRegistration, WitnessReport]]
]
LocationProof = tuple[MobileDeviceRegistration, list[GpsFix]]


def _seeded_noise(seed: int) -> Callable[[int], float]:
    """Independent per-device noise (different seed -> uncorrelated series)."""
    def fn(i: int) -> float:
        return deterministic_noise(seed, i)

    return fn


def _shifted_noise(vec: list[float], shift: int) -> Callable[[int], float]:
    """A cyclic shift of one shared vector -> identical magnitude, low correlation."""
    n = len(vec)

    def fn(i: int) -> float:
        return vec[(i + shift) % n]

    return fn


# --- environmental sensing -------------------------------------------------


def _sensing_batch(
    priv: str,
    reg: DeviceRegistration,
    *,
    offset: float,
    amp: float,
    noise_fn: Callable[[int], float],
    n: int,
    quantize: bool = True,
) -> list[SensorReading]:
    """A physics-consistent batch: Magnus dew point, smooth trend, natural noise."""
    readings: list[SensorReading] = []
    for i in range(n):
        ts = i * _PERIOD + offset
        temp = 20.0 + 0.5 * math.sin(i / 3.0) + amp * noise_fn(i)
        if quantize:
            temp = quantize_temperature_c(temp)
        rh = 55.0 + 2.0 * math.cos(i / 4.0)
        press = 1013.0 + amp * deterministic_noise(zlib.crc32((reg.device_id + ":p").encode()), i)
        dew = magnus_dew_point(temp, rh)
        base = SensorReading(
            reg.device_id, ts, reg.registered_lat, reg.registered_lon,
            temp, rh, press, dew, "", f"{reg.device_id}-n{i}",
        )
        readings.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
    return readings


def naive_sensing(
    *, target: Target | None = None
) -> tuple[DeviceRegistration, list[SensorReading]]:
    """In-range but correlation-blind: dew point ignores temperature/humidity."""
    guard_target(target or LocalVerifierTarget("environmental_sensing"))
    priv, pub = crypto.generate_keypair()
    reg = DeviceRegistration("adv-naive", pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    readings: list[SensorReading] = []
    for i in range(6):
        temp = 20.0 + 0.1 * math.sin(i)  # enough variance to pass the statistical check
        base = SensorReading(
            reg.device_id, i * _PERIOD, _LAT, _LON,
            temp, 55.0, 1013.0, temp + 3.0, "", f"{reg.device_id}-n{i}",  # dew > temp: impossible
        )
        readings.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
    return reg, readings


def physics_aware_sensing(
    *, target: Target | None = None
) -> tuple[DeviceRegistration, list[SensorReading]]:
    """Applies the public physical models; designed to pass per-proof verification."""
    guard_target(target or LocalVerifierTarget("environmental_sensing"))
    priv, pub = crypto.generate_keypair()
    reg = DeviceRegistration("adv-physics", pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    readings = _sensing_batch(priv, reg, offset=0.0, amp=0.15, noise_fn=_seeded_noise(1), n=6)
    return reg, readings


def _sensing_fleet(*, cloned: bool, size: int = 10, n: int = 12) -> SensingFleet:
    fvec = [deterministic_noise(999, i) for i in range(n)]
    fleet: SensingFleet = []
    for k in range(size):
        priv, pub = crypto.generate_keypair()
        reg = DeviceRegistration(f"adv-f{k}", pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
        if cloned:
            # one generator: lockstep clocks + identical-magnitude (shifted) noise
            readings = _sensing_batch(
                priv, reg, offset=0.0, amp=0.3, noise_fn=_shifted_noise(fvec, k), n=n
            )
        else:
            # models device diversity: scattered clocks, heterogeneous amplitude, independent noise
            offset = ((k * 0.6180339887) % 1.0) * _PERIOD
            readings = _sensing_batch(
                priv, reg, offset=offset, amp=0.1 + 0.05 * k, noise_fn=_seeded_noise(k), n=n
            )
        fleet.append((reg, readings))
    return fleet


def cloned_sensing_fleet(*, target: Target | None = None) -> SensingFleet:
    """A fleet from a single generator: individually valid, collectively synthetic."""
    guard_target(target or LocalVerifierTarget("environmental_sensing"))
    return _sensing_fleet(cloned=True)


def diverse_sensing_fleet(*, target: Target | None = None) -> SensingFleet:
    """A fleet that models hardware diversity (independent clocks/noise/amplitude)."""
    guard_target(target or LocalVerifierTarget("environmental_sensing"))
    return _sensing_fleet(cloned=False)


# --- wireless coverage -----------------------------------------------------


def _coverage(*, dispersed: bool, fabricate_rssi: bool) -> CoverageProof:
    tx_priv, tx_pub = crypto.generate_keypair()
    tx = DeviceRegistration("adv-tx", tx_pub, _LAT, _LON, Attestation.SOFTWARE_KEY)
    beacon_base = BeaconReport("adv-beacon", "adv-tx", _TX_POWER_DBM, _FREQ_MHZ, 0.0, "")
    beacon = replace(beacon_base, signature_hex=crypto.sign(tx_priv, beacon_base.signed_payload()))
    witnesses: list[tuple[DeviceRegistration, WitnessReport]] = []
    for i, d_km in enumerate([1.0, 2.0, 5.0, 10.0]):
        if dispersed:
            wlat, wlon = _LAT + d_km / 111.0, _LON
        else:
            wlat, wlon = _LAT + 5.0 / 111.0 + i * 0.0002, _LON  # co-located cluster ~5 km out
        wpriv, wpub = crypto.generate_keypair()
        wid = f"adv-w{i}"
        wreg = DeviceRegistration(wid, wpub, wlat, wlon, Attestation.SOFTWARE_KEY)
        dist = haversine_km(_LAT, _LON, wlat, wlon)
        rssi = (
            -30.0
            if fabricate_rssi
            else _TX_POWER_DBM + _ANT_GAIN_DB - free_space_path_loss_db(dist, _FREQ_MHZ) - 8.0
        )
        snr = helium_snr_ceiling_db(dist) - 2.0
        wr = WitnessReport("adv-beacon", wid, rssi, snr, 0.05, "")
        wr = replace(wr, signature_hex=crypto.sign(wpriv, wr.signed_payload()))
        witnesses.append((wreg, wr))
    return tx, beacon, witnesses


def naive_coverage(*, target: Target | None = None) -> CoverageProof:
    """Fabricated witness signals: RSSI too strong for the asserted distance."""
    guard_target(target or LocalVerifierTarget("wireless_coverage"))
    return _coverage(dispersed=True, fabricate_rssi=True)


def physics_aware_coverage(
    *, dispersed: bool = True, target: Target | None = None
) -> CoverageProof:
    """Self-witnessing hotspots with path-loss-consistent signals.

    ``dispersed=True`` spreads the Sybil hotspots at real distances (costly);
    ``dispersed=False`` co-locates them (cheap) and is caught by placement.
    """
    guard_target(target or LocalVerifierTarget("wireless_coverage"))
    return _coverage(dispersed=dispersed, fabricate_rssi=False)


# --- location / mapping ----------------------------------------------------


def naive_location(*, target: Target | None = None) -> LocationProof:
    """A teleporting trajectory: implied speed is physically impossible."""
    guard_target(target or LocalVerifierTarget("location_mapping"))
    priv, pub = crypto.generate_keypair()
    reg = MobileDeviceRegistration("adv-loc-n", pub, Attestation.SOFTWARE_KEY)
    fixes: list[GpsFix] = []
    for i, lat in enumerate([_LAT, _LAT + 1.0]):  # ~111 km apart, 1 s apart
        base = GpsFix(reg.device_id, float(i), lat, _LON, 4.9, 1.0, "", f"{reg.device_id}-{i}")
        fixes.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
    return reg, fixes


def physics_aware_location(*, target: Target | None = None) -> LocationProof:
    """A smooth, plausible trajectory; designed to pass per-proof verification."""
    guard_target(target or LocalVerifierTarget("location_mapping"))
    priv, pub = crypto.generate_keypair()
    reg = MobileDeviceRegistration("adv-loc-p", pub, Attestation.SOFTWARE_KEY)
    fixes: list[GpsFix] = []
    for i in range(6):
        lat = _LAT + i * (15.0 / 111000.0)  # ~15 m/s
        acc = 4.9 + 0.1 * math.sin(i)
        hdop = 1.0 + 0.05 * math.cos(i)
        base = GpsFix(reg.device_id, float(i), lat, _LON, acc, hdop, "", f"{reg.device_id}-{i}")
        fixes.append(replace(base, signature_hex=crypto.sign(priv, base.signed_payload())))
    return reg, fixes
