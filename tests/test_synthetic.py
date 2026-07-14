"""Shared deterministic primitives used by the contained data generators."""
from __future__ import annotations

import math

import pytest

from depin_popw.synthetic import (
    SENSOR_TEMP_QUANTUM_C,
    deterministic_noise,
    quantize_temperature_c,
)


@pytest.mark.parametrize("seed", range(5))
def test_noise_within_unit_range(seed: int) -> None:
    for i in range(50):
        v = deterministic_noise(seed, i)
        assert math.isfinite(v)
        assert -1.0 <= v <= 1.0


def test_noise_is_deterministic() -> None:
    assert deterministic_noise(3, 7) == deterministic_noise(3, 7)


def test_noise_series_differ_across_seeds() -> None:
    a = [deterministic_noise(1, i) for i in range(30)]
    b = [deterministic_noise(2, i) for i in range(30)]
    assert a != b


def test_quantize_snaps_to_grid() -> None:
    assert quantize_temperature_c(20.04) == pytest.approx(20.0)
    assert quantize_temperature_c(20.06) == pytest.approx(20.1)
    assert quantize_temperature_c(-3.34) == pytest.approx(-3.3)


def test_quantize_is_idempotent() -> None:
    once = quantize_temperature_c(19.937)
    assert quantize_temperature_c(once) == pytest.approx(once)


def test_quantum_constant_is_a_tenth() -> None:
    assert SENSOR_TEMP_QUANTUM_C == pytest.approx(0.1)
