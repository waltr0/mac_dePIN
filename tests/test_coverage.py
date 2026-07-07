"""Tests for the wireless-coverage (Proof-of-Coverage) reference verifier."""
from __future__ import annotations

from typing import Any

from depin_popw.coverage import ProofOfCoverageVerifier
from depin_popw.verdict import Decision


def _v() -> ProofOfCoverageVerifier:
    return ProofOfCoverageVerifier()


def test_genuine_coverage_accepted(coverage_env: dict[str, Any], now: float) -> None:
    tx = coverage_env["tx"]
    beacon = coverage_env["beacon"]()
    witnesses = coverage_env["valid_witnesses"]()
    verdict = _v().verify(tx, beacon, witnesses, now=now)
    assert verdict.decision is Decision.ACCEPT, verdict.failed


def test_impossible_rssi_rejected(coverage_env: dict[str, Any], now: float) -> None:
    # Four valid witnesses plus one whose RSSI is far too strong for its distance.
    witnesses = coverage_env["valid_witnesses"]()
    witnesses.append(coverage_env["witness"](4, 10.0, rssi=-30.0))
    verdict = _v().verify(coverage_env["tx"], coverage_env["beacon"](), witnesses, now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("rssi_fspl").passed is False
    assert verdict.check("witness_count").passed is True  # 4 valid remain


def test_witness_too_far_rejected(coverage_env: dict[str, Any], now: float) -> None:
    witnesses = coverage_env["valid_witnesses"]()
    witnesses.append(coverage_env["witness"](4, 150.0))  # beyond the 100 km HIP-58 limit
    verdict = _v().verify(coverage_env["tx"], coverage_env["beacon"](), witnesses, now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("distance_bounds").passed is False


def test_insufficient_witnesses_rejected(coverage_env: dict[str, Any], now: float) -> None:
    witnesses = coverage_env["valid_witnesses"]()[:2]  # only 2, below HIP-15 N=4
    verdict = _v().verify(coverage_env["tx"], coverage_env["beacon"](), witnesses, now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("witness_count").passed is False


def test_non_contemporaneous_witness_rejected(coverage_env: dict[str, Any], now: float) -> None:
    witnesses = coverage_env["valid_witnesses"]()
    witnesses.append(coverage_env["witness"](4, 5.0, ts=now + 100.0))  # heard it 100 s later
    verdict = _v().verify(coverage_env["tx"], coverage_env["beacon"](), witnesses, now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("timing").passed is False


def test_beacon_replay_rejected(coverage_env: dict[str, Any], now: float) -> None:
    beacon = coverage_env["beacon"]()
    witnesses = coverage_env["valid_witnesses"]()
    verdict = _v().verify(
        coverage_env["tx"], beacon, witnesses, now=now,
        seen_beacon_ids=frozenset({beacon.beacon_id}),
    )
    assert verdict.decision is Decision.REJECT
    assert verdict.check("replay").passed is False


def test_forged_beacon_signature_rejected(coverage_env: dict[str, Any], now: float) -> None:
    from dataclasses import replace

    beacon = coverage_env["beacon"]()
    tampered = replace(beacon, tx_power_dbm=beacon.tx_power_dbm + 10.0)  # unsigned change
    witnesses = coverage_env["valid_witnesses"]()
    verdict = _v().verify(coverage_env["tx"], tampered, witnesses, now=now)
    assert verdict.decision is Decision.REJECT
    assert verdict.check("signature").passed is False


def test_clustered_witnesses_flagged(coverage_env: dict[str, Any], now: float) -> None:
    # Four witnesses ~5 km from the transmitter but within ~40 m of each other:
    # each is individually valid, so only the placement check flags (Class C).
    base_lat = 47.6062 + 5.0 / 111.0
    witnesses = [
        coverage_env["witness"](i, 5.0, lat=base_lat + i * 0.0002, lon=-122.3321)
        for i in range(4)
    ]
    verdict = _v().verify(coverage_env["tx"], coverage_env["beacon"](), witnesses, now=now)
    assert verdict.decision is Decision.FLAG
    assert verdict.check("witness_placement").passed is False
    assert all(r.passed for r in verdict.results if r.name != "witness_placement")
