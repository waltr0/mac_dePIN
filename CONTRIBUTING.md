# Contributing

Thanks for your interest in this research artifact. It is a **containment-first**
study of software-only proof-of-physical-work forgery in DePIN networks. Please
read [`SCOPE.md`](SCOPE.md) and [`ETHICS.md`](ETHICS.md) before contributing — the
ethical boundary is non-negotiable and enforced in code.

## Ground rules

- **No live-network capability.** There is deliberately no network client, no
  submission path, and no reward integration. Contributions must not add one.
  Every contained adversary model resolves its target through
  `containment.guard_target`; keep it that way.
- **Determinism.** No wall-clock time or randomness may leak into a reported
  number. Inputs are sorted, results are frozen dataclasses, and the three
  tables must regenerate bit-for-bit.
- **Source-grounded thresholds.** New verifier parameters must cite a primary
  public source, as the existing ones do.

## Development setup

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install
```

## The gate (must be green before opening a PR)

```bash
ruff check depin_popw tests      # lint
mypy depin_popw                  # strict type check
pytest                           # full suite
pytest --cov=depin_popw --cov-report=term-missing   # with coverage
```

CI runs the same gate on Python 3.10–3.13 (Linux and macOS).

## Changing measured behaviour

If a change is *intended* to move a number in one of the three tables, say so
explicitly in the PR description and update the tables shown in `README.md`. If a
change is **not** meant to alter results (a refactor, a docs fix, a new test),
confirm the tables are unchanged:

```bash
python -m depin_popw measure > before.txt   # on main
# ... make your change ...
python -m depin_popw measure > after.txt
diff before.txt after.txt                    # expect no difference
```

## Adding a proof category or detector

The verifiers share a uniform `Verdict` model and the `aggregate_decision` rule;
new verifiers should reuse both so the harness can compare categories on equal
terms. Signed proof models should serialize via `serialization.canonical_json`.
Deterministic test data belongs in `synthetic.py` (shared) or the relevant
generator module.
