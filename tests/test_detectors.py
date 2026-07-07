"""Tests for the corpus-level statistical detectors.

A genuine (independent, heterogeneous) fleet must pass every detector. Each
synthetic fleet breaks exactly one population property and must trip only the
detector that targets it -- demonstrating that the detectors are specific, not a
blanket "looks synthetic" heuristic.
"""
from __future__ import annotations

import math

from depin_popw.detectors import (
    DeviceSeries,
    StatisticalCorpusDetector,
    sensing_temperature_series,
)
from depin_popw.proofs import Attestation, DeviceRegistration, SensorReading

PERIOD = 60.0
N = 10
T = 20

# One shared pseudo-noise vector, used to build correlated / homogeneous fleets.
_FVEC = [
    ((999 * 2654435761 + (i + 1) * 40503 + 12345) & 0xFFFFFFFF) % 100000 / 100000.0 * 2 - 1
    for i in range(T)
]


def _offset(k: int) -> float:
    return ((k * 0.6180339887) % 1.0) * PERIOD  # scattered schedule offset in [0, PERIOD)


def _pnoise(k: int, i: int) -> float:  # deterministic ~U(-1,1), independent across devices
    h = ((k + 1) * 2654435761 + (i + 1) * 40503 + 12345) & 0xFFFFFFFF
    return h % 100000 / 100000.0 * 2 - 1


def _q(x: float, step: float = 0.1) -> float:
    return round(x / step) * step


def _trend(i: int) -> float:
    return 20.0 + 0.5 * math.sin(i / 3.0)


def _fleet(kind: str) -> list[DeviceSeries]:
    fleet: list[DeviceSeries] = []
    for k in range(N):
        off = 0.0 if kind == "lockstep" else _offset(k)
        amp = 0.2 + 0.1 * k  # heterogeneous noise amplitude by default
        ts: list[float] = []
        vals: list[float] = []
        for i in range(T):
            t = i * PERIOD + off
            base = _trend(i)
            if kind == "correlated":
                v = base + (0.2 + 0.1 * k) * _FVEC[i]  # scaled copies of one pattern
            elif kind == "homogeneous":
                v = base + 0.5 * _FVEC[(i + k) % T]  # identical amplitude, shifted noise
            elif kind == "continuous":
                v = base + amp * _pnoise(k, i)  # left unquantized
            else:  # genuine / lockstep
                v = base + amp * _pnoise(k, i)
            if kind != "continuous":
                v = _q(v)
            ts.append(t)
            vals.append(v)
        fleet.append(DeviceSeries(f"d-{k}", tuple(ts), tuple(vals)))
    return fleet


def _det() -> StatisticalCorpusDetector:
    return StatisticalCorpusDetector()


def test_genuine_fleet_not_flagged() -> None:
    report = _det().analyze(_fleet("genuine"))
    assert report.flagged is False
    assert all(not r.flagged for r in report.results)


def test_lockstep_timing_flagged() -> None:
    report = _det().analyze(_fleet("lockstep"))
    assert report.result("phase_uniformity").flagged is True
    assert not report.result("residual_correlation").flagged
    assert not report.result("fingerprint_homogeneity").flagged
    assert not report.result("quantization").flagged


def test_correlated_residuals_flagged() -> None:
    report = _det().analyze(_fleet("correlated"))
    assert report.result("residual_correlation").flagged is True
    assert not report.result("phase_uniformity").flagged
    assert not report.result("fingerprint_homogeneity").flagged
    assert not report.result("quantization").flagged


def test_homogeneous_fleet_flagged() -> None:
    report = _det().analyze(_fleet("homogeneous"))
    assert report.result("fingerprint_homogeneity").flagged is True
    assert not report.result("phase_uniformity").flagged
    assert not report.result("residual_correlation").flagged
    assert not report.result("quantization").flagged


def test_quantization_mismatch_flagged() -> None:
    report = _det().analyze(_fleet("continuous"))
    assert report.result("quantization").flagged is True
    assert not report.result("phase_uniformity").flagged
    assert not report.result("residual_correlation").flagged
    assert not report.result("fingerprint_homogeneity").flagged


def test_small_corpus_is_not_flagged() -> None:
    # Below min_devices, residual detectors abstain rather than guess.
    report = _det().analyze(_fleet("homogeneous")[:3])
    assert report.result("fingerprint_homogeneity").flagged is False
    assert report.result("residual_correlation").flagged is False


def test_detector_determinism() -> None:
    fleet = _fleet("genuine")
    assert _det().analyze(fleet) == _det().analyze(fleet)


def test_sensing_extractor_builds_series() -> None:
    reg = DeviceRegistration("dev-x", "00", 47.0, -122.0, Attestation.SOFTWARE_KEY)
    readings = [
        SensorReading("dev-x", 100.0 + i, 47.0, -122.0, 20.0 + i, 55.0, 1013.0, 10.0, "", None)
        for i in range(3)
    ]
    series = sensing_temperature_series([(reg, readings)])
    assert len(series) == 1
    assert series[0].device_id == "dev-x"
    assert series[0].values == (20.0, 21.0, 22.0)
