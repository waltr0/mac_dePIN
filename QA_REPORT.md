# QA Report — Adversarial Test Pass

This report documents a genuine adversarial QA pass over the `depin_popw`
codebase. The goal was not to confirm the happy path (the existing suite already
does that) but to actively hunt for defects by feeding each subsystem hostile and
degenerate input. The governing principle: a security component — a verifier or a
detector — must **reject or abstain, never crash**, on attacker-controlled data,
because a crash on a crafted proof is a denial-of-service vector.

## Method

Each subsystem was probed directly with inputs a normal test would not supply:
values at mathematical singularities, out-of-range and non-finite numbers,
empty and degenerate collections, and pathological configurations. Anything that
raised an exception (rather than returning a verdict or abstaining) was recorded
as a finding, reproduced, fixed, and pinned with a regression test. One behaviour
that raised turned out to be *correct* and was pinned as a confirmation test
rather than changed.

## Findings

Six genuine defects were found and fixed. All were crashes on hostile or
degenerate input.

| # | severity | component | trigger | fix |
|---|---|---|---|---|
| 1 | medium | `EnvironmentalSensingVerifier.verify` | temperature −243.04 °C (Magnus pole) with valid humidity → `ZeroDivisionError` | skip out-of-range temperatures in the cross-variable check (bounds already rejects them) |
| 2 | medium | `magnus_dew_point` | temperature −243.04 °C → `ZeroDivisionError` (root cause of #1; also a public utility) | clamp temperature to a wide interior range so the formula is total; in-range values unchanged |
| 3 | low | `free_space_path_loss_db` | distance ≤ 0 → `ValueError: math domain error` | floor distance and frequency to a tiny positive value so the function is total |
| 4 | low | `StatisticalCorpusDetector` (phase) | pathological config `min_devices=0` on an empty fleet → `ZeroDivisionError` | guard empty inputs before dividing; abstain |
| 5 | low | `economics.evaluate` | pathological config `proofs_per_day=0` → `ZeroDivisionError` | guard the divisor |
| 6 | medium | `StatisticalCorpusDetector.analyze` | `NaN` / `inf` in a device series → `ValueError` from `statistics.pstdev` | sanitize non-finite samples before analysis |

### Severity notes

- **Medium (#1, #2, #6)** — these crash a security component (the sensing
  verifier and the corpus detector) on input an adversary controls: a single
  crafted reading or a corpus containing a non-finite value. In a live setting
  that is a denial-of-service vector; here it is a correctness/robustness defect
  the artifact must not ship with.
- **Low (#3, #4, #5)** — these crash only on a caller programming error (a
  non-positive distance passed to a physics helper) or on a pathological
  configuration a normal user would not set (`min_devices=0`, `proofs_per_day=0`).
  Fixed for robustness so the public surface is total.

## Confirmed-correct behaviour

`guard_target(None)` raises `ContainmentError`. The probe flagged it because it
raised, but this is the intended default-deny behaviour — a `None` target is not
a permitted target. It was pinned with a regression test
(`test_guard_target_refuses_none`) rather than changed.

## Root-cause themes

Two themes account for all six defects, and both are now covered by tests:

1. **Un-guarded mathematical operations on out-of-domain input.** The Magnus
   formula, free-space path loss, and several ratios assumed physically-valid
   arguments. Adversarial or degenerate input reached them because the verifiers
   collect every check's result rather than short-circuiting on the first
   failure. The fixes make the math total and skip meaningless comparisons on
   already-invalid data.
2. **Non-finite and empty-collection edge cases.** `NaN`/`inf` values and empty
   fleets were not sanitized before statistics ran. The detector now drops
   non-finite samples and abstains on insufficient data.

## Test growth

The regression tests for this pass live in `tests/test_robustness.py`. The suite
grew from **75** to **88** tests. The full gate is green:

```
pytest        88 passed
mypy --strict success (16 source files)
ruff          all checks passed
```

## Scope and honesty

This pass targeted robustness (crash-safety on hostile input), which is the most
security-relevant failure mode for a verifier/detector. It is not a proof of
correctness of the verification *logic* — the fidelity of the reference
thresholds to real networks remains a separate, documented limitation (see
`README.md` and `SCOPE.md`), and the pre-submission literature re-run and DKTE
ethics review remain outstanding as noted in the project plan.
