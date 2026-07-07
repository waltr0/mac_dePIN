"""Reference verifier for environmental-sensing DePIN proofs.

This is the *defender*. It reconstructs, from public verification patterns common
to signed-sensor networks, the checks such a network runs on submitted readings.
It is the target that later forgery modules attack -- we build the target first,
then attack our own target. Nothing here forges anything.

The eight check families and the attack class each one exists to resist:

    signature          -- Ed25519 over the reading            (Class E: attestation emulation)
    bounds             -- values within physical ranges       (Class A: synthetic data)
    continuity         -- rate-of-change within physical limit (Class A)
    cross_variable     -- temp / humidity / dew-point agree    (Class A -- correlations)
    cadence            -- timestamps monotonic, well-spaced,
                          not future-dated                     (Class B: replay/relay)
    replay             -- no duplicate readings / reused nonce (Class B)
    location_binding   -- readings match registered position   (Class D: location forgery)
    statistical        -- readings show natural variance       (Class F: statistical mimicry)

Every threshold lives in :class:`SensingConfig` so the measurement harness can
sweep them; the statistical floor in particular is a research variable (the
Class F frontier), not a fixed truth.
"""
from __future__ import annotations

import math
import statistics
import time
from collections.abc import Sequence
from dataclasses import dataclass

from . import crypto
from .proofs import Attestation, DeviceRegistration, SensorReading
from .verdict import CheckResult, Decision, Severity, Verdict

__all__ = ["SensingConfig", "EnvironmentalSensingVerifier", "magnus_dew_point"]


def magnus_dew_point(temp_c: float, rh_pct: float) -> float:
    """Dew point from temperature and relative humidity via the Magnus formula.

    Used both by this verifier's cross-variable check and by test fixtures so that
    genuine readings are internally consistent. Humidity is clamped to a small
    positive value to keep the logarithm finite, and temperature is clamped to a
    physically wide interior range so the formula stays total on adversarial input
    (the raw Magnus expression is singular at t = -243.04 C). In-range values are
    unaffected.
    """
    a, b = 17.625, 243.04
    rh = max(min(rh_pct, 100.0), 1e-3) / 100.0
    temp = max(min(temp_c, 100.0), -100.0)  # keep (b+temp) and (a-gamma) away from zero
    gamma = math.log(rh) + (a * temp) / (b + temp)
    return (b * gamma) / (a - gamma)


@dataclass(frozen=True)
class SensingConfig:
    """All thresholds for the sensing verifier. Grounded in physics; tunable."""

    # physical bounds
    temp_min_c: float = -90.0
    temp_max_c: float = 60.0
    humidity_min_pct: float = 0.0
    humidity_max_pct: float = 100.0
    pressure_min_hpa: float = 870.0
    pressure_max_hpa: float = 1085.0
    dew_point_min_c: float = -100.0
    dew_point_max_c: float = 60.0
    # continuity: maximum plausible change per second
    max_temp_rate_c_per_s: float = 0.5
    max_pressure_rate_hpa_per_s: float = 0.5
    max_humidity_rate_pct_per_s: float = 5.0
    # cadence
    expected_interval_s: float = 60.0
    interval_jitter_s: float = 15.0
    max_clock_skew_s: float = 120.0
    # location binding (stationary sensor); ~0.01 deg lat ~= 1.1 km
    location_tolerance_deg: float = 0.01
    # cross-variable tolerance between reported and Magnus-derived dew point
    dew_point_slack_c: float = 1.5
    # statistical mimicry frontier (Class F): batches this long or longer must
    # show at least this much spread, or they are flagged as too clean
    statistical_min_readings: int = 5
    min_temp_stdev_c: float = 0.01
    min_pressure_stdev_hpa: float = 0.01


