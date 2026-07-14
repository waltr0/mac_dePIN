"""The shared verdict-aggregation rule used by every reference verifier."""
from __future__ import annotations

from depin_popw.verdict import CheckResult, Decision, Severity, aggregate_decision


def _cr(passed: bool, severity: Severity) -> CheckResult:
    return CheckResult("check", passed, severity, "")


def test_all_pass_accepts() -> None:
    results = [_cr(True, Severity.CRITICAL), _cr(True, Severity.MAJOR), _cr(True, Severity.MINOR)]
    assert aggregate_decision(results) is Decision.ACCEPT


def test_empty_accepts() -> None:
    assert aggregate_decision([]) is Decision.ACCEPT


def test_failed_minor_flags() -> None:
    assert aggregate_decision([_cr(False, Severity.MINOR)]) is Decision.FLAG


def test_failed_major_rejects() -> None:
    assert aggregate_decision([_cr(False, Severity.MAJOR)]) is Decision.REJECT


def test_failed_critical_rejects() -> None:
    assert aggregate_decision([_cr(False, Severity.CRITICAL)]) is Decision.REJECT


def test_major_dominates_minor() -> None:
    results = [_cr(False, Severity.MINOR), _cr(False, Severity.MAJOR)]
    assert aggregate_decision(results) is Decision.REJECT
