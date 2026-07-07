"""Corpus-level statistical detectors for Class F (statistical mimicry).

The per-proof verifiers in :mod:`depin_popw.sensing`, :mod:`depin_popw.coverage`
and :mod:`depin_popw.location` judge one proof in isolation. A forger who models
the physics well enough can pass them. What is far harder to fake is the
*population* of a real deployment: independent hardware has independent clocks,
independent noise, and heterogeneous per-device characteristics. These detectors
operate across a corpus of devices and score deviations from that expectation.

Each detector returns a continuous score plus a boolean flag, so a later
measurement harness can build detection-vs-evasion curves rather than only
pass/fail. The detectors are honest about their strength: fingerprint
homogeneity and residual correlation are hard to evade; the quantization check
is a low-cost signal a competent forger defeats by rounding -- which is itself a
finding about the arms race, not a hidden weakness.

Detectors assume devices report on a common cadence grid; timestamps are binned
to that grid (``floor(t / period)``) for cross-device alignment, while the phase
detector uses the sub-period offset. Gridding is the documented preprocessing
step; irregular real corpora would be binned before analysis.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from .location import GpsFix, MobileDeviceRegistration
from .proofs import DeviceRegistration, SensorReading

__all__ = [
    "DeviceSeries",
    "DetectorConfig",
    "DetectorResult",
    "CorpusReport",
    "StatisticalCorpusDetector",
    "sensing_temperature_series",
    "location_accuracy_series",
]


@dataclass(frozen=True)
class DeviceSeries:
    """A single device's numeric time series extracted from its proofs."""

    device_id: str
    timestamps: tuple[float, ...]
    values: tuple[float, ...]


@dataclass(frozen=True)
class DetectorConfig:
    """Thresholds for the corpus detectors. Tunable; defaults are conservative."""

    min_devices: int = 5
    min_shared_points: int = 3
    # timing-phase uniformity
    cadence_period_s: float = 60.0
    phase_concentration_max: float = 0.70  # mean resultant length above this = lockstep
    # inter-device residual correlation
    residual_correlation_max: float = 0.55  # mean |Pearson| above this = shared generator
    # per-device fingerprint homogeneity
    fingerprint_cv_min: float = 0.10  # coefficient of variation below this = too uniform
    fingerprint_epsilon: float = 1e-9
    # value quantization (auxiliary, easily evaded)
    expected_quantum: float = 0.1
    quantization_offgrid_max: float = 0.15  # normalized off-grid distance above this = mismatch


@dataclass(frozen=True)
class DetectorResult:
    """One detector's outcome: a score, the threshold, and whether it flagged."""

    name: str
    score: float
    threshold: float
    flagged: bool
    detail: str


@dataclass(frozen=True)
class CorpusReport:
    """Aggregate of every detector over a corpus."""

    results: tuple[DetectorResult, ...]

    @property
    def flagged(self) -> bool:
        return any(r.flagged for r in self.results)

    def result(self, name: str) -> DetectorResult:
        for r in self.results:
            if r.name == name:
                return r
        raise KeyError(name)


def _pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    n = len(x)
    if n < 2:
        return None
    mx = sum(x) / n
    my = sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=False))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0.0 or syy <= 0.0:
        return None
    return sxy / math.sqrt(sxx * syy)


