"""Data models for the proofs a DePIN device submits.

Stage 1 covers environmental sensing. A device is described by a
:class:`DeviceRegistration` (its public key, fixed location, and attestation
strength) and submits a sequence of signed :class:`SensorReading` objects. The
canonical ``signed_payload`` is what gets signed and re-verified -- it must be
byte-stable, so it uses sorted keys and compact separators and excludes the
signature field itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .serialization import canonical_json

__all__ = ["Attestation", "DeviceRegistration", "SensorReading"]


class Attestation(Enum):
    """Where a device's signing key lives -- how much a valid signature proves."""

    SOFTWARE_KEY = "software_key"  # key held in software; identity is forgeable
    HARDWARE_ATTESTED = "hardware"  # key bound to a secure element / TEE


@dataclass(frozen=True, slots=True)
class DeviceRegistration:
    """A device's on-network identity and fixed deployment facts."""

    device_id: str
    public_key_hex: str
    registered_lat: float
    registered_lon: float
    attestation: Attestation


@dataclass(frozen=True, slots=True)
class SensorReading:
    """A single signed environmental reading submitted by a device."""

    device_id: str
    timestamp: float  # unix seconds
    lat: float
    lon: float
    temperature_c: float
    humidity_pct: float
    pressure_hpa: float
    dew_point_c: float
    signature_hex: str
    nonce: str | None = None

    def signed_payload(self) -> bytes:
        """Canonical, byte-stable serialization of the signed fields.

        Excludes ``signature_hex``. Sorted keys + compact separators guarantee the
        same bytes are produced for signing and for verification.
        """
        return canonical_json(
            {
                "device_id": self.device_id,
                "timestamp": self.timestamp,
                "lat": self.lat,
                "lon": self.lon,
                "temperature_c": self.temperature_c,
                "humidity_pct": self.humidity_pct,
                "pressure_hpa": self.pressure_hpa,
                "dew_point_c": self.dew_point_c,
                "nonce": self.nonce,
            }
        )
