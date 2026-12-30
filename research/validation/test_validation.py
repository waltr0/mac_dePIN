"""Black box contract tests on benign built-in fixtures plus reference sentinels."""

from dataclasses import replace

import evaluate as study
import independent as ref

from depin_popw import baselines
from depin_popw.verdict import Decision


def test_full_verifier_contracts():
    # Three accepted controls and the same three pre-recorded in local history.
    # The history labels are specified here before calling any verifier.
    s, samples = baselines.genuine_sensing()
    sender, packet, links = baselines.genuine_coverage()
    mobile, fixes, _ = baselines.genuine_location()
    cases = [
        (
            study.sensor,
            (s, samples),
            dict(seen_reading_keys=frozenset({(s.device_id, samples[0].timestamp)})),
        ),
        (
            study.coverage,
            (sender, packet, links),
            dict(seen_beacon_ids=frozenset({packet.beacon_id})),
        ),
        (
            study.location,
            (mobile, fixes),
            dict(seen_fix_keys=frozenset({(mobile.device_id, fixes[0].timestamp)})),
        ),
    ]
    for verifier, inputs, state in cases:
        assert verifier.verify(*inputs, now=1000).decision is Decision.ACCEPT
        duplicate = verifier.verify(*inputs, now=1000, **state)
        assert duplicate.decision is Decision.REJECT
        assert not duplicate.check("replay").passed
        unregistered = replace(inputs[0], device_id="unregistered")
        wrong = verifier.verify(unregistered, *inputs[1:], now=1000)
        assert wrong.decision is Decision.REJECT
        assert not wrong.check("signature").passed


def test_first_run_does_not_consult_labels():
    ts = [1, 2, 7, 8, 9, 10, 11, 12, 13]
    rows = [(t * 10**9, (0, 0), t % 2) for t in ts]
    assert study.first_run(rows, 6) == rows[2:8]
    assert study.first_run(rows, 12) == []
    assert study.first_run([(t, p, 1 - a) for t, p, a in rows], 6)[0][0] == 7 * 10**9


def test_physical_reference_sentinels():
    # Independent SI examples on simple distances and saturated air.
    assert abs(ref.metres((0, 0), (0, 1)) - 111319.491) < 0.001
    assert ref.air([(20.0, 100.0, 1000.0, 20.0)] * 6) == (True, True, True, False)
    assert not ref.air([(20.0, 100.0, 1000.0, 10.0)] * 6)[1]
    assert ref.corroborated([0, 1], [3, 4])
    assert not ref.corroborated([0, 1], [3.01, 4])
    assert ref.reception((0, 0), (0, 0.01), -110, 1) == (True, True, True)
    assert ref.reception((0, 0), (0, 2), -5, -30) == (False, False, False)


def test_projection_and_motion():
    for steps, expected in [
        ([0, 10, 20], (True, True)),
        ([0, 2, 32], (True, False)),
        ([0, 80, 160], (False, True)),
    ]:
        a, b = study.movement([(x, 0) for x in steps], True)
        assert a == b == expected
