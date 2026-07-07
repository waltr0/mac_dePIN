"""Regression tests for the Stage 7 adversarial QA pass.

Each test pins a defect the QA pass found: a security component crashing on
hostile or degenerate input. A verifier or detector must reject or abstain, never
raise, on attacker-controlled data. See QA_REPORT.md.
"""
from __future__ import annotations

import math
from dataclasses import replace

import pytest

from depin_popw import crypto
from depin_popw.containment import ContainmentError, guard_target
from depin_popw.coverage import free_space_path_loss_db
from depin_popw.detectors import DetectorConfig, DeviceSeries, StatisticalCorpusDetector
from depin_popw.economics import EconomicParams, Strategy, evaluate
from depin_popw.proofs import Attestation, DeviceRegistration, SensorReading
from depin_popw.sensing import EnvironmentalSensingVerifier, magnus_dew_point
from depin_popw.verdict import Decision


def test_sensing_verifier_survives_magnus_singularity_temperature() -> None:
    # BUG-1: temp = -243.04 C (Magnus pole) with valid humidity crashed verify().
    priv, pub = crypto.generate_keypair()
    reg = DeviceRegistration("d", pub, 47.0, -122.0, Attestation.SOFTWARE_KEY)
    base = SensorReading("d", 0.0, 47.0, -122.0, -243.04, 55.0, 1013.0, -250.0, "", None)
    reading = replace(base, signature_hex=crypto.sign(priv, base.signed_payload()))
    verdict = EnvironmentalSensingVerifier().verify(reg, [reading], now=1.0)
    assert verdict.decision is Decision.REJECT  # rejected cleanly, no crash
    assert not verdict.check("bounds").passed


@pytest.mark.parametrize("temp", [-243.04, -1e12, 1e12, -100.0, 100.0])
def test_magnus_dew_point_is_total(temp: float) -> None:
    # BUG-2: magnus_dew_point must return a finite number for any temperature.
    assert math.isfinite(magnus_dew_point(temp, 55.0))
    assert math.isfinite(magnus_dew_point(temp, 100.0))
    assert math.isfinite(magnus_dew_point(temp, 0.0))


@pytest.mark.parametrize("distance", [0.0, -5.0, 1e-12])
def test_fspl_is_total_on_nonpositive_distance(distance: float) -> None:
    # BUG-3: free_space_path_loss_db crashed on distance <= 0.
    assert math.isfinite(free_space_path_loss_db(distance, 915.0))


def test_detector_abstains_on_empty_fleet_with_pathological_config() -> None:
    # BUG-4: min_devices=0 on an empty fleet divided by zero.
    report = StatisticalCorpusDetector(DetectorConfig(min_devices=0)).analyze([])
    assert report.flagged is False


def test_economics_survives_zero_proofs_per_day() -> None:
    # BUG-5: proofs_per_day=0 divided by zero.
    profile = evaluate(
        Strategy("x", 1, False, False, False), EconomicParams(proofs_per_day=0)
    )
    assert math.isfinite(profile.reward)


def test_detector_survives_non_finite_values() -> None:
    # BUG-6: NaN / inf in a series crashed statistics.pstdev.
    fleet = [
        DeviceSeries(
            f"d{k}",
            tuple(float(i) for i in range(6)),
            tuple(
                (float("nan") if (k == 0 and i == 0) else float("inf") if (k == 1 and i == 3)
                 else 20.0 + 0.1 * i)
                for i in range(6)
            ),
        )
        for k in range(6)
    ]
    report = StatisticalCorpusDetector().analyze(fleet)  # must not raise
    assert report is not None


def test_guard_target_refuses_none() -> None:
    # Confirmed-correct behaviour: default-deny includes a None target.
    with pytest.raises(ContainmentError):
        guard_target(None)  # type: ignore[arg-type]
