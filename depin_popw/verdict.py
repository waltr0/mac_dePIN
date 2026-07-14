"""Verdict data model shared by every reference verifier.

A verifier runs a fixed set of *checks*; each yields a :class:`CheckResult`. The
verifier aggregates them into a single :class:`Verdict` with an overall
:class:`Decision`. Keeping this uniform across categories (sensing, coverage,
location) is what lets the measurement harness compare them on equal terms.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

__all__ = ["Severity", "Decision", "CheckResult", "Verdict", "aggregate_decision"]


class Severity(Enum):
    """How disqualifying a failed check is.

    * ``CRITICAL`` -- identity / authenticity broken (e.g. bad signature).
    * ``MAJOR``    -- physically impossible or implausible data.
    * ``MINOR``    -- suspicious but not on its own disqualifying.

    CRITICAL and MAJOR both force REJECT; the distinction is retained so later
    analysis can say *which layer* caught a forgery. MINOR forces FLAG.
    """

    MINOR = "minor"
    MAJOR = "major"
    CRITICAL = "critical"


class Decision(Enum):
    """Overall outcome of verifying a proof."""

    ACCEPT = "accept"
    FLAG = "flag"
    REJECT = "reject"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single named check."""

    name: str
    passed: bool
    severity: Severity
    detail: str


@dataclass(frozen=True)
class Verdict:
    """Aggregate outcome: one decision plus every individual check result."""

    decision: Decision
    results: tuple[CheckResult, ...]

    @property
    def failed(self) -> tuple[CheckResult, ...]:
        """The subset of results that did not pass."""
        return tuple(r for r in self.results if not r.passed)

    def check(self, name: str) -> CheckResult:
        """Return the result of the named check, or raise ``KeyError``."""
        for r in self.results:
            if r.name == name:
                return r
        raise KeyError(name)


def aggregate_decision(results: Iterable[CheckResult]) -> Decision:
    """Fold individual check results into one overall :class:`Decision`.

    The rule is uniform across every reference verifier so the harness can
    compare categories on equal terms: any failed CRITICAL (identity/authenticity)
    or MAJOR (physically implausible) check forces REJECT; a failed MINOR check
    forces FLAG; otherwise ACCEPT.
    """
    failed = {r.severity for r in results if not r.passed}
    if Severity.CRITICAL in failed or Severity.MAJOR in failed:
        return Decision.REJECT
    if Severity.MINOR in failed:
        return Decision.FLAG
    return Decision.ACCEPT
