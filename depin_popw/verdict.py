"""Verdict data model shared by every reference verifier.

A verifier runs a fixed set of *checks*; each yields a :class:`CheckResult`. The
verifier aggregates them into a single :class:`Verdict` with an overall
:class:`Decision`. Keeping this uniform across categories (sensing, coverage,
location) is what lets the measurement harness compare them on equal terms.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

__all__ = ["Severity", "Decision", "CheckResult", "Verdict"]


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
