# Scope

This repository is a **containment-first research artifact** for an academic
measurement study of how software-only clients can satisfy weak
proof-of-physical-work (PoPW) verifiers in Decentralized Physical Infrastructure
Networks (DePIN). Its purpose is to produce evidence and defenses for a paper —
not a tool anyone runs against a live network.

## What this repository is

- **Reference verifiers** that model, from public verification patterns, the
  checks a DePIN network runs on submitted proofs. These are the *defender*, and
  they are the only targets the study's later forgery modules attack.
- A **measurement harness** (later stages) that quantifies, against those
  reference verifiers and permitted testnets, how forgeable each proof type is,
  how detectable, at what cost, and with what economic incentive.
- A **defense analysis** (later stages) that tests which countermeasures actually
  hold.

## What this repository is NOT

- It is **not** a distributable spoofing or reward-farming tool.
- It is **not** a client for any named live DePIN network.
- It **cannot** target production reward systems. The containment guard
  (`depin_popw/containment.py`) is default-deny: only an in-process reference
  verifier or an explicitly allow-listed **testnet** endpoint can ever be a
  target, and any endpoint bearing a live-network marker is refused outright.
  The allow-list ships **empty**.

## The containment rule (non-negotiable)

Every forgery / attack module added in later stages **must** resolve its target
through `guard_target()` before acting. There is no bypass. Testnets, self-owned
reference verifiers, and local models only. No token of real value is ever
extracted. See `ETHICS.md`.
