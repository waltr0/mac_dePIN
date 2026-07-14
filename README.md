# depin-popw-forgery

A **containment-first research artifact** for a cross-category measurement study
of software-only **proof-of-physical-work (PoPW) forgery** in Decentralized
Physical Infrastructure Networks (DePIN). It models the *defender* — reference
verifiers reconstructed from public verification patterns — and, in later
stages, forgery modules that only ever attack those in-process verifiers or
allow-listed testnets. **It is not a spoofing tool and cannot target live
networks.** See [`SCOPE.md`](SCOPE.md) and [`ETHICS.md`](ETHICS.md).

## Contribution (what the paper claims)

The first cross-category, adversarial, **measurement-driven** taxonomy of
software-only PoPW forgery, with a tested defense matrix and an attack-economics
model — framed as the observation that a DePIN "physical layer" is an oracle, and
physicality confers no security by itself. The contribution is the unified
treatment and the measurements, not any individual forgery technique (each of
which has adjacent prior art the paper cites).

## Quickstart (macOS / Linux)

Requires Python 3.10+ (macOS: `brew install python` or python.org). Clone and run:

```bash
git clone https://github.com/waltr0/mac_dePIN.git
cd mac_dePIN
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python -m depin_popw selftest        # per-proof + corpus self-test
python -m depin_popw measure         # the three measurement tables
python -m depin_popw measure --json  # ...the same tables as machine-readable JSON
pytest                               # the full test suite (119 tests)
```

Or, once installed, the console scripts `depin-popw` (unified),
`depin-popw-selftest`, and `depin-popw-measure` do the same. Everything runs
locally against the reference verifiers built into the package — **the tool
never contacts any live network** (see `SCOPE.md` / `ETHICS.md`).

`measure` accepts `--table {forgeability,countermeasures,economics,all}` and
`--json`; `selftest` accepts `--json`. The JSON output makes the three tables
easy to diff, archive, or assert on in CI.

## Status — v0.1.0 (adversarial QA pass complete)

An adversarial QA pass hunted for crash-on-hostile-input defects across every
subsystem; it found and fixed **six genuine defects** (all crashes on malformed
or degenerate input), each pinned with a regression test — see `QA_REPORT.md`.
Delivered:

- **Containment spine** (`containment.py`), **three reference verifiers**
  (`sensing.py`, `coverage.py`, `location.py`), **corpus detectors**
  (`detectors.py`), **contained adversary models** (`models.py`),
  **countermeasures** (`defenses.py`), and **genuine baselines**
  (`baselines.py`) — as in Stage 5.
- **Attack-economics model** (`economics.py`) — for each measured strategy,
  reward-before-detection vs cost-to-produce-and-sustain, and how the incentive
  ratio moves once a defence forces the forger to pay for a real anchor. All
  parameters are illustrative and tunable — **not** any real network's figures.
- **Measurement harness** (`harness.py`) — now emits three tables: forgeability,
  the countermeasure matrix, and the economics.
- **Adversarial robustness** — verifiers and detectors reject or abstain (never
  crash) on hostile input; six defects found and fixed with regression tests.
- **Determinism** throughout; **119 tests**; `mypy --strict` and `ruff` clean;
  verified installable from a clean checkout on macOS / Linux; CI on Python
  3.10–3.13.

### Measured forgeability (`python -m depin_popw measure`)

| category | adversary | per-proof | corpus | caught / fired |
|---|---|---|---|---|
| sensing | naive_synthetic | REJECT | – | cross_variable |
| sensing | physics_aware | ACCEPT | – | *(passes)* |
| sensing | cloned_fleet | ACCEPT | FLAGGED | phase_uniformity, fingerprint_homogeneity |
| sensing | diverse_fleet | ACCEPT | clean | *(none)* |
| coverage | fabricated_witnesses | REJECT | – | rssi_fspl, witness_count |
| coverage | sybil_colocated | FLAG | – | witness_placement |
| coverage | sybil_dispersed | ACCEPT | – | *(passes)* |
| location | teleport | REJECT | – | speed_plausibility |
| location | plausible_track | ACCEPT | – | *(passes)* |

The story the paper tells: cheap forgeries fall to cheap checks; a physics-aware
single proof passes per-proof verification (which is therefore insufficient);
naive fleets are caught by population statistics; a fleet that models device
diversity evades them (an honest limit of corpus detection); and the residual
barriers — physical dispersion for coverage, hardware heterogeneity for fleets —
are matters of **cost, not cryptography**. Physicality confers no security by
itself.

### Closing the open cells (`python -m depin_popw measure`)

Each cell left open above is closed by adding an *anchor the forger does not
control* — and each anchor has a measured cost (no false positive on the genuine
baseline, but a real cost on honest deployments in general):

