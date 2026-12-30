"""Tests for the countermeasures, the genuine baselines, and the defence matrix.

Two things must hold for the matrix to mean anything: each defence must catch the
adversary that currently evades the base defence, and it must *not* reject the
genuine baseline. The baselines are also checked against the base verifiers so
"no false positive" is a statement about genuine, valid proofs.
"""
from __future__ import annotations

from dataclasses import replace

from depin_popw import baselines, models
from depin_popw.coverage import ProofOfCoverageVerifier
from depin_popw.defenses import (
    copresence_witnessing,
    external_reference_sensing,
    fleet_reference_sensing,
    independent_witness_attestation,
    require_attestation,
)
from depin_popw.detectors import StatisticalCorpusDetector, sensing_temperature_series
from depin_popw.harness import run_defense_matrix
from depin_popw.location import ProofOfLocationVerifier
from depin_popw.sensing import EnvironmentalSensingVerifier
from depin_popw.verdict import Decision

_FIELD = baselines.reference_field()


def _now(items, ts=lambda x: x.timestamp) -> float:
    return max(ts(i) for i in items) + 1.0


# --- individual defences ---------------------------------------------------


def test_external_reference_catches_forger_passes_genuine() -> None:
    a_reg, a_batch = models.physics_aware_sensing()
    g_reg, g_batch = baselines.genuine_sensing()
    assert external_reference_sensing(a_reg, a_batch, _FIELD).catches is True
    assert external_reference_sensing(g_reg, g_batch, _FIELD).catches is False


def test_station_decimal_boundary() -> None:
    # Six paired temperatures from MPI-BGC Jena on 2025-10-18 (CC BY 4.0).
    roof = [10.01, 9.76, 9.69, 9.47, 9.29, 9.28]
    river = [13.14, 12.71, 12.80, 12.68, 12.18, 11.99]

    class Station:
        def temperature_c(self, lat: float, lon: float, t: float) -> float:
            return river[int(t)]

    reg, samples = baselines.genuine_sensing()
    block = [replace(samples[0], temperature_c=v, timestamp=float(i)) for i, v in enumerate(roof)]
    cases = [(10.02, False), (10.01, False), (10.00, True), (float("nan"), True)]
    for temperature, expected in cases:
        block[0] = replace(block[0], temperature_c=temperature)
        assert external_reference_sensing(reg, block, Station()).catches is expected
        assert fleet_reference_sensing([(reg, block)], Station()).catches is expected


def test_fleet_reference_catches_forger_passes_genuine() -> None:
    assert fleet_reference_sensing(models.diverse_sensing_fleet(), _FIELD).catches is True
    assert fleet_reference_sensing(baselines.genuine_sensing_fleet(), _FIELD).catches is False


def test_attestation_catches_software_passes_hardware() -> None:
    a_reg, _ = models.physics_aware_sensing()
    g_reg, _ = baselines.genuine_sensing()
    assert require_attestation(a_reg.attestation).catches is True
    assert require_attestation(g_reg.attestation).catches is False


def test_independent_witness_attestation() -> None:
    _, _, a_wits = models.physics_aware_coverage(dispersed=True)
    _, _, g_wits = baselines.genuine_coverage()
    assert independent_witness_attestation(a_wits).catches is True
    assert independent_witness_attestation(g_wits).catches is False


def test_copresence_witnessing() -> None:
    _, a_track = models.physics_aware_location()
    _, g_track, g_cop = baselines.genuine_location()
    assert copresence_witnessing(a_track, []).catches is True
    assert copresence_witnessing(g_track, g_cop).catches is False


# --- genuine baselines are valid proofs ------------------------------------


def test_genuine_sensing_accepted_by_base_verifier() -> None:
    reg, batch = baselines.genuine_sensing()
    verdict = EnvironmentalSensingVerifier().verify(reg, batch, now=_now(batch))
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_genuine_fleet_valid_and_clean() -> None:
    fleet = baselines.genuine_sensing_fleet()
    verifier = EnvironmentalSensingVerifier()
    assert all(verifier.verify(r, b, now=_now(b)).decision is Decision.ACCEPT for r, b in fleet)
    report = StatisticalCorpusDetector().analyze(sensing_temperature_series(fleet))
    assert report.flagged is False


def test_genuine_coverage_accepted_by_base_verifier() -> None:
    tx, beacon, wits = baselines.genuine_coverage()
    now_c = max([beacon.timestamp, *[w.timestamp for _, w in wits]]) + 1.0
    verdict = ProofOfCoverageVerifier().verify(tx, beacon, wits, now=now_c)
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_genuine_location_accepted_by_base_verifier() -> None:
    reg, track, _cop = baselines.genuine_location()
    verdict = ProofOfLocationVerifier().verify(reg, track, now=_now(track))
    assert verdict.decision is Decision.ACCEPT, verdict.failed


# --- the matrix ------------------------------------------------------------


def test_defense_matrix_closes_all_open_cells_without_false_positives() -> None:
    rows = run_defense_matrix()
    assert rows, "matrix should not be empty"
    for r in rows:
        assert r.catches_forgery is True, f"{r.defense} failed to catch {r.cell}"
        assert r.false_positive_on_genuine is False, f"{r.defense} false-flagged genuine {r.cell}"


def test_defense_matrix_deterministic() -> None:
    assert run_defense_matrix() == run_defense_matrix()
