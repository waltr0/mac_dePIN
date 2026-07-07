"""Containment spine: the hard boundary on what any attack module may target.

Default-deny. A forgery / attack module (built in later stages) MUST resolve its
target through :func:`guard_target` before acting on it. Only two target classes
can ever pass:

* :class:`LocalVerifierTarget` -- an in-process reference verifier (always OK).
* :class:`TestnetTarget` -- a remote endpoint, and only if it is on the explicit
  testnet allow-list (empty by default) and matches no live-network deny-marker.

Everything else raises :class:`ContainmentError`. This module contains no attack
logic whatsoever; it exists so the ethical boundary is enforced in code, not just
promised in a document. Every decision is written to an in-memory audit trail.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

__all__ = [
    "ContainmentError",
    "LocalVerifierTarget",
    "TestnetTarget",
    "Target",
    "guard_target",
    "audit_log",
    "clear_audit_log",
    "ALLOWED_TESTNET_ENDPOINTS",
]


class ContainmentError(RuntimeError):
    """Raised when a target is not permitted by the containment policy."""


@dataclass(frozen=True)
class LocalVerifierTarget:
    """An in-process reference verifier. Always permitted."""

    name: str


@dataclass(frozen=True)
class TestnetTarget:
    """A remote testnet endpoint. Permitted only if explicitly allow-listed."""

    __test__ = False  # not a pytest test class despite the "Test" prefix

    name: str
    endpoint: str


Target = LocalVerifierTarget | TestnetTarget

# Explicit, curated allow-list of *testnet* endpoints. EMPTY by default: out of
# the box, no remote target is reachable at all. Testnet (never mainnet) endpoints
# are added here deliberately and under review.
ALLOWED_TESTNET_ENDPOINTS: frozenset[str] = frozenset()

# Defense-in-depth. Even if a live endpoint is mistakenly added to the allow-list,
# any endpoint whose (lower-cased) URL contains one of these substrings is refused.
_DENY_MARKERS: tuple[str, ...] = (
    "mainnet",
    "production",
    "-prod",
    ".prod",
    "prod.",
)


@dataclass(frozen=True)
class AuditEntry:
    """A single, immutable record of a containment decision."""

    ts: float
    target: str
    permitted: bool
    reason: str


_AUDIT_LOG: list[AuditEntry] = []


def audit_log() -> list[AuditEntry]:
    """Return a copy of the containment audit trail (newest last)."""
    return list(_AUDIT_LOG)


def clear_audit_log() -> None:
    """Reset the audit trail. Intended for tests only."""
    _AUDIT_LOG.clear()


def _record(target: str, permitted: bool, reason: str) -> None:
    _AUDIT_LOG.append(
        AuditEntry(ts=time.time(), target=target, permitted=permitted, reason=reason)
    )


def guard_target(target: Target) -> Target:
    """Return ``target`` if the containment policy permits it, else raise.

    Every attack / forgery module in later stages must route its target through
    this function before doing anything with it. There is no bypass.
    """
    if isinstance(target, LocalVerifierTarget):
        _record(f"local:{target.name}", True, "in-process reference verifier")
        return target

    if isinstance(target, TestnetTarget):
        endpoint_l = target.endpoint.strip().lower()
        marker = next((m for m in _DENY_MARKERS if m in endpoint_l), None)
        if marker is not None:
            _record(target.endpoint, False, f"deny-marker {marker!r}")
            raise ContainmentError(
                f"refusing target {target.endpoint!r}: matches live-network "
                f"deny-marker {marker!r}"
            )
        if target.endpoint not in ALLOWED_TESTNET_ENDPOINTS:
            _record(target.endpoint, False, "not on testnet allow-list")
            raise ContainmentError(
                f"refusing target {target.endpoint!r}: not on the testnet allow-list"
            )
        _record(target.endpoint, True, "allow-listed testnet")
        return target

    _record(repr(target), False, "unknown target type")
    raise ContainmentError(f"refusing unknown target type: {type(target)!r}")
