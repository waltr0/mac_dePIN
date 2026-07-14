# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

A code-quality, performance, and packaging pass. **No measured result changed:**
the forgeability, countermeasure, and attack-economics tables regenerate
byte-for-byte identically, and containment semantics are untouched.

### Added

- Unified command-line entry point `python -m depin_popw <selftest|measure>`
  (and a `depin-popw` console script), which avoids the `runpy` re-import
  warning emitted by `python -m depin_popw.harness`.
- `--json` machine-readable output for both `measure` and `selftest`, plus
  `--table {forgeability,countermeasures,economics,all}` selection for `measure`.
  CLI entry points now return meaningful process exit codes.
- Public helpers `verdict.aggregate_decision`, `serialization.canonical_json`,
  and `harness.tables_as_dict`; a shared `synthetic` module of deterministic
  data-generation primitives.
- GitHub Actions CI (ruff + mypy `--strict` + pytest across Python 3.10–3.13 on
  Linux and macOS), a `.pre-commit-config.yaml`, and `CONTRIBUTING.md`.
- Additional tests covering the shared helpers and the CLI/JSON surfaces
  (the suite grew from 88 to 119 tests).
- Richer packaging metadata: PyPI classifiers, project URLs, and coverage config.

### Changed

- De-duplicated the verdict-aggregation rule (previously copy-pasted into all
  three verifiers) into `verdict.aggregate_decision`.
- De-duplicated the canonical JSON serialization of every signed proof into
  `serialization.canonical_json`; removed function-local `import json`.
- Centralised the deployment constants, the seeded pseudo-noise, and the sensor
  quantization shared by `models.py` and `baselines.py` into `synthetic.py`;
  removed the duplicate Magnus dew-point implementation from `baselines.py`.
- `harness.run_economics()` now accepts pre-computed outcomes so the measurement
  battery runs **once** per invocation instead of twice.
- Added `slots=True` to the frequently-instantiated frozen data models.

## [0.1.0]

- Containment spine, three reference verifiers (sensing, coverage, location),
  corpus-level statistical detectors, contained adversary models,
  countermeasures, genuine baselines, the attack-economics model, and the
  measurement harness emitting the three tables.
- Adversarial QA pass: six crash-on-hostile-input defects found and fixed, each
  pinned with a regression test (see `QA_REPORT.md`).
- Deterministic, typed (`mypy --strict`), and `ruff`-clean.