class EnvironmentalSensingVerifier:
    """Verify a batch of sensor readings against a device registration."""

    category = "environmental_sensing"

    def __init__(self, config: SensingConfig | None = None) -> None:
        self.config = config or SensingConfig()

    def verify(
        self,
        registration: DeviceRegistration,
        readings: Sequence[SensorReading],
        *,
        now: float | None = None,
        seen_nonces: frozenset[str] = frozenset(),
        seen_reading_keys: frozenset[tuple[str, float]] = frozenset(),
    ) -> Verdict:
        """Return a :class:`Verdict` for ``readings`` claimed by ``registration``.

        ``now`` fixes the reference time for the future-dating check (defaults to
        wall clock; tests pass it explicitly for determinism). ``seen_nonces`` and
        ``seen_reading_keys`` carry history so cross-batch replay is caught.
        """
        if not readings:
            empty = CheckResult("nonempty", False, Severity.CRITICAL, "no readings submitted")
            return Verdict(Decision.REJECT, (empty,))

        ref_now = now if now is not None else time.time()
        # Deterministic processing order, independent of input ordering.
        ordered = sorted(readings, key=lambda r: (r.timestamp, r.device_id))

        results: list[CheckResult] = [
            self._check_signature(registration, ordered),
            self._check_bounds(ordered),
            self._check_continuity(ordered),
            self._check_cross_variable(ordered),
            self._check_cadence(ordered, ref_now),
            self._check_replay(ordered, seen_nonces, seen_reading_keys),
            self._check_location(registration, ordered),
            self._check_statistical(ordered),
        ]
        return Verdict(self._decide(results), tuple(results))

    # -- individual check families -------------------------------------------

    def _check_signature(
        self, reg: DeviceRegistration, ordered: list[SensorReading]
    ) -> CheckResult:
        note = (
            "software-key attestation: a valid signature proves key possession "
            "only, not genuine hardware"
            if reg.attestation is Attestation.SOFTWARE_KEY
            else "hardware-attested key"
        )
        for i, r in enumerate(ordered):
            if r.device_id != reg.device_id:
                return CheckResult(
                    "signature", False, Severity.CRITICAL, f"reading {i}: device_id mismatch"
                )
            if not crypto.verify(reg.public_key_hex, r.signed_payload(), r.signature_hex):
                return CheckResult(
                    "signature", False, Severity.CRITICAL, f"reading {i}: invalid signature"
                )
        return CheckResult("signature", True, Severity.CRITICAL, note)

    def _check_bounds(self, ordered: list[SensorReading]) -> CheckResult:
        c = self.config
        ranges = (
            ("temperature_c", c.temp_min_c, c.temp_max_c),
            ("humidity_pct", c.humidity_min_pct, c.humidity_max_pct),
            ("pressure_hpa", c.pressure_min_hpa, c.pressure_max_hpa),
            ("dew_point_c", c.dew_point_min_c, c.dew_point_max_c),
        )
        for i, r in enumerate(ordered):
            for field, lo, hi in ranges:
                v: float = getattr(r, field)
                if not (lo <= v <= hi):
                    return CheckResult(
                        "bounds",
                        False,
                        Severity.MAJOR,
                        f"reading {i}: {field}={v} outside [{lo}, {hi}]",
                    )
        return CheckResult("bounds", True, Severity.MAJOR, "all values within physical bounds")

    def _check_continuity(self, ordered: list[SensorReading]) -> CheckResult:
        c = self.config
        rates = (
            ("temperature_c", c.max_temp_rate_c_per_s),
            ("pressure_hpa", c.max_pressure_rate_hpa_per_s),
            ("humidity_pct", c.max_humidity_rate_pct_per_s),
        )
        for i in range(1, len(ordered)):
            prev, cur = ordered[i - 1], ordered[i]
            dt = cur.timestamp - prev.timestamp
            if dt <= 0:
                continue  # non-positive spacing is a cadence concern
            for field, max_rate in rates:
                rate = abs(getattr(cur, field) - getattr(prev, field)) / dt
                if rate > max_rate:
                    return CheckResult(
                        "continuity",
                        False,
                        Severity.MAJOR,
                        f"reading {i}: {field} changes {rate:.3f}/s > {max_rate}/s",
                    )
        return CheckResult("continuity", True, Severity.MAJOR, "rate-of-change within limits")

    def _check_cross_variable(self, ordered: list[SensorReading]) -> CheckResult:
        c = self.config
        for i, r in enumerate(ordered):
            # Out-of-range temperatures are rejected by the bounds check; the
            # dew-point relationship is only meaningful within physical range, so
            # skip them here rather than compare against a clamped Magnus value.
            if not (c.temp_min_c <= r.temperature_c <= c.temp_max_c):
                continue
            if r.dew_point_c > r.temperature_c + c.dew_point_slack_c:
                return CheckResult(
                    "cross_variable",
                    False,
                    Severity.MAJOR,
                    f"reading {i}: dew point {r.dew_point_c} exceeds temperature {r.temperature_c}",
                )
            if 0.0 < r.humidity_pct <= 100.0:
                expected = magnus_dew_point(r.temperature_c, r.humidity_pct)
                if abs(expected - r.dew_point_c) > c.dew_point_slack_c:
                    return CheckResult(
                        "cross_variable",
                        False,
                        Severity.MAJOR,
                        f"reading {i}: dew point {r.dew_point_c:.2f} inconsistent with "
                        f"T/RH (expected ~{expected:.2f})",
                    )
        return CheckResult(
            "cross_variable", True, Severity.MAJOR, "temp/humidity/dew-point mutually consistent"
        )

    def _check_cadence(self, ordered: list[SensorReading], ref_now: float) -> CheckResult:
        c = self.config
        for i, r in enumerate(ordered):
            if r.timestamp > ref_now + c.max_clock_skew_s:
                return CheckResult(
                    "cadence", False, Severity.MAJOR, f"reading {i}: timestamp is future-dated"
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
                    f"gap {dt:.1f}s between readings {i - 1},{i} outside [{lo}, {hi}]s",
                )
        return CheckResult("cadence", True, Severity.MAJOR, "timestamps monotonic and well-spaced")

    def _check_replay(
        self,
        ordered: list[SensorReading],
        seen_nonces: frozenset[str],
        seen_reading_keys: frozenset[tuple[str, float]],
    ) -> CheckResult:
        keys_seen: set[tuple[str, float]] = set()
        nonces_seen: set[str] = set()
        for i, r in enumerate(ordered):
            key = (r.device_id, r.timestamp)
            if key in keys_seen or key in seen_reading_keys:
                return CheckResult(
                    "replay",
                    False,
                    Severity.MAJOR,
                    f"reading {i}: duplicates a previously seen (device, timestamp)",
                )
            keys_seen.add(key)
            if r.nonce is not None:
                if r.nonce in nonces_seen or r.nonce in seen_nonces:
                    return CheckResult(
                        "replay", False, Severity.MAJOR, f"reading {i}: reuses nonce {r.nonce!r}"
                    )
                nonces_seen.add(r.nonce)
        return CheckResult("replay", True, Severity.MAJOR, "no duplicate readings or reused nonces")

    def _check_location(
        self, reg: DeviceRegistration, ordered: list[SensorReading]
    ) -> CheckResult:
        tol = self.config.location_tolerance_deg
        for i, r in enumerate(ordered):
            if abs(r.lat - reg.registered_lat) > tol or abs(r.lon - reg.registered_lon) > tol:
                return CheckResult(
                    "location_binding",
                    False,
                    Severity.MAJOR,
                    f"reading {i}: position deviates from registered location > {tol} deg",
                )
        return CheckResult(
            "location_binding", True, Severity.MAJOR, "readings consistent with registered location"
        )

    def _check_statistical(self, ordered: list[SensorReading]) -> CheckResult:
        c = self.config
        if len(ordered) < c.statistical_min_readings:
            return CheckResult(
                "statistical",
                True,
                Severity.MINOR,
                f"batch too short ({len(ordered)}) for statistical check",
            )
        t_sd = statistics.pstdev([r.temperature_c for r in ordered])
        p_sd = statistics.pstdev([r.pressure_hpa for r in ordered])
        if t_sd < c.min_temp_stdev_c and p_sd < c.min_pressure_stdev_hpa:
            return CheckResult(
                "statistical",
                False,
                Severity.MINOR,
                f"readings implausibly constant (temp sd={t_sd:.4f}, pressure sd={p_sd:.4f})",
            )
        return CheckResult("statistical", True, Severity.MINOR, "readings show natural variance")

    # -- aggregation ----------------------------------------------------------

    @staticmethod
    def _decide(results: list[CheckResult]) -> Decision:
        failed = {r.severity for r in results if not r.passed}
        if Severity.CRITICAL in failed or Severity.MAJOR in failed:
            return Decision.REJECT
        if Severity.MINOR in failed:
            return Decision.FLAG
        return Decision.ACCEPT
