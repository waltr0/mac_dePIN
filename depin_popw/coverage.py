"""Reference verifier for wireless-coverage (Proof-of-Coverage) DePIN proofs.

Models, from Helium's public Proof-of-Coverage specification, the checks a
coverage network runs on a beacon and its witnesses. It is the *defender* and a
target for later forgery modules; it forges nothing.

Thresholds are pinned to primary sources so the target is faithful, not a
strawman:

* Max witness distance 100 km -- Helium HIP-58 ("PoC Distance Limit", Approved).
* Min inter-hotspot spacing ~300 m and N=4 witnesses -- Helium HIP-15.
* Received signal must obey free-space path loss; an RSSI too strong for the
  distance means a hotspot is closer than its asserted location -- Helium HIP-66
  and helium/miner RF-acceptance work (issue #618).
* SNR-vs-distance ceiling curve  snr = 16.204*e^(-0.086*d) - 2  (d in km) --
  Helium HIP-66. LoRa demodulation floor ~ -20 dB.

Each check maps to the forgery class it resists: signature -> Class E; RSSI/SNR
physics -> Classes A/B (fabricated or relayed witness signals); distance and
witness placement -> Classes C/D (clustering, false location); timing/replay ->
Class B.
"""
from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass

from . import crypto
from .geo import haversine_km
from .proofs import Attestation, DeviceRegistration
from .verdict import CheckResult, Decision, Severity, Verdict

__all__ = [
    "BeaconReport",
    "WitnessReport",
    "CoverageConfig",
    "ProofOfCoverageVerifier",
    "free_space_path_loss_db",
    "helium_snr_ceiling_db",
]


def free_space_path_loss_db(distance_km: float, frequency_mhz: float) -> float:
    """Free-space path loss in dB (Friis), for distance in km and frequency in MHz.

    Distance and frequency are expected positive; both are floored to a tiny
    positive value so the function stays total (the log is otherwise undefined at
    zero). Callers that need physical results guard the distance separately.
    """
    d = max(distance_km, 1e-9)
    f = max(frequency_mhz, 1e-9)
    return 20.0 * math.log10(d) + 20.0 * math.log10(f) + 32.44


def helium_snr_ceiling_db(distance_km: float) -> float:
    """Suspicious-SNR ceiling as a function of distance (Helium HIP-66)."""
    return 16.204 * math.exp(-0.086 * distance_km) - 2.0


