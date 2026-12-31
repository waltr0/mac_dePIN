# depin-popw-forgery

A **containment-first research artifact** for a cross-category measurement study
of software-only **proof-of-physical-work (PoPW) forgery** in Decentralized
Physical Infrastructure Networks (DePIN). It models the *defender* — reference
verifiers reconstructed from public verification patterns — and, in later
stages, forgery modules that only ever attack those in-process verifiers or
allow-listed testnets. **It is not a spoofing tool and cannot target live
networks.** See [`SCOPE.md`](SCOPE.md) and [`ETHICS.md`](ETHICS.md).

## Research paper

**Software forgery and the economics of proof of physical work in DePIN**

[Two traffic settings](research/transfer) · [Paired comparison](research/paired) · [Earlier working paper (PDF)](research/validation/paper.pdf) · [External benchmarks and audit](research/validation) · [Original scenario accounts](research/depin) · [Original model revision](https://github.com/waltr0/mac_dePIN/tree/13c8a48fd4da5598f0613d73fe750e4af7430471)

**Can software claims pass, and can the claimant make a profit?** Four of nine signed synthetic cases passed the applicable checks. Three of six accounts were profitable under the assigned costs. No account was profitable under a common physical deployment charge. These are model balances.

**How reliable are the checks?** On external VeReMi NextGen test data, the motion checks challenged 296 of 884 labelled windows and 7 of 3,544 negative windows. The 4,428 windows represent 1,476 simulated senders under three conditions. Separate calculations reproduced every motion decision. A passing motion check gives limited evidence of actual presence.

The field checks cover 5,101 vehicle windows, 2,647 radio links and 17,309 paired station hours. The comparison identified one temperature rounding error, now fixed. Only the vehicle simulation has external misconduct labels. The field data test physical checks and measurement agreement. They cannot establish full protocol accuracy, witness independence or realised returns.

**Do additional checks help?** Adding acceleration to speed caught one more positive and raised four more false alarms. A comparison rule from prior work, adapted to whole windows, challenged the same number of positives as the joint rule at its middle setting. The rules disagreed on 18 windows. On the same 1,371 sender groups, extending observation from six to twelve fixes added two detections and three false alarms. [See the paired counts, uncertainty intervals and reconstruction steps](research/paired).

**Do the results transfer?** We repeated all ten motion checks on 3,246 windows from 1,082 simulated sender groups at 07:00. The joint rule challenged 216 of 640 marked windows and 12 of 2,606 unmarked windows. The earlier and later runs differ in duration and traffic. [Compare the settings, paired decisions and error costs](research/transfer).

To audit the archives offline with the Python standard library, run the following commands from the repository root.

~~~sh
python research/transfer/audit.py
python research/paired/check.py
python research/validation/report.py --verify
python research/depin/verify_counts.py
~~~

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
pytest                               # core and archive tests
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
- **Economic model** (`economics.py`) with illustrative reward, expense and penalty assumptions. The cost comparisons hold eligibility fixed.
- **Measurement harness** (`harness.py`) — now emits three tables: forgeability,
  the countermeasure matrix, and the economics.
- **Adversarial robustness** — verifiers and detectors reject or abstain (never
  crash) on hostile input; six defects found and fixed with regression tests.
- **Determinism** throughout; **core and archive tests**; `mypy --strict` and `ruff` clean;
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

The reference scenarios separate verification outcomes from the costs assigned to participants. The [study tables](research/depin) document the financial assumptions and counterfactuals.

### Additional controls on paired synthetic examples

Each control challenged the corresponding false case and admitted its genuine example. Four cases appear twice. The final column lists possible limitations to investigate in field studies.

| case | control | challenged | genuine flagged | potential limitation |
|---|---|---|---|---|
| sensing/physics_aware | external_reference | yes | no | false-flags genuine microclimates |
| sensing/physics_aware | attestation | yes | no | excludes permissionless software-only devices |
| sensing/diverse_fleet | fleet_reference | yes | no | false-flags an unmodelled microclimate |
| sensing/diverse_fleet | attestation | yes | no | excludes permissionless software-only devices |
| coverage/sybil_dispersed | independent_witness_attestation | yes | no | sparse areas cannot reach quorum |
| coverage/sybil_dispersed | attestation | yes | no | excludes permissionless software-only devices |
| location/plausible_track | copresence_witnessing | yes | no | needs witnessing infrastructure |
| location/plausible_track | attestation | yes | no | cannot prove an attested unit's *position* |

A credential can establish a property of a device. Ownership, service delivery and the cost of obtaining the credential require separate evidence. The external evaluation identifies which checks the archived data can support.

### Economic comparison

The study uses illustrative units. Under the assigned expenses, three of six profiles had a positive balance. When every profile bore the full physical cost, none did. In the coverage case, replacing the equipment expense changed the sign of the balance without changing the verification decision.

Compare the [scenario accounts](research/depin/accounting.csv) with the [participation comparison](research/depin/participation.csv). In the latter, both participants had the same receipts and costs. The balance for each was −38.5 units over 90 days when the entire setup cost fell in one period. Spreading setup over two periods raised both balances to 86.5 units per period.

These calculations illustrate how the cost assumptions affect both sides of the comparison. The examples do not establish that a deployed incentive scheme deters abuse.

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

## Scope

The revised study uses signed synthetic scenarios, a separately labelled simulation and public field archives. All evaluation is offline. The original development roadmap also listed a literature update, responsible disclosure and a DKTE ethics review. No completion of those steps or institutional approval is implied here. See [ETHICS.md](ETHICS.md) and [SCOPE.md](SCOPE.md) for the project boundaries.

## Development checks

```bash
pytest                       # core and archive tests
mypy depin_popw              # strict type check
ruff check depin_popw tests  # lint
```

Or install the pre-commit hooks (`pre-commit install`) to run ruff and
`mypy --strict` on every commit — the same gate CI enforces.
