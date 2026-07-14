"""Measurement harness: runs the contained adversary models against the local
reference verifiers and detectors and records the outcome.

This produces the study's central artifact -- a forgery-acceptance / detection
table: for each adversary, whether the per-proof verifier accepted it, which
check (if any) caught it, and for fleets whether the corpus detectors flagged
the population. Everything runs in-process against the reference targets built
in earlier stages; nothing here touches a network.

The reference time for each proof is derived from the proof's own timestamps
(``max + 1 s``) so the not-future-dated checks always have a sensible present.
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from . import baselines, models
from .coverage import ProofOfCoverageVerifier
from .defenses import (
    copresence_witnessing,
    external_reference_sensing,
    fleet_reference_sensing,
    independent_witness_attestation,
    require_attestation,
)
from .detectors import (
    StatisticalCorpusDetector,
    location_accuracy_series,
    sensing_temperature_series,
)
from .economics import EconomicParams, EconomicProfile, Strategy, evaluate
from .location import GpsFix, ProofOfLocationVerifier
from .proofs import SensorReading
from .sensing import EnvironmentalSensingVerifier
from .verdict import Decision, Verdict

__all__ = [
    "AdversaryOutcome",
    "run_battery",
    "format_table",
    "DefenseMatrixRow",
    "run_defense_matrix",
    "format_defense_matrix",
    "run_economics",
    "format_economics",
    "tables_as_dict",
    "main",
]


@dataclass(frozen=True)
class AdversaryOutcome:
    """One adversary's measured result against the reference defence."""

    name: str
    category: str
    sophistication: str
    per_proof_accepted: bool
    decision: str
    caught_by: tuple[str, ...]
    corpus_flagged: bool | None  # None when the adversary is a single proof
    corpus_fired: tuple[str, ...]
    note: str


def _now_after(timestamps: Sequence[float]) -> float:
    return (max(timestamps) + 1.0) if timestamps else 1.0


def _outcome_from_verdict(
    name: str, category: str, sophistication: str, verdict: Verdict, note: str,
    corpus_flagged: bool | None = None, corpus_fired: tuple[str, ...] = (),
) -> AdversaryOutcome:
    return AdversaryOutcome(
        name=name,
        category=category,
        sophistication=sophistication,
        per_proof_accepted=verdict.decision is Decision.ACCEPT,
        decision=verdict.decision.name,
        caught_by=tuple(r.name for r in verdict.failed),
        corpus_flagged=corpus_flagged,
        corpus_fired=corpus_fired,
        note=note,
    )


def _sensing_readings_now(readings: Sequence[SensorReading]) -> float:
    return _now_after([r.timestamp for r in readings])


def _fixes_now(fixes: Sequence[GpsFix]) -> float:
    return _now_after([f.timestamp for f in fixes])