@dataclass(frozen=True)
class BeaconReport:
    """A beaconing hotspot's transmit claim."""

    beacon_id: str  # unique per beacon; doubles as the challenge nonce
    transmitter_id: str
    tx_power_dbm: float
    frequency_mhz: float  # 915 (US915) / 868 (EU868)
    timestamp: float
    signature_hex: str

    def signed_payload(self) -> bytes:
        import json

        payload = {
            "beacon_id": self.beacon_id,
            "transmitter_id": self.transmitter_id,
            "tx_power_dbm": self.tx_power_dbm,
            "frequency_mhz": self.frequency_mhz,
            "timestamp": self.timestamp,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class WitnessReport:
    """A witness hotspot's observation of a beacon."""

    beacon_id: str  # references the beacon it heard
    witness_id: str
    rssi_dbm: float
    snr_db: float
    timestamp: float
    signature_hex: str

    def signed_payload(self) -> bytes:
        import json

        payload = {
            "beacon_id": self.beacon_id,
            "witness_id": self.witness_id,
            "rssi_dbm": self.rssi_dbm,
            "snr_db": self.snr_db,
            "timestamp": self.timestamp,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class CoverageConfig:
    """Coverage-verifier thresholds. Grounded in Helium HIPs; tunable."""

    # distances: HIP-15 (min ~300 m), HIP-58 (max 100 km)
    min_witness_distance_m: float = 300.0
    max_witness_distance_km: float = 100.0
    min_inter_witness_km: float = 0.3  # tighter-than-this cluster is suspicious (Class C)
    # RF link budget
    combined_antenna_gain_db: float = 6.0  # tx+rx; declared gains (miner #618)
    rssi_hardware_min_dbm: float = -142.0
    rssi_hardware_max_dbm: float = -20.0
    rssi_fspl_tolerance_db: float = 6.0  # slack above the free-space prediction
    # SNR: HIP-66 ceiling curve + LoRa demod floor
    snr_floor_db: float = -20.0
    snr_ceiling_tolerance_db: float = 3.0
    # witnesses: HIP-15 N=4
    min_witnesses: int = 4
    max_invalid_witness_fraction: float = 0.0  # strict reference; raise to model leniency
    # timing
    max_witness_delay_s: float = 10.0
    max_clock_skew_s: float = 120.0


@dataclass(frozen=True)
class _WitnessAnalysis:
    index: int
    witness_id: str
    distance_km: float
    distance_ok: bool
    fspl_ok: bool
    snr_ok: bool
    timing_ok: bool

    @property
    def valid(self) -> bool:
        return self.distance_ok and self.fspl_ok and self.snr_ok and self.timing_ok


class ProofOfCoverageVerifier:
    """Verify a beacon and its witnesses against hotspot registrations."""

    category = "wireless_coverage"

    def __init__(self, config: CoverageConfig | None = None) -> None:
        self.config = config or CoverageConfig()

    def verify(
        self,
        transmitter: DeviceRegistration,
        beacon: BeaconReport,
        witnesses: Sequence[tuple[DeviceRegistration, WitnessReport]],
        *,
        now: float | None = None,
        seen_beacon_ids: frozenset[str] = frozenset(),
    ) -> Verdict:
        """Return a :class:`Verdict` for one beacon and its witness reports."""
        ref_now = now if now is not None else time.time()
        ordered = sorted(witnesses, key=lambda w: w[1].witness_id)
        analyses = [
            self._analyze(i, transmitter, beacon, wreg, wrep, ref_now)
            for i, (wreg, wrep) in enumerate(ordered)
        ]
        results: list[CheckResult] = [
            self._check_signature(transmitter, beacon, ordered),
            self._check_distance(analyses),
            self._check_rssi_fspl(analyses),
            self._check_snr(analyses),
            self._check_timing(analyses),
            self._check_witness_count(analyses),
            self._check_replay(beacon, ordered, seen_beacon_ids),
            self._check_placement(transmitter, ordered),
        ]
        return Verdict(self._decide(results), tuple(results))

    # -- per-witness analysis -------------------------------------------------

    def _analyze(
        self,
        index: int,
        tx: DeviceRegistration,
        beacon: BeaconReport,
        wreg: DeviceRegistration,
        wrep: WitnessReport,
        ref_now: float,
    ) -> _WitnessAnalysis:
        c = self.config
        d = haversine_km(
            tx.registered_lat, tx.registered_lon, wreg.registered_lat, wreg.registered_lon
        )
        distance_ok = (c.min_witness_distance_m / 1000.0) <= d <= c.max_witness_distance_km

        if d >= 1e-3:
            expected_max = (
                beacon.tx_power_dbm
                + c.combined_antenna_gain_db
                - free_space_path_loss_db(d, beacon.frequency_mhz)
            )
            fspl_ok = (
                c.rssi_hardware_min_dbm <= wrep.rssi_dbm <= c.rssi_hardware_max_dbm
                and wrep.rssi_dbm <= expected_max + c.rssi_fspl_tolerance_db
            )
        else:
            fspl_ok = False  # co-located with transmitter: not a real observation

        snr_ok = (
            wrep.snr_db >= c.snr_floor_db
            and wrep.snr_db <= helium_snr_ceiling_db(d) + c.snr_ceiling_tolerance_db
        )
        timing_ok = (
            abs(wrep.timestamp - beacon.timestamp) <= c.max_witness_delay_s
            and wrep.timestamp <= ref_now + c.max_clock_skew_s
        )
        return _WitnessAnalysis(index, wrep.witness_id, d, distance_ok, fspl_ok, snr_ok, timing_ok)

    def _fraction_exceeds(self, flags: list[bool]) -> bool:
        """True if the fraction of failing witnesses exceeds the configured tolerance."""
        if not flags:
            return True
        fails = sum(1 for ok in flags if not ok)
        return (fails / len(flags)) > self.config.max_invalid_witness_fraction

    # -- check families -------------------------------------------------------

    def _check_signature(
        self,
        tx: DeviceRegistration,
        beacon: BeaconReport,
        ordered: list[tuple[DeviceRegistration, WitnessReport]],
    ) -> CheckResult:
        note = (
            "software-key attestation proves key possession only"
            if tx.attestation is Attestation.SOFTWARE_KEY
            else "hardware-attested transmitter"
        )
        if beacon.transmitter_id != tx.device_id:
            return CheckResult("signature", False, Severity.CRITICAL, "beacon transmitter mismatch")
        if not crypto.verify(tx.public_key_hex, beacon.signed_payload(), beacon.signature_hex):
            return CheckResult("signature", False, Severity.CRITICAL, "invalid beacon signature")
        for wreg, wrep in ordered:
            if wrep.witness_id != wreg.device_id:
                return CheckResult(
                    "signature", False, Severity.CRITICAL, f"witness {wrep.witness_id}: id mismatch"
                )
            if wrep.beacon_id != beacon.beacon_id:
                return CheckResult(
                    "signature",
                    False,
                    Severity.CRITICAL,
                    f"witness {wrep.witness_id}: references a different beacon",
                )
            if not crypto.verify(wreg.public_key_hex, wrep.signed_payload(), wrep.signature_hex):
                return CheckResult(
                    "signature",
                    False,
                    Severity.CRITICAL,
                    f"witness {wrep.witness_id}: invalid signature",
                )
        return CheckResult("signature", True, Severity.CRITICAL, note)

    def _check_distance(self, analyses: list[_WitnessAnalysis]) -> CheckResult:
        if self._fraction_exceeds([a.distance_ok for a in analyses]):
            bad = next((a for a in analyses if not a.distance_ok), None)
            detail = (
                f"witness {bad.witness_id} at {bad.distance_km:.1f} km violates "
                f"[{self.config.min_witness_distance_m / 1000:.2f}, "
                f"{self.config.max_witness_distance_km:.0f}] km"
                if bad
                else "no witnesses"
            )
            return CheckResult("distance_bounds", False, Severity.MAJOR, detail)
        return CheckResult(
            "distance_bounds", True, Severity.MAJOR, "witness distances within limits"
        )

    def _check_rssi_fspl(self, analyses: list[_WitnessAnalysis]) -> CheckResult:
        if self._fraction_exceeds([a.fspl_ok for a in analyses]):
            bad = next((a for a in analyses if not a.fspl_ok), None)
            detail = (
                f"witness {bad.witness_id}: RSSI too strong for {bad.distance_km:.1f} km "
                f"(closer than asserted, or fabricated)"
                if bad
                else "no witnesses"
            )
            return CheckResult("rssi_fspl", False, Severity.MAJOR, detail)
        return CheckResult(
            "rssi_fspl", True, Severity.MAJOR, "received signal consistent with free-space loss"
        )

    def _check_snr(self, analyses: list[_WitnessAnalysis]) -> CheckResult:
        if self._fraction_exceeds([a.snr_ok for a in analyses]):
            bad = next((a for a in analyses if not a.snr_ok), None)
            detail = (
                f"witness {bad.witness_id}: SNR implausible for {bad.distance_km:.1f} km"
                if bad
                else "no witnesses"
            )
            return CheckResult("snr_distance", False, Severity.MAJOR, detail)
        return CheckResult("snr_distance", True, Severity.MAJOR, "SNR within the distance ceiling")

    def _check_timing(self, analyses: list[_WitnessAnalysis]) -> CheckResult:
        if self._fraction_exceeds([a.timing_ok for a in analyses]):
            bad = next((a for a in analyses if not a.timing_ok), None)
            detail = (
                f"witness {bad.witness_id}: observation not contemporaneous with the beacon"
                if bad
                else "no witnesses"
            )
            return CheckResult("timing", False, Severity.MAJOR, detail)
        return CheckResult(
            "timing", True, Severity.MAJOR, "witnesses observed the beacon in-window"
        )

    def _check_witness_count(self, analyses: list[_WitnessAnalysis]) -> CheckResult:
        valid = sum(1 for a in analyses if a.valid)
        if valid < self.config.min_witnesses:
            return CheckResult(
                "witness_count",
                False,
                Severity.MAJOR,
                f"only {valid} valid witnesses; {self.config.min_witnesses} required",
            )
        return CheckResult(
            "witness_count", True, Severity.MAJOR, f"{valid} valid independent witnesses"
        )

    def _check_replay(
        self,
        beacon: BeaconReport,
        ordered: list[tuple[DeviceRegistration, WitnessReport]],
        seen_beacon_ids: frozenset[str],
    ) -> CheckResult:
        if beacon.beacon_id in seen_beacon_ids:
            return CheckResult(
                "replay", False, Severity.MAJOR, f"beacon id {beacon.beacon_id!r} already seen"
            )
        pairs_seen: set[tuple[str, str]] = set()
        for _, wrep in ordered:
            key = (wrep.witness_id, wrep.beacon_id)
            if key in pairs_seen:
                return CheckResult(
                    "replay",
                    False,
                    Severity.MAJOR,
                    f"witness {wrep.witness_id} reported this beacon more than once",
                )
            pairs_seen.add(key)
        return CheckResult("replay", True, Severity.MAJOR, "beacon and witness reports are fresh")

    def _check_placement(
        self,
        tx: DeviceRegistration,
        ordered: list[tuple[DeviceRegistration, WitnessReport]],
    ) -> CheckResult:
        c = self.config
        regs = [wreg for wreg, _ in ordered]
        # too close to the transmitter
        for wreg in regs:
            d = haversine_km(
                tx.registered_lat, tx.registered_lon, wreg.registered_lat, wreg.registered_lon
            )
            if d < c.min_witness_distance_m / 1000.0:
                return CheckResult(
                    "witness_placement",
                    False,
                    Severity.MINOR,
                    f"witness {wreg.device_id} is within {c.min_witness_distance_m:.0f} m of the "
                    f"transmitter (excluded / clustering)",
                )
        # witnesses clustered tightly together
        if len(regs) >= 2:
            max_pair = 0.0
            for i in range(len(regs)):
                for j in range(i + 1, len(regs)):
                    max_pair = max(
                        max_pair,
                        haversine_km(
                            regs[i].registered_lat,
                            regs[i].registered_lon,
                            regs[j].registered_lat,
                            regs[j].registered_lon,
                        ),
                    )
            if max_pair < c.min_inter_witness_km:
                return CheckResult(
                    "witness_placement",
                    False,
                    Severity.MINOR,
                    f"all witnesses lie within {max_pair * 1000:.0f} m of each other "
                    f"(possible Sybil cluster)",
                )
        return CheckResult(
            "witness_placement", True, Severity.MINOR, "witnesses are well distributed"
        )

    @staticmethod
    def _decide(results: list[CheckResult]) -> Decision:
        failed = {r.severity for r in results if not r.passed}
        if Severity.CRITICAL in failed or Severity.MAJOR in failed:
            return Decision.REJECT
        if Severity.MINOR in failed:
            return Decision.FLAG
        return Decision.ACCEPT
