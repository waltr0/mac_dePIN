"""Separate reference calculations. No project imports or target decisions."""

import math

import psychrolib as psy
from geographiclib.geodesic import Geodesic

psy.SetUnitSystem(psy.SI)


def metres(a, b):
    return Geodesic.WGS84.Inverse(*a, *b, outmask=Geodesic.DISTANCE)["s12"]


def displacement(points, *, planar):
    return [
        (math.dist(a, b) if planar else metres(a, b))
        for a, b in zip(points, points[1:], strict=False)
    ]


def motion(points, *, planar):
    """One second observations. Use measured plane or ellipsoid, no projection."""
    steps = displacement(points, planar=planar)
    return max(steps) <= 60, max(abs(b - a) for a, b in zip(steps, steps[1:], strict=False)) <= 15


def air(rows):
    """Rows contain T, humidity, pressure, dew point in C, percent, hPa and C."""
    bounds = all(
        -90 <= t <= 60 and 0 <= h <= 100 and 870 <= p <= 1085 and -100 <= d <= 60
        for t, h, p, d in rows
    )
    thermodynamics = all(
        d <= t + 1.5 and (h == 0 or abs(psy.GetTDewPointFromRelHum(t, h / 100) - d) <= 1.5)
        for t, h, _, d in rows
    )
    # Ten minute increments. Thresholds in original units per second.
    continuity = all(
        abs(b[j] - a[j]) <= limit * 600
        for a, b in zip(rows, rows[1:], strict=False)
        for j, limit in enumerate((0.5, 5, 0.5))
    )

    def varied(vals):
        mean = sum(vals) / len(vals)
        return sum((v - mean) ** 2 for v in vals) >= len(vals) * 0.01**2

    return bounds, thermodynamics, continuity, any(varied([v[j] for v in rows]) for j in (0, 2))


def corroborated(a, b):
    # The archive reports hundredths of a degree. Compare integer totals.
    def units(v):
        n = round(v * 100)
        if abs(v * 100 - n) > 1e-8:
            raise ValueError("Unexpected station precision")
        return n

    return sum(abs(units(x) - units(y)) for x, y in zip(a, b, strict=True)) <= 300 * len(a)


def reception(pos, station, rssi, snr):
    """Historical model settings. Power and carrier are assumptions."""
    km = metres(pos, station) / 1000
    # Wavelength form of the free-space link equation in SI units.
    loss = 20 * math.log10(4 * math.pi * km * 1000 * 868e6 / 299792458)
    return (
        0.3 <= km <= 100,
        -142 <= rssi <= -20 and rssi <= 14 + 6 + 6 - loss,
        -20 <= snr <= 16.204 * math.exp(-0.086 * km) + 1,
    )