| open cell | defence | catches | genuine FP | cost |
|---|---|---|---|---|
| sensing/physics_aware | external_reference | yes | no | false-flags genuine microclimates |
| sensing/physics_aware | attestation | yes | no | excludes permissionless software-only devices |
| sensing/diverse_fleet | fleet_reference | yes | no | false-flags an unmodelled microclimate |
| sensing/diverse_fleet | attestation | yes | no | excludes permissionless software-only devices |
| coverage/sybil_dispersed | independent_witness_attestation | yes | no | sparse areas cannot reach quorum |
| coverage/sybil_dispersed | attestation | yes | no | excludes permissionless software-only devices |
| location/plausible_track | copresence_witnessing | yes | no | needs witnessing infrastructure |
| location/plausible_track | attestation | yes | no | cannot prove an attested unit's *position* |

The defences confirm the thesis from the other side: every effective one adds
external anchoring at a real cost, and each is itself evadable by a forger who
pays that cost (obtains the real field, attested hardware, or physical
presence). Location is the hardest — position has no internal physical
constraint, so only external co-presence anchors it, and device attestation
alone does not.

### The number that matters: is it *profitable*? (illustrative parameters)

Forgeability is not the decision variable — profitability is. Under illustrative,
tunable parameters (**not** any real network's figures), the incentive ratio
(reward per node ÷ cost per node) tells the real story:

| strategy | nodes | ×cheap | net (cheap) | ×real anchor | ×key-attest | reading |
|---|---|---|---|---|---|---|
| naive_synthetic | 1 | 0.1 | −51 | 0.00 | 0.00 | caught per-proof → loss |
| physics_aware | 1 | 39 | +211 | **0.85** | **1.73** | profitable cheap; real anchor defeats it; key-attest insufficient |
| cloned_fleet | 10 | 20 | −181 | 0.13 | 0.28 | earns ~14 d then caught → loss after slashing |
| diverse_fleet | 10 | 39 | +2105 | **0.85** | **1.73** | evades all data-layer defence; only real-cost anchor defeats it |
| sybil_dispersed | 4 | **0.85** | −154 | 0.85 | 1.73 | **self-defeating with no check** — dispersion cost > reward |
| plausible_track | 1 | 39 | +211 | 0.85 | 1.73 | real presence defeats it; attestation can't prove position |

Three findings the numbers make concrete:

1. **Security reduces to economics.** The residual barrier in every open cell is
   the cost of the real physical thing the proof represents. When reward per node
   is below that cost (×real anchor < 1), forgery is self-defeating; above it, no
   check protects the network.
2. **Key attestation is insufficient for data/position forgery** (×key-attest >
   1 everywhere): an attested key does not stop the device's owner from signing
   fabricated data or a spoofed position. Only sealing the *measurement* to real
   cost does.
3. **Coverage can be self-defending** (`sybil_dispersed`, ×cheap 0.85): real
   dispersion cost alone can exceed reward with no cryptographic check — cost,
   not cryptography — while detection's economic value elsewhere is that it
   enables slashing (`cloned_fleet` turns net-negative only via the penalty).

## Source grounding (fidelity)

| verifier | key thresholds | source |
|---|---|---|
| coverage | max witness distance 100 km; N=4 witnesses; ~300 m spacing | Helium HIP-58, HIP-15 |
| coverage | RSSI ≤ free-space path loss; SNR ceiling `16.204·e^(−0.086·d)−2` | Helium HIP-66, miner #618 |
| location | ~4.9 m open-sky accuracy; HDOP ≤2 survey / ≤3 mapping | gps.gov; GNSS practice |
| location | vehicle speed / acceleration limits | vehicle physics |
| sensing | physical ranges; Magnus dew-point; rate-of-change | atmospheric physics |

## Categories (trio)

1. Environmental sensing — **done**
2. Wireless coverage — **done**
3. Location / mapping — **done**

## Roadmap

The software artifact is complete: verifier trio, corpus detectors, contained
adversary models, the measurement harness, the countermeasure matrix, the attack
economics, and an adversarial QA pass. What remains is authorship, not code:
assembling the three tables into the IEEE draft, the pre-submission literature
re-run, responsible disclosure to the networks whose public specs informed the
reference verifiers, and the DKTE ethics review. The macOS/Apple-Silicon VM
fan-out for the Sybil (Class C) study is a documented reference environment, not
a dependency.

## Development checks

```bash
pytest                       # 119 tests
mypy depin_popw              # strict type check
ruff check depin_popw tests  # lint
```

Or install the pre-commit hooks (`pre-commit install`) to run ruff and
`mypy --strict` on every commit — the same gate CI enforces.
