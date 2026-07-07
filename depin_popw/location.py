"""Reference verifier for location / mapping (Proof-of-Location) DePIN proofs.

Models the checks a mapping network runs on a device's submitted GPS trajectory.
It is the *defender* and a target for later forgery modules; it forges nothing.
Unlike RF-level GNSS spoofing research, this verifier operates at the
self-reported data layer: a software node that fabricates the position field,
with no radio in the loop -- exactly the Class D setting.

Thresholds are pinned to primary sources:

* Consumer GPS horizontal accuracy ~4.9 m under open sky, degrading near
  obstructions -- gps.gov (GPS Accuracy). Urban smartphone accuracy ~7-13 m
  (Merry & Bettinger, PLOS ONE 2019).
* HDOP is a unitless multiplier on range error; <=2 survey-grade, <=3 general
  mapping (standard GNSS practice).
* Speed and acceleration bounds are ordinary vehicle physics.

Checks map to forgery classes: signature -> Class E; accuracy/HDOP bounds ->
Class A; speed and acceleration -> Class D (teleport / impossible motion);
cadence and replay -> Class B; statistical -> Class F.
"""
from __future__ import annotations

import json
import statistics
import time
from collections.abc import Sequence
from dataclasses import dataclass

from . import crypto
from .geo import haversine_km
from .proofs import Attestation
from .verdict import CheckResult, Decision, Severity, Verdict

__all__ = [
    "MobileDeviceRegistration",
    "GpsFix",
    "LocationConfig",
    "ProofOfLocationVerifier",
]


@dataclass(frozen=True)
class MobileDeviceRegistration:
    """A mobile device's on-network identity (no fixed location)."""

    device_id: str
    public_key_hex: str
    attestation: Attestation


