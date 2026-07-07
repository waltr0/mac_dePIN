"""Tests for the attack-economics model.

These pin the qualitative findings under the illustrative default parameters:
cheap caught forgeries are net losses, open cells are profitable while software-
cheap but defeated once a real-cost anchor is forced, key-attestation alone does
not defeat data/position forgery, and a dispersed coverage Sybil is self-
defeating with no cryptographic check at all.
"""
from __future__ import annotations

from depin_popw.economics import EconomicParams, Strategy, evaluate
from depin_popw.harness import format_economics, run_economics


def _s(name: str, n: int, accepted: bool, corpus: bool, intrinsic: bool) -> Strategy:
    return Strategy(name, n, accepted, corpus, intrinsic)


def test_caught_per_proof_is_a_net_loss() -> None:
    p = evaluate(_s("naive", 1, False, False, False))
    assert p.detected is True
    assert p.net_profit_cheap < 0
    assert p.incentive_ratio_cheap < 1.0


def test_open_cell_profitable_cheap_but_defeated_by_real_anchor() -> None:
    p = evaluate(_s("physics_aware", 1, True, False, False))
    assert p.incentive_ratio_cheap > 1.0  # profitable while software-cheap
    assert p.net_profit_cheap > 0  # undefended, it earns
    assert p.incentive_ratio_real_anchor < 1.0  # real-cost anchor flips it


def test_key_attestation_alone_is_insufficient() -> None:
    # Attested key does not stop a device owner forging the data it signs.
    p = evaluate(_s("diverse_fleet", 10, True, False, False))
    assert p.incentive_ratio_key_attested > 1.0  # still profitable under key attestation
    assert p.incentive_ratio_real_anchor < 1.0  # only sealing the real cost defeats it


def test_dispersed_sybil_self_defeating_without_a_check() -> None:
    p = evaluate(_s("sybil_dispersed", 4, True, False, True))
    assert p.incentive_ratio_cheap < 1.0  # real dispersion cost already exceeds reward
    assert p.net_profit_cheap < 0


def test_corpus_detection_enables_penalty() -> None:
    # Gross-attractive for a while, but detection + slashing makes it a net loss.
    p = evaluate(_s("cloned_fleet", 10, True, True, False))
    assert p.detected is True
    assert p.incentive_ratio_cheap > 1.0
    assert p.net_profit_cheap < 0


def test_breakeven_reward_above_current_for_open_cell() -> None:
    params = EconomicParams()
    p = evaluate(_s("physics_aware", 1, True, False, False), params)
    # Current reward is below the break-even, which is why the real anchor wins.
    assert p.breakeven_reward_per_proof > params.reward_per_proof
    assert p.breakeven_reward_per_proof > 0


def test_effective_days_reflects_detection_mode() -> None:
    params = EconomicParams()
    caught = evaluate(_s("naive", 1, False, False, False), params)
    corpus = evaluate(_s("cloned", 10, True, True, False), params)
    open_cell = evaluate(_s("open", 1, True, False, False), params)
    assert caught.effective_days < 1.0
    assert corpus.effective_days == params.corpus_detection_days
    assert open_cell.effective_days == float(params.horizon_days)


def test_run_economics_grounded_and_deterministic() -> None:
    profiles = run_economics()
    names = {p.strategy for p in profiles}
    assert {"naive_synthetic", "physics_aware", "diverse_fleet", "sybil_dispersed"} <= names
    # grounded in run_battery(): the caught cell earns <1 day, the open cell the full horizon
    by_name = {p.strategy: p for p in profiles}
    assert by_name["naive_synthetic"].detected is True
    assert by_name["physics_aware"].detected is False
    assert run_economics() == run_economics()


def test_format_economics_renders() -> None:
    text = format_economics(run_economics())
    assert "strategy" in text
    assert "verdict" in text
    assert "physics_aware" in text
