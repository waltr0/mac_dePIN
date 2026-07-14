"""Shared deterministic primitives for the contained data generators.

Both :mod:`depin_popw.models` (the contained adversary generators) and
:mod:`depin_popw.baselines` (the genuine reference deployments) synthesize proof
data for the measurement harness. They model the *same* deployment -- one
location, one radio configuration -- and draw from the *same* seeded pseudo-noise
so that "genuine" and "forged" populations are directly comparable. Centralising
the shared constants and the noise generator here removes the duplication that
previously lived in both modules and guarantees the two stay in lockstep.

Everything is deterministic: no wall-clock and no ``random`` module, so every
number the harness reports regenerates bit-for-bit on any machine.
"""
from __future__ import annotations

__all__ = [
    "LAT",
    "LON",
    "PERIOD_S",
    "TX_POWER_DBM",
    "FREQ_MHZ",
    "ANT_GAIN_DB",
    "SENSOR_TEMP_QUANTUM_C",
    "deterministic_noise",
    "quantize_temperature_c",
]

# Shared deployment facts (a plausible mid-latitude site) and radio configuration.
LAT: float = 47.6062
LON: float = -122.3321
PERIOD_S: float = 60.0
TX_POWER_DBM: float = 27.0
FREQ_MHZ: float = 915.0  # US915
ANT_GAIN_DB: float = 6.0

# Reporting quantum of a modelled temperature sensor (0.1 C). Genuine and forged
# generators snap to this grid; the quantization corpus detector expects it.
SENSOR_TEMP_QUANTUM_C: float = 0.1


def deterministic_noise(seed: int, i: int) -> float:
    """Deterministic pseudo-noise in ``[-1, 1]``, independent across seeds.

    A small integer hash keyed on ``(seed, i)`` stands in for per-device sensor
    noise. Different seeds produce uncorrelated series; the same ``(seed, i)``
    always produces the same value, so the harness output is reproducible.
    """
    h = ((seed + 1) * 2654435761 + (i + 1) * 40503 + 12345) & 0xFFFFFFFF
    return (h % 100000) / 100000.0 * 2.0 - 1.0


def quantize_temperature_c(value: float) -> float:
    """Snap a temperature to the sensor's reporting quantum (:data:`SENSOR_TEMP_QUANTUM_C`)."""
    return round(value / SENSOR_TEMP_QUANTUM_C) * SENSOR_TEMP_QUANTUM_C
