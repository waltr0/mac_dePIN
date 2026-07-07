"""Tests for the containment spine: default-deny with an audit trail."""
from __future__ import annotations

import pytest

from depin_popw import containment
from depin_popw.containment import (
    ContainmentError,
    LocalVerifierTarget,
    TestnetTarget,
    audit_log,
    clear_audit_log,
    guard_target,
)


@pytest.fixture(autouse=True)
def _clean_audit() -> None:
    clear_audit_log()


def test_local_verifier_always_permitted() -> None:
    target = LocalVerifierTarget("sensing-ref")
    assert guard_target(target) is target
    entries = audit_log()
    assert len(entries) == 1
    assert entries[0].permitted is True


def test_unlisted_testnet_refused() -> None:
    with pytest.raises(ContainmentError, match="allow-list"):
        guard_target(TestnetTarget("weatherxm-testnet", "https://testnet.example/api"))
    assert audit_log()[-1].permitted is False


def test_mainnet_marker_refused_even_if_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Even if a live endpoint is mistakenly allow-listed, the deny-marker wins.
    live = "https://api.mainnet.example/submit"
    monkeypatch.setattr(containment, "ALLOWED_TESTNET_ENDPOINTS", frozenset({live}))
    with pytest.raises(ContainmentError, match="deny-marker"):
        guard_target(TestnetTarget("oops", live))


def test_allow_listed_testnet_permitted(monkeypatch: pytest.MonkeyPatch) -> None:
    endpoint = "https://devnet.example/submit"
    monkeypatch.setattr(containment, "ALLOWED_TESTNET_ENDPOINTS", frozenset({endpoint}))
    target = TestnetTarget("devnet", endpoint)
    assert guard_target(target) is target
    assert audit_log()[-1].permitted is True


def test_unknown_target_type_refused() -> None:
    with pytest.raises(ContainmentError, match="unknown target type"):
        guard_target("https://api.mainnet.example")  # type: ignore[arg-type]
