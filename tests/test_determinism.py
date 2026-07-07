"""Determinism guarantees.

A recurring bug class in prior projects was non-deterministic output from
incidental ordering. The verifier sorts its input and produces frozen results,
so the same proof must yield an identical verdict regardless of input order and
across repeated runs.
"""
from __future__ import annotations

from depin_popw.proofs import DeviceRegistration, SensorReading
from depin_popw.sensing import EnvironmentalSensingVerifier


def test_repeated_runs_identical(
    registration: DeviceRegistration, genuine_batch: list[SensorReading], now: float
) -> None:
    v = EnvironmentalSensingVerifier()
    first = v.verify(registration, genuine_batch, now=now)
    second = v.verify(registration, genuine_batch, now=now)
    assert first == second


def test_input_order_does_not_matter(
    registration: DeviceRegistration, genuine_batch: list[SensorReading], now: float
) -> None:
    v = EnvironmentalSensingVerifier()
    forward = v.verify(registration, genuine_batch, now=now)
    reversed_verdict = v.verify(registration, list(reversed(genuine_batch)), now=now)
    assert forward == reversed_verdict