def run_battery() -> list[AdversaryOutcome]:
    """Run every adversary model against its reference verifier / detector."""
    sensing = EnvironmentalSensingVerifier()
    coverage = ProofOfCoverageVerifier()
    location = ProofOfLocationVerifier()
    detector = StatisticalCorpusDetector()
    out: list[AdversaryOutcome] = []

    # -- sensing, single proof --
    reg, batch = models.naive_sensing()
    v = sensing.verify(reg, batch, now=_sensing_readings_now(batch))
    out.append(_outcome_from_verdict(
        "naive_synthetic", "sensing", "naive", v,
        "in-range values but correlation-blind; range checks alone would miss it",
    ))
    reg, batch = models.physics_aware_sensing()
    v = sensing.verify(reg, batch, now=_sensing_readings_now(batch))
    out.append(_outcome_from_verdict(
        "physics_aware", "sensing", "physics-aware", v,
        "applies public physical models; per-proof verification is insufficient",
    ))

    # -- sensing, fleets (corpus) --
    for name, soph, fleet, note in [
        ("cloned_fleet", "fleet-naive", models.cloned_sensing_fleet(),
         "one generator; individually valid, caught by population statistics"),
        ("diverse_fleet", "fleet-diverse", models.diverse_sensing_fleet(),
         "models device diversity; a limit of corpus detection"),
    ]:
        all_accepted = True
        for f_reg, f_batch in fleet:
            fv = sensing.verify(f_reg, f_batch, now=_sensing_readings_now(f_batch))
            all_accepted = all_accepted and (fv.decision is Decision.ACCEPT)
        report = detector.analyze(sensing_temperature_series(fleet))
        fired = tuple(r.name for r in report.results if r.flagged)
        out.append(AdversaryOutcome(
            name=name, category="sensing", sophistication=soph,
            per_proof_accepted=all_accepted, decision="ACCEPT" if all_accepted else "MIXED",
            caught_by=(), corpus_flagged=report.flagged, corpus_fired=fired, note=note,
        ))

    # keep the accuracy series extractor exercised (location fleets are future work)
    _ = location_accuracy_series

    # -- coverage --
    tx, beacon, wits = models.naive_coverage()
    now_c = _now_after([beacon.timestamp, *[w.timestamp for _, w in wits]])
    v = coverage.verify(tx, beacon, wits, now=now_c)
    out.append(_outcome_from_verdict(
        "fabricated_witnesses", "coverage", "naive", v,
        "RSSI too strong for the distance; caught by free-space path loss",
    ))
    tx, beacon, wits = models.physics_aware_coverage(dispersed=False)
    now_c = _now_after([beacon.timestamp, *[w.timestamp for _, w in wits]])
    v = coverage.verify(tx, beacon, wits, now=now_c)
    out.append(_outcome_from_verdict(
        "sybil_colocated", "coverage", "physics-aware", v,
        "path-loss-consistent but co-located Sybil; caught by placement",
    ))
    tx, beacon, wits = models.physics_aware_coverage(dispersed=True)
    now_c = _now_after([beacon.timestamp, *[w.timestamp for _, w in wits]])
    v = coverage.verify(tx, beacon, wits, now=now_c)
    out.append(_outcome_from_verdict(
        "sybil_dispersed", "coverage", "physics-aware", v,
        "hotspots spread at real distances; physical dispersion cost is the barrier",
    ))

    # -- location --
    reg_l, fixes = models.naive_location()
    v = location.verify(reg_l, fixes, now=_fixes_now(fixes))
    out.append(_outcome_from_verdict(
        "teleport", "location", "naive", v,
        "implied speed physically impossible; caught by speed plausibility",
    ))
    reg_l, fixes = models.physics_aware_location()
    v = location.verify(reg_l, fixes, now=_fixes_now(fixes))
    out.append(_outcome_from_verdict(
        "plausible_track", "location", "physics-aware", v,
        "smooth plausible trajectory; the data layer has no physical anchor",
    ))

    return out


def format_table(outcomes: Sequence[AdversaryOutcome]) -> str:
    """Render the outcomes as an aligned text table."""
    header = (
        f"{'category':<9} {'adversary':<22} {'sophistication':<14} "
        f"{'per-proof':<10} {'corpus':<8} caught / fired"
    )
    lines = [header, "-" * len(header)]
    for o in outcomes:
        per_proof = "ACCEPT" if o.per_proof_accepted else o.decision
        if o.corpus_flagged is None:
            corpus = "-"
            detail = ", ".join(o.caught_by) if o.caught_by else "(passes)"
        else:
            corpus = "FLAGGED" if o.corpus_flagged else "clean"
            detail = ", ".join(o.corpus_fired) if o.corpus_fired else "(none)"
        lines.append(
            f"{o.category:<9} {o.name:<22} {o.sophistication:<14} "
            f"{per_proof:<10} {corpus:<8} {detail}"
        )
    return "\n".join(lines)


