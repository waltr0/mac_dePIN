"""Countermeasures that close the cells where per-proof/corpus defence fails.

The Stage 4 measurement leaves four cells open: a physics-aware single sensing
proof, a diversity-modelling sensing fleet, a dispersed coverage Sybil, and a
plausible location track. What they have in common is that nothing in the proof
is anchored to something the forger does not control. Every defence here adds
such an anchor:

* ``external_reference_*`` -- the reported value must agree with an independent
  ground-truth field (a stand-in for reanalysis / a trusted sensor network).
* ``require_attestation`` -- the signing key must be hardware-attested, removing
  the software-key premise the whole study rests on.
* ``independent_witness_attestation`` -- coverage witnesses must be
  independently attested, so self-witnessing collapses.
* ``copresence_witnessing`` -- a trajectory must be corroborated by independent
  infrastructure that observed the device, since position has no internal
  physical constraint.

Each anchor has a real cost, reported alongside it: external references
false-flag genuine microclimates, attestation kills permissionless
participation, quorum defences fail in sparse areas, and co-presence needs
witnessing infrastructure. None of these is free, which is the point -- security
here is bought with cost, not asserted from physicality. Every defence is also
evadable by a forger who pays that cost (obtains the real field, attested
hardware, or physical presence); the contribution is quantifying the shift, not
claiming an unbreakable check.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from .coverage import WitnessReport
from .location import GpsFix
from .proofs import Attestation, DeviceRegistration, SensorReading

__all__ = [
    "DefenseOutcome",
    "ReferenceField",
    "SyntheticReferenceField",
    "CoPresenceWitness",
    "external_reference_sensing",
    "fleet_reference_sensing",
    "require_attestation",
    "independent_witness_attestation",
    "copresence_witnessing",
]


@dataclass(frozen=True)
class DefenseOutcome:
    """Whether a defence catches (rejects/flags) the proof it was given."""

    name: str
    catches: bool
    detail: str


class ReferenceField(Protocol):
    """An independent ground-truth field the forger does not control."""

    def temperature_c(self, lat: float, lon: float, t: float) -> float: ...


class SyntheticReferenceField:
    """Deterministic synthetic ground truth (stand-in for reanalysis data).

    Genuine devices report values drawn from this field plus sensor noise; a
    forger who invents its own trend deviates from it. A forger *with* access to
    the real field evades this defence -- at the cost of needing the real data.
    """

    def temperature_c(self, lat: float, lon: float, t: float) -> float:
        return (
            12.0
            + 3.0 * math.sin(t / 150.0)
            + 0.8 * math.sin(lat * 7.0)
            + 0.6 * math.cos(lon * 7.0)
        )


@dataclass(frozen=True)
class CoPresenceWitness:
    """A record that an independent node observed a device at a time."""

    timestamp: float
    attested: bool


def _deviation(r: SensorReading, field: ReferenceField) -> Decimal:
    """Compare decimal observations without a binary rounding error at a tie."""
    actual = r.temperature_c
    reference = field.temperature_c(r.lat, r.lon, r.timestamp)
    if not math.isfinite(actual) or not math.isfinite(reference):
        return Decimal("Infinity")
    return abs(Decimal(str(actual)) - Decimal(str(reference)))


def external_reference_sensing(
    reg: DeviceRegistration,
    readings: Sequence[SensorReading],
    field: ReferenceField,
    *,
    tolerance_c: float = 3.0,
) -> DefenseOutcome:
    """Catch a reading that disagrees with the ground-truth field."""
    if not readings:
        return DefenseOutcome("external_reference", True, "no readings to corroborate")
    devs = [_deviation(r, field) for r in readings]
    mean_dev = sum(devs, Decimal(0)) / len(devs)
    catches = mean_dev > Decimal(str(tolerance_c))
    return DefenseOutcome(
        "external_reference",
        catches,
        f"mean deviation from reference {mean_dev:.1f} C (tolerance {tolerance_c} C)",
    )


def fleet_reference_sensing(
    fleet: Sequence[tuple[DeviceRegistration, Sequence[SensorReading]]],
    field: ReferenceField,
    *,
    tolerance_c: float = 3.0,
) -> DefenseOutcome:
    """Catch a fleet whose aggregate signal disagrees with the ground-truth field."""
    devs = [_deviation(r, field) for _, readings in fleet for r in readings]
    if not devs:
        return DefenseOutcome("fleet_reference", True, "no readings to corroborate")
    mean_dev = sum(devs, Decimal(0)) / len(devs)
    catches = mean_dev > Decimal(str(tolerance_c))
    return DefenseOutcome(
        "fleet_reference",
        catches,
        f"fleet mean deviation from reference {mean_dev:.1f} C (tolerance {tolerance_c} C)",
    )


def require_attestation(attestation: Attestation) -> DefenseOutcome:
    """Catch anything not signed by a hardware-attested key."""
    catches = attestation is not Attestation.HARDWARE_ATTESTED
    return DefenseOutcome(
        "attestation",
        catches,
        "software key rejected" if catches else "hardware-attested",
    )


def independent_witness_attestation(
    witnesses: Sequence[tuple[DeviceRegistration, WitnessReport]],
    *,
    min_independent: int = 3,
) -> DefenseOutcome:
    """Catch coverage proofs lacking enough independently attested witnesses.

    Hardware attestation is the proxy for independence: a self-witnessing Sybil
    holds only software keys and cannot reach the quorum. (A well-funded attacker
    that attests many devices would still pass -- attestation bounds cost, it does
    not prove independence.)
    """
    attested = sum(
        1 for wreg, _ in witnesses if wreg.attestation is Attestation.HARDWARE_ATTESTED
    )
    catches = attested < min_independent
    return DefenseOutcome(
        "independent_witness_attestation",
        catches,
        f"{attested} attested independent witnesses (need {min_independent})",
    )


def copresence_witnessing(
    track: Sequence[GpsFix],
    witnesses: Sequence[CoPresenceWitness],
    *,
    min_corroborations: int = 3,
) -> DefenseOutcome:
    """Catch a trajectory not corroborated by independent co-presence witnesses."""
    _ = track  # the track is what is being corroborated; witnesses carry the evidence
    valid = sum(1 for w in witnesses if w.attested)
    catches = valid < min_corroborations
    return DefenseOutcome(
        "copresence_witnessing",
        catches,
        f"{valid} attested co-presence witnesses (need {min_corroborations})",
    )
