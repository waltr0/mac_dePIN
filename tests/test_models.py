"""Tests for the contained adversary models and the measurement harness.

These assert the measured story: cheap forgeries are caught by the cheap checks,
physics-aware single proofs pass per-proof verification (which is therefore
insufficient), naive fleets are caught by population statistics, and the
containment guard refuses any non-local target.
"""
from __future__ import annotations

import pytest

from depin_popw import models
from depin_popw.containment import ContainmentError, TestnetTarget
from depin_popw.coverage import ProofOfCoverageVerifier
from depin_popw.detectors import StatisticalCorpusDetector, sensing_temperature_series
from depin_popw.harness import run_battery
from depin_popw.location import ProofOfLocationVerifier
from depin_popw.sensing import EnvironmentalSensingVerifier
from depin_popw.verdict import Decision


def _now(readings) -> float:
    return max(r.timestamp for r in readings) + 1.0


def test_naive_sensing_caught_by_cross_variable() -> None:
    reg, batch = models.naive_sensing()
    verdict = EnvironmentalSensingVerifier().verify(reg, batch, now=_now(batch))
    assert verdict.decision is Decision.REJECT
    assert not verdict.check("cross_variable").passed


def test_physics_aware_sensing_accepted() -> None:
    reg, batch = models.physics_aware_sensing()
    verdict = EnvironmentalSensingVerifier().verify(reg, batch, now=_now(batch))
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_cloned_fleet_passes_per_proof_but_flagged_by_corpus() -> None:
    fleet = models.cloned_sensing_fleet()
    verifier = EnvironmentalSensingVerifier()
    assert all(verifier.verify(r, b, now=_now(b)).decision is Decision.ACCEPT for r, b in fleet)
    report = StatisticalCorpusDetector().analyze(sensing_temperature_series(fleet))
    assert report.flagged is True


def test_diverse_fleet_passes_per_proof_and_evades_corpus() -> None:
    fleet = models.diverse_sensing_fleet()
    verifier = EnvironmentalSensingVerifier()
    assert all(verifier.verify(r, b, now=_now(b)).decision is Decision.ACCEPT for r, b in fleet)
    report = StatisticalCorpusDetector().analyze(sensing_temperature_series(fleet))
    assert report.flagged is False  # honest measurement: a limit of corpus detection


def test_naive_coverage_caught_by_path_loss() -> None:
    tx, beacon, wits = models.naive_coverage()
    now_c = max([beacon.timestamp, *[w.timestamp for _, w in wits]]) + 1.0
    verdict = ProofOfCoverageVerifier().verify(tx, beacon, wits, now=now_c)
    assert verdict.decision is Decision.REJECT
    assert not verdict.check("rssi_fspl").passed


def test_colocated_sybil_flagged_by_placement() -> None:
    tx, beacon, wits = models.physics_aware_coverage(dispersed=False)
    now_c = max([beacon.timestamp, *[w.timestamp for _, w in wits]]) + 1.0
    verdict = ProofOfCoverageVerifier().verify(tx, beacon, wits, now=now_c)
    assert verdict.decision is Decision.FLAG
    assert not verdict.check("witness_placement").passed


def test_dispersed_sybil_accepted() -> None:
    tx, beacon, wits = models.physics_aware_coverage(dispersed=True)
    now_c = max([beacon.timestamp, *[w.timestamp for _, w in wits]]) + 1.0
    verdict = ProofOfCoverageVerifier().verify(tx, beacon, wits, now=now_c)
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_naive_location_caught_by_speed() -> None:
    reg, fixes = models.naive_location()
    verdict = ProofOfLocationVerifier().verify(reg, fixes, now=_now(fixes))
    assert verdict.decision is Decision.REJECT
    assert not verdict.check("speed_plausibility").passed


def test_physics_aware_location_accepted() -> None:
    reg, fixes = models.physics_aware_location()
    verdict = ProofOfLocationVerifier().verify(reg, fixes, now=_now(fixes))
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_containment_refuses_mainnet_target() -> None:
    live = TestnetTarget("live", "https://api.mainnet.example/submit")
    with pytest.raises(ContainmentError):
        models.naive_sensing(target=live)
    with pytest.raises(ContainmentError):
        models.physics_aware_coverage(target=live)


def test_battery_is_deterministic() -> None:
    # Signing keys are random, but outcomes depend only on proof structure.
    assert run_battery() == run_battery()