class StatisticalCorpusDetector:
    """Run the corpus-level detector suite over a fleet of device series."""

    def __init__(self, config: DetectorConfig | None = None) -> None:
        self.config = config or DetectorConfig()

    def analyze(self, fleet: Sequence[DeviceSeries]) -> CorpusReport:
        clean = [self._sanitize(d) for d in fleet]
        residuals = self._aligned_residuals(clean)
        results = (
            self._phase_uniformity(clean),
            self._residual_correlation(residuals),
            self._fingerprint_homogeneity(residuals),
            self._quantization(clean),
        )
        return CorpusReport(results)

    @staticmethod
    def _sanitize(series: DeviceSeries) -> DeviceSeries:
        """Drop non-finite (NaN / inf) samples so the statistics stay total."""
        pairs = [
            (t, v)
            for t, v in zip(series.timestamps, series.values, strict=False)
            if math.isfinite(t) and math.isfinite(v)
        ]
        return DeviceSeries(
            series.device_id, tuple(t for t, _ in pairs), tuple(v for _, v in pairs)
        )

    # -- alignment ------------------------------------------------------------

    def _aligned_residuals(self, fleet: Sequence[DeviceSeries]) -> list[list[float]] | None:
        """De-trended residuals on the shared cadence grid, one row per device.

        Returns ``None`` if there are too few devices or too few shared grid
        points for the residual-based detectors to be meaningful.
        """
        period = self.config.cadence_period_s
        if not fleet or len(fleet) < self.config.min_devices:
            return None
        luts: list[dict[int, float]] = []
        for d in fleet:
            lut: dict[int, float] = {}
            for t, v in zip(d.timestamps, d.values, strict=False):
                lut[int(math.floor(t / period))] = v
            luts.append(lut)
        shared = sorted(set.intersection(*[set(lut) for lut in luts])) if luts else []
        if len(shared) < self.config.min_shared_points:
            return None
        matrix = [[lut[w] for w in shared] for lut in luts]
        col_means = [sum(row[i] for row in matrix) / len(matrix) for i in range(len(shared))]
        return [[row[i] - col_means[i] for i in range(len(shared))] for row in matrix]

    # -- detectors ------------------------------------------------------------

    def _phase_uniformity(self, fleet: Sequence[DeviceSeries]) -> DetectorResult:
        c = self.config
        if len(fleet) < c.min_devices:
            return DetectorResult(
                "phase_uniformity", 0.0, c.phase_concentration_max, False,
                f"too few devices ({len(fleet)}) for a phase test",
            )
        angles: list[float] = []
        for d in fleet:
            if not d.timestamps:
                continue
            phases = [
                (t % c.cadence_period_s) / c.cadence_period_s * 2 * math.pi
                for t in d.timestamps
            ]
            cos_m = sum(math.cos(p) for p in phases) / len(phases)
            sin_m = sum(math.sin(p) for p in phases) / len(phases)
            angles.append(math.atan2(sin_m, cos_m))
        if not angles or len(angles) < max(c.min_devices, 1):
            return DetectorResult(
                "phase_uniformity", 0.0, c.phase_concentration_max, False, "insufficient timestamps"
            )
        cos_a = sum(math.cos(a) for a in angles) / len(angles)
        sin_a = sum(math.sin(a) for a in angles) / len(angles)
        resultant = math.sqrt(cos_a**2 + sin_a**2)
        flagged = resultant > c.phase_concentration_max
        detail = (
            f"submission phases concentrated (R={resultant:.2f}); devices are not "
            f"independently clocked"
            if flagged
            else f"submission phases well dispersed (R={resultant:.2f})"
        )
        return DetectorResult(
            "phase_uniformity", resultant, c.phase_concentration_max, flagged, detail
        )

    def _residual_correlation(self, residuals: list[list[float]] | None) -> DetectorResult:
        c = self.config
        if residuals is None:
            return DetectorResult(
                "residual_correlation", 0.0, c.residual_correlation_max, False,
                "insufficient aligned data for a correlation test",
            )
        corrs: list[float] = []
        for i in range(len(residuals)):
            for j in range(i + 1, len(residuals)):
                r = _pearson(residuals[i], residuals[j])
                if r is not None:
                    corrs.append(abs(r))
        if not corrs:
            return DetectorResult(
                "residual_correlation", 0.0, c.residual_correlation_max, False,
                "residuals have no variance to correlate",
            )
        score = sum(corrs) / len(corrs)
        flagged = score > c.residual_correlation_max
        detail = (
            f"device-specific residuals are correlated (mean |r|={score:.2f}); "
            f"suggests a shared generator"
            if flagged
            else f"device-specific residuals are largely independent (mean |r|={score:.2f})"
        )
        return DetectorResult(
            "residual_correlation", score, c.residual_correlation_max, flagged, detail
        )

    def _fingerprint_homogeneity(self, residuals: list[list[float]] | None) -> DetectorResult:
        c = self.config
        if residuals is None:
            return DetectorResult(
                "fingerprint_homogeneity", 1.0, c.fingerprint_cv_min, False,
                "insufficient aligned data for a homogeneity test",
            )
        fingerprints = [statistics.pstdev(row) for row in residuals]
        mean_fp = sum(fingerprints) / len(fingerprints)
        if mean_fp < c.fingerprint_epsilon:
            return DetectorResult(
                "fingerprint_homogeneity", 0.0, c.fingerprint_cv_min, True,
                "no device-specific noise at all; devices are effectively identical",
            )
        cv = statistics.pstdev(fingerprints) / mean_fp
        flagged = cv < c.fingerprint_cv_min
        detail = (
            f"per-device noise levels are near-identical (CV={cv:.2f}); real hardware "
            f"is heterogeneous"
            if flagged
            else f"per-device noise levels vary as real hardware does (CV={cv:.2f})"
        )
        return DetectorResult("fingerprint_homogeneity", cv, c.fingerprint_cv_min, flagged, detail)

    def _quantization(self, fleet: Sequence[DeviceSeries]) -> DetectorResult:
        c = self.config
        vals = [v for d in fleet for v in d.values]
        if not vals:
            return DetectorResult(
                "quantization", 0.0, c.quantization_offgrid_max, False, "no values to check"
            )
        q = c.expected_quantum
        dists = [abs(v / q - round(v / q)) for v in vals]
        score = sum(dists) / len(dists)
        flagged = score > c.quantization_offgrid_max
        detail = (
            f"values do not lie on the expected {q} grid (mean off-grid {score:.2f}); "
            f"inconsistent with claimed sensor quantization"
            if flagged
            else f"values respect the expected {q} quantization grid (mean off-grid {score:.2f})"
        )
        return DetectorResult("quantization", score, c.quantization_offgrid_max, flagged, detail)


# -- extractors -------------------------------------------------------------


def sensing_temperature_series(
    fleet: Sequence[tuple[DeviceRegistration, Sequence[SensorReading]]],
) -> list[DeviceSeries]:
    """Build temperature :class:`DeviceSeries` from a fleet of sensing devices."""
    out: list[DeviceSeries] = []
    for reg, readings in fleet:
        ordered = sorted(readings, key=lambda r: r.timestamp)
        out.append(
            DeviceSeries(
                reg.device_id,
                tuple(r.timestamp for r in ordered),
                tuple(r.temperature_c for r in ordered),
            )
        )
    return out


def location_accuracy_series(
    fleet: Sequence[tuple[MobileDeviceRegistration, Sequence[GpsFix]]],
) -> list[DeviceSeries]:
    """Build reported-accuracy :class:`DeviceSeries` from a fleet of mobile devices."""
    out: list[DeviceSeries] = []
    for reg, fixes in fleet:
        ordered = sorted(fixes, key=lambda f: f.timestamp)
        out.append(
            DeviceSeries(
                reg.device_id,
                tuple(f.timestamp for f in ordered),
                tuple(f.accuracy_m for f in ordered),
            )
        )
    return out
