"""Attack economics: turning the yes/no matrix into break-even numbers.

Whether a cell is *forgeable* matters far less than whether it is *profitable*.
This module models, for each adversary strategy measured in Stage 4, the reward
it can earn before detection against the cost to produce and sustain it, and how
that ratio changes once a defence forces the forger to pay for a real anchor.

The unifying result the numbers express: the security of a DePIN reward reduces
to whether the reward per node exceeds the cost of the *real physical thing* the
proof is supposed to represent. Cryptographic checks only push the forger toward
that real cost; they do not create security by themselves. When reward per node
is below real-hardware cost, forgery is self-defeating (you would do better
being genuine); when it is above, no check fully protects the network, because
even genuine-looking participation is incentivised to cut corners.

IMPORTANT: every value in :class:`EconomicParams` is illustrative, dimensionless,
and tunable. These are **not** the reward rates or hardware prices of any real
network. Substitute your own for a specific network; the contribution here is the
model structure and the break-even relationships, not a profit figure for any
live system.
"""
from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "EconomicParams",
    "Strategy",
    "EconomicProfile",
    "evaluate",
]

_EPS = 1e-9


@dataclass(frozen=True)
class EconomicParams:
    """Illustrative, dimensionless, tunable cost/reward parameters (not real data)."""

    reward_per_proof: float = 0.10
    proofs_per_day: int = 24
    horizon_days: int = 90
    cost_software_node: float = 1.0  # a software identity is ~free
    cost_key_attested_node: float = 120.0  # secure-element key; does NOT seal the sensor
    cost_real_node: float = 250.0  # real deployment / sensor-sealed hardware / physical presence
    sustain_per_node_per_day: float = 0.05
    corpus_detection_days: float = 14.0  # time for population statistics to gain power
    penalty_per_node_on_detection: float = 50.0  # forfeited stake when caught


@dataclass(frozen=True)
class Strategy:
    """An adversary strategy, annotated with the anchor that actually stops it."""

    name: str
    n_nodes: int
    per_proof_accepted: bool
    corpus_flagged: bool  # False for single proofs / evasion
    intrinsic_real_cost: bool  # True if the strategy already needs real hardware (e.g. dispersed)


@dataclass(frozen=True)
class EconomicProfile:
    """The measured economics of one strategy under the illustrative parameters."""

    strategy: str
    n_nodes: int
    effective_days: float
    detected: bool
    reward: float
    cheap_cost: float
    real_anchor_cost: float
    key_attested_cost: float
    net_profit_cheap: float  # reward - cheap cost - penalty-if-detected
    incentive_ratio_cheap: float  # reward / cheap cost (gross attractiveness)
    incentive_ratio_real_anchor: float  # reward / real-anchor cost
    incentive_ratio_key_attested: float  # reward / key-attested cost (attestation-only)
    breakeven_reward_per_proof: float  # reward/proof at which real-anchor ratio == 1
    verdict: str


def _effective_days(strategy: Strategy, p: EconomicParams) -> float:
    if not strategy.per_proof_accepted:
        return 1.0 / max(p.proofs_per_day, 1)  # caught at the first submission
    if strategy.corpus_flagged:
        return p.corpus_detection_days
    return float(p.horizon_days)


def evaluate(strategy: Strategy, p: EconomicParams | None = None) -> EconomicProfile:
    """Compute the economic profile of ``strategy`` under ``p`` (defaults illustrative)."""
    p = p or EconomicParams()
    days = _effective_days(strategy, p)
    detected = (not strategy.per_proof_accepted) or strategy.corpus_flagged

    reward = p.reward_per_proof * p.proofs_per_day * days * strategy.n_nodes
    sustain = strategy.n_nodes * p.sustain_per_node_per_day * days

    cheap_setup = strategy.n_nodes * (
        p.cost_real_node if strategy.intrinsic_real_cost else p.cost_software_node
    )
    cheap_cost = cheap_setup + sustain
    real_anchor_cost = strategy.n_nodes * p.cost_real_node + sustain
    key_attested_cost = strategy.n_nodes * p.cost_key_attested_node + sustain

    penalty = strategy.n_nodes * p.penalty_per_node_on_detection if detected else 0.0
    net_profit_cheap = reward - cheap_cost - penalty

    ratio_cheap = reward / max(cheap_cost, _EPS)
    ratio_real = reward / max(real_anchor_cost, _EPS)
    ratio_key = reward / max(key_attested_cost, _EPS)

    # reward/proof at which reward over the full horizon equals the real-anchor cost
    horizon_proofs = p.proofs_per_day * p.horizon_days * strategy.n_nodes
    anchor_cost_full = strategy.n_nodes * p.cost_real_node + (
        strategy.n_nodes * p.sustain_per_node_per_day * p.horizon_days
    )
    breakeven = anchor_cost_full / max(horizon_proofs, _EPS)

    verdict = _verdict(strategy, ratio_cheap, ratio_real, ratio_key, net_profit_cheap, days)

    return EconomicProfile(
        strategy=strategy.name,
        n_nodes=strategy.n_nodes,
        effective_days=days,
        detected=detected,
        reward=reward,
        cheap_cost=cheap_cost,
        real_anchor_cost=real_anchor_cost,
        key_attested_cost=key_attested_cost,
        net_profit_cheap=net_profit_cheap,
        incentive_ratio_cheap=ratio_cheap,
        incentive_ratio_real_anchor=ratio_real,
        incentive_ratio_key_attested=ratio_key,
        breakeven_reward_per_proof=breakeven,
        verdict=verdict,
    )


def _verdict(
    strategy: Strategy,
    ratio_cheap: float,
    ratio_real: float,
    ratio_key: float,
    net_cheap: float,
    days: float,
) -> str:
    if not strategy.per_proof_accepted:
        return "caught per-proof -> net loss after penalty"
    if strategy.corpus_flagged:
        outcome = "net loss" if net_cheap < 0 else "net gain"
        return f"earns ~{days:.0f}d then caught -> {outcome} after penalty"
    if strategy.intrinsic_real_cost:
        if ratio_real < 1.0:
            return "physical cost exceeds reward -> self-defeating without any check"
        return "physical cost below reward -> PROFITABLE (network over-rewards)"
    parts = [f"profitable while software-cheap (x{ratio_cheap:.0f})"]
    if ratio_real < 1.0:
        parts.append("real-cost anchor defeats it")
    else:
        parts.append("even real-cost anchor leaves it profitable (over-rewarded)")
    if ratio_key > 1.0:
        parts.append("key-attestation alone insufficient")
    return "; ".join(parts)