@dataclass(frozen=True)
class GpsFix:
    """A single signed GPS fix in a trajectory."""

    device_id: str
    timestamp: float
    lat: float
    lon: float
    accuracy_m: float  # reported horizontal accuracy
    hdop: float
    signature_hex: str
    nonce: str | None = None

    def signed_payload(self) -> bytes:
        payload = {
            "device_id": self.device_id,
            "timestamp": self.timestamp,
            "lat": self.lat,
            "lon": self.lon,
            "accuracy_m": self.accuracy_m,
            "hdop": self.hdop,
            "nonce": self.nonce,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class LocationConfig:
    """Location-verifier thresholds. Grounded in gps.gov / GNSS practice; tunable."""

    # accuracy / geometry
    min_accuracy_m: float = 0.05  # below this is implausible for the mapping context
    max_accuracy_m: float = 50.0  # beyond this there is no usable fix
    min_hdop: float = 0.5
    max_hdop: float = 6.0  # survey <=2, mapping <=3; 6 is a generous ceiling
    # motion
    max_speed_mps: float = 60.0  # ~216 km/h
    max_accel_mps2: float = 15.0  # ~1.5 g
    # cadence
    expected_interval_s: float = 1.0
    interval_jitter_s: float = 0.5
    max_clock_skew_s: float = 120.0
    # statistical mimicry (Class F)
    statistical_min_fixes: int = 5
    min_accuracy_stdev_m: float = 0.001


class ProofOfLocationVerifier:
    """Verify a GPS trajectory against a mobile device registration."""

    category = "location_mapping"

    def __init__(self, config: LocationConfig | None = None) -> None:
        self.config = config or LocationConfig()

    def verify(
        self,
        registration: MobileDeviceRegistration,
        fixes: Sequence[GpsFix],
        *,
        now: float | None = None,
        seen_nonces: frozenset[str] = frozenset(),
        seen_fix_keys: frozenset[tuple[str, float]] = frozenset(),
    ) -> Verdict:
        """Return a :class:`Verdict` for a trajectory claimed by ``registration``."""
        if not fixes:
            empty = CheckResult("nonempty", False, Severity.CRITICAL, "no fixes submitted")
            return Verdict(Decision.REJECT, (empty,))

        ref_now = now if now is not None else time.time()
        ordered = sorted(fixes, key=lambda f: (f.timestamp, f.device_id))
        results: list[CheckResult] = [
            self._check_signature(registration, ordered),
            self._check_accuracy(ordered),
            self._check_speed(ordered),
            self._check_acceleration(ordered),
            self._check_cadence(ordered, ref_now),
            self._check_replay(ordered, seen_nonces, seen_fix_keys),
            self._check_statistical(ordered),
        ]
        return Verdict(self._decide(results), tuple(results))

    # -- check families -------------------------------------------------------

    def _check_signature(
        self, reg: MobileDeviceRegistration, ordered: list[GpsFix]
    ) -> CheckResult:
        note = (
            "software-key attestation proves key possession only"
            if reg.attestation is Attestation.SOFTWARE_KEY
            else "hardware-attested device"
        )
        for i, f in enumerate(ordered):
            if f.device_id != reg.device_id:
                return CheckResult(
                    "signature", False, Severity.CRITICAL, f"fix {i}: device_id mismatch"
                )
            if not crypto.verify(reg.public_key_hex, f.signed_payload(), f.signature_hex):
                return CheckResult(
                    "signature", False, Severity.CRITICAL, f"fix {i}: invalid signature"
                )
        return CheckResult("signature", True, Severity.CRITICAL, note)

    def _check_accuracy(self, ordered: list[GpsFix]) -> CheckResult:
        c = self.config
        for i, f in enumerate(ordered):
            if not (c.min_accuracy_m <= f.accuracy_m <= c.max_accuracy_m):
                return CheckResult(
                    "accuracy_bounds",
                    False,
                    Severity.MAJOR,
                    f"fix {i}: accuracy {f.accuracy_m} m outside "
                    f"[{c.min_accuracy_m}, {c.max_accuracy_m}] m",
                )
            if not (c.min_hdop <= f.hdop <= c.max_hdop):
                return CheckResult(
                    "accuracy_bounds",
                    False,
                    Severity.MAJOR,
                    f"fix {i}: HDOP {f.hdop} outside [{c.min_hdop}, {c.max_hdop}]",
                )
        return CheckResult(
            "accuracy_bounds", True, Severity.MAJOR, "reported accuracy and HDOP are plausible"
        )

    def _check_speed(self, ordered: list[GpsFix]) -> CheckResult:
        c = self.config
        for i in range(1, len(ordered)):
            prev, cur = ordered[i - 1], ordered[i]
            dt = cur.timestamp - prev.timestamp
            if dt <= 0:
                continue  # cadence handles non-positive spacing
            speed = haversine_km(prev.lat, prev.lon, cur.lat, cur.lon) * 1000.0 / dt
            if speed > c.max_speed_mps:
                return CheckResult(
                    "speed_plausibility",
                    False,
                    Severity.MAJOR,
                    f"fix {i}: implied speed {speed:.1f} m/s exceeds {c.max_speed_mps} m/s",
                )
        return CheckResult(
            "speed_plausibility", True, Severity.MAJOR, "implied speeds are physically plausible"
        )

    def _check_acceleration(self, ordered: list[GpsFix]) -> CheckResult:
        c = self.config
        speeds: list[tuple[float, float]] = []  # (end_timestamp, speed)
        for i in range(1, len(ordered)):
            prev, cur = ordered[i - 1], ordered[i]
            dt = cur.timestamp - prev.timestamp
            if dt <= 0:
                continue
            speed = haversine_km(prev.lat, prev.lon, cur.lat, cur.lon) * 1000.0 / dt
            speeds.append((cur.timestamp, speed))
        for i in range(1, len(speeds)):
            (t_prev, s_prev), (t_cur, s_cur) = speeds[i - 1], speeds[i]
            dt = t_cur - t_prev
            if dt <= 0:
                continue
            accel = abs(s_cur - s_prev) / dt
            if accel > c.max_accel_mps2:
                return CheckResult(
                    "acceleration",
                    False,
                    Severity.MAJOR,
                    f"acceleration {accel:.1f} m/s^2 exceeds {c.max_accel_mps2} m/s^2",
                )
        return CheckResult(
            "acceleration", True, Severity.MAJOR, "acceleration within physical limits"
        )

    def _check_cadence(self, ordered: list[GpsFix], ref_now: float) -> CheckResult:
        c = self.config
        for i, f in enumerate(ordered):
            if f.timestamp > ref_now + c.max_clock_skew_s:
                return CheckResult(
                    "cadence", False, Severity.MAJOR, f"fix {i}: timestamp is future-dated"
                )
        lo = c.expected_interval_s - c.interval_jitter_s
        hi = c.expected_interval_s + c.interval_jitter_s
        for i in range(1, len(ordered)):
            dt = ordered[i].timestamp - ordered[i - 1].timestamp
            if not (lo <= dt <= hi):
                return CheckResult(
                    "cadence",
                    False,
                    Severity.MAJOR,
                    f"gap {dt:.2f}s between fixes {i - 1},{i} outside [{lo}, {hi}]s",
                )
        return CheckResult(
            "cadence", True, Severity.MAJOR, "fix timestamps monotonic and well-spaced"
        )

    def _check_replay(
        self,
        ordered: list[GpsFix],
        seen_nonces: frozenset[str],
        seen_fix_keys: frozenset[tuple[str, float]],
    ) -> CheckResult:
        keys_seen: set[tuple[str, float]] = set()
        nonces_seen: set[str] = set()
        for i, f in enumerate(ordered):
            key = (f.device_id, f.timestamp)
            if key in keys_seen or key in seen_fix_keys:
                return CheckResult(
                    "replay", False, Severity.MAJOR, f"fix {i}: duplicate (device, timestamp)"
                )
            keys_seen.add(key)
            if f.nonce is not None:
                if f.nonce in nonces_seen or f.nonce in seen_nonces:
                    return CheckResult(
                        "replay", False, Severity.MAJOR, f"fix {i}: reused nonce {f.nonce!r}"
                    )
                nonces_seen.add(f.nonce)
        return CheckResult("replay", True, Severity.MAJOR, "no duplicate fixes or reused nonces")

    def _check_statistical(self, ordered: list[GpsFix]) -> CheckResult:
        c = self.config
        if len(ordered) < c.statistical_min_fixes:
            return CheckResult(
                "statistical",
                True,
                Severity.MINOR,
                f"trajectory too short ({len(ordered)}) for statistical check",
            )
        acc_sd = statistics.pstdev([f.accuracy_m for f in ordered])
        if acc_sd < c.min_accuracy_stdev_m:
            return CheckResult(
                "statistical",
                False,
                Severity.MINOR,
                f"reported accuracy implausibly constant (sd={acc_sd:.5f} m)",
            )
        return CheckResult(
            "statistical", True, Severity.MINOR, "reported accuracy varies naturally"
        )

    @staticmethod
    def _decide(results: list[CheckResult]) -> Decision:
        failed = {r.severity for r in results if not r.passed}
        if Severity.CRITICAL in failed or Severity.MAJOR in failed:
            return Decision.REJECT
        if Severity.MINOR in failed:
            return Decision.FLAG
        return Decision.ACCEPT