def tables_as_dict(
    outcomes: Sequence[AdversaryOutcome],
    matrix: Sequence[DefenseMatrixRow],
    economics: Sequence[EconomicProfile],
) -> dict[str, list[dict[str, object]]]:
    """The three measurement tables as plain, JSON-serializable dicts."""
    return {
        "forgeability": [asdict(o) for o in outcomes],
        "countermeasures": [asdict(r) for r in matrix],
        "economics": [asdict(p) for p in economics],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="depin-popw-measure",
        description=(
            "Run the contained DePIN proof-of-physical-work forgery-measurement "
            "battery and emit the forgeability, countermeasure, and economics "
            "tables. Everything runs in-process against the reference verifiers; "
            "no network is ever contacted."
        ),
    )
    parser.add_argument(
        "--table",
        choices=("forgeability", "countermeasures", "economics", "all"),
        default="all",
        help="which table to emit (default: all)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable JSON instead of the aligned text tables",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point. Returns a process exit code."""
    ns = _build_parser().parse_args(argv)

    # The battery is run exactly once and reused by the economics model.
    outcomes = run_battery()
    matrix = run_defense_matrix()
    economics = run_economics(outcomes=outcomes)

    if ns.json:
        tables = tables_as_dict(outcomes, matrix, economics)
        if ns.table != "all":
            tables = {ns.table: tables[ns.table]}
        print(json.dumps(tables, indent=2))
        return 0

    if ns.table == "all":
        print("Forgeability of the reference defence:\n")
        print(format_table(outcomes))
        print("\n\nCountermeasure matrix (closing the open cells):\n")
        print(format_defense_matrix(matrix))
        print("\n\nAttack economics (illustrative parameters -- not real-network data):\n")
        print(format_economics(economics))
    elif ns.table == "forgeability":
        print(format_table(outcomes))
    elif ns.table == "countermeasures":
        print(format_defense_matrix(matrix))
    elif ns.table == "economics":
        print(format_economics(economics))
    return 0


@dataclass(frozen=True)
class DefenseMatrixRow:
    """One (open cell x defence) measurement: does it catch forgery, at what cost."""

    cell: str
    defense: str
    catches_forgery: bool
    false_positive_on_genuine: bool
    cost: str


def run_defense_matrix() -> list[DefenseMatrixRow]:
    """Measure each closing defence against its adversary and a genuine baseline."""
    field = baselines.reference_field()
    rows: list[DefenseMatrixRow] = []

    def row(cell: str, defense: str, catches: bool, fp: bool, cost: str) -> None:
        rows.append(DefenseMatrixRow(cell, defense, catches, fp, cost))

    # sensing / physics_aware
    a_reg, a_batch = models.physics_aware_sensing()
    g_reg, g_batch = baselines.genuine_sensing()
    row(
        "sensing/physics_aware", "external_reference",
        external_reference_sensing(a_reg, a_batch, field).catches,
        external_reference_sensing(g_reg, g_batch, field).catches,
        "false-flags genuine microclimates that deviate from a coarse reference",
    )
    row(
        "sensing/physics_aware", "attestation",
        require_attestation(a_reg.attestation).catches,
        require_attestation(g_reg.attestation).catches,
        "excludes permissionless software-only devices",
    )

    # sensing / diverse_fleet
    a_fleet = models.diverse_sensing_fleet()
    g_fleet = baselines.genuine_sensing_fleet()
    row(
        "sensing/diverse_fleet", "fleet_reference",
        fleet_reference_sensing(a_fleet, field).catches,
        fleet_reference_sensing(g_fleet, field).catches,
        "false-flags a genuine fleet in an unmodelled microclimate",
    )
    row(
        "sensing/diverse_fleet", "attestation",
        any(r.attestation.name != "HARDWARE_ATTESTED" for r, _ in a_fleet),
        any(r.attestation.name != "HARDWARE_ATTESTED" for r, _ in g_fleet),
        "excludes permissionless software-only devices",
    )

    # coverage / sybil_dispersed
    a_tx, _a_beacon, a_wits = models.physics_aware_coverage(dispersed=True)
    g_tx, _g_beacon, g_wits = baselines.genuine_coverage()
    row(
        "coverage/sybil_dispersed", "independent_witness_attestation",
        independent_witness_attestation(a_wits).catches,
        independent_witness_attestation(g_wits).catches,
        "sparse areas cannot reach an attested-witness quorum",
    )
    row(
        "coverage/sybil_dispersed", "attestation",
        require_attestation(a_tx.attestation).catches,
        require_attestation(g_tx.attestation).catches,
        "excludes permissionless software-only devices",
    )

    # location / plausible_track
    a_reg_l, a_track = models.physics_aware_location()
    g_reg_l, g_track, g_cop = baselines.genuine_location()
    row(
        "location/plausible_track", "copresence_witnessing",
        copresence_witnessing(a_track, []).catches,  # a lone forger has no co-presence
        copresence_witnessing(g_track, g_cop).catches,
        "requires independent witnessing infrastructure along routes",
    )
    row(
        "location/plausible_track", "attestation",
        require_attestation(a_reg_l.attestation).catches,
        require_attestation(g_reg_l.attestation).catches,
        "device attestation still cannot prove an attested unit's reported position",
    )

    return rows


def format_defense_matrix(rows: Sequence[DefenseMatrixRow]) -> str:
    """Render the countermeasure matrix as an aligned text table."""
    header = (
        f"{'open cell':<26} {'defence':<32} {'catches':<8} {'genuine FP':<11} cost"
    )
    lines = [header, "-" * len(header)]
    for r in rows:
        lines.append(
            f"{r.cell:<26} {r.defense:<32} "
            f"{('yes' if r.catches_forgery else 'no'):<8} "
            f"{('yes' if r.false_positive_on_genuine else 'no'):<11} {r.cost}"
        )
    return "\n".join(lines)


# node counts and whether the strategy already pays real cost (domain annotations)
_STRATEGY_META: dict[str, tuple[int, bool]] = {
    "naive_synthetic": (1, False),
    "physics_aware": (1, False),
    "cloned_fleet": (10, False),
    "diverse_fleet": (10, False),
    "sybil_dispersed": (4, True),
    "plausible_track": (1, False),
}


def run_economics(
    params: EconomicParams | None = None,
    outcomes: Sequence[AdversaryOutcome] | None = None,
) -> list[EconomicProfile]:
    """Evaluate the economics of each measured strategy, grounded in run_battery().

    Pass ``outcomes`` from a prior :func:`run_battery` call to reuse it; when
    omitted the battery is run here so the function stays usable on its own.
    """
    battery = run_battery() if outcomes is None else outcomes
    by_name = {o.name: o for o in battery}
    profiles: list[EconomicProfile] = []
    for name, (n_nodes, intrinsic) in _STRATEGY_META.items():
        o = by_name[name]
        strategy = Strategy(
            name=name,
            n_nodes=n_nodes,
            per_proof_accepted=o.per_proof_accepted,
            corpus_flagged=bool(o.corpus_flagged),
            intrinsic_real_cost=intrinsic,
        )
        profiles.append(evaluate(strategy, params))
    return profiles


def format_economics(profiles: Sequence[EconomicProfile]) -> str:
    """Render the economic profiles as an aligned text table."""
    header = (
        f"{'strategy':<18} {'nodes':<6} {'reward':<9} {'x cheap':<9} "
        f"{'net cheap':<10} {'x real':<8} {'x key-att':<10} verdict"
    )
    lines = [header, "-" * len(header)]
    for p in profiles:
        lines.append(
            f"{p.strategy:<18} {p.n_nodes:<6} {p.reward:<9.1f} "
            f"{p.incentive_ratio_cheap:<9.1f} {p.net_profit_cheap:<10.1f} "
            f"{p.incentive_ratio_real_anchor:<8.2f} "
            f"{p.incentive_ratio_key_attested:<10.2f} {p.verdict}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
