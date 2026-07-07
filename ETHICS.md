# Ethics and Responsible Disclosure

The legitimacy of this project rests entirely on the rules below. They are
non-negotiable and take precedence over any convenience.

## Hard rules

1. **Never target a live production network for real reward.** Doing so is
   fraud/theft regardless of research intent, and would make the work
   unpublishable and potentially illegal.
2. **Testnets, self-owned reference verifiers, and local models only.** No token
   of real value is ever extracted. The containment guard enforces this in code.
3. **No harm to honest participants** and no degradation of any real network's
   service.
4. **Responsible disclosure.** Any real network whose *public specification*
   informs a reference verifier here is notified through its security or
   bug-bounty channel, with enough detail to reproduce and fix, and a reasonable
   timeline agreed, before or coordinated with publication.

## Disclosure process

1. Identify affected networks and their security-contact / bug-bounty channels.
2. Share findings privately first, with reproduction detail.
3. Agree a reasonable timeline before public release.
4. Where useful, generalise or lightly redact the most operational details in the
   public paper while keeping the scientific contribution intact.

## Institutional and legal notes

- Confirm whether DKTE Society's Textile & Engineering Institute requires an
  ethics / IRB-style review for this security research, and follow it.
- Computer-fraud and unauthorised-access laws apply to live systems. The
  containment rules above are what keep this work on the right side of them.
- A written record of the ethical scope is kept alongside the results.

## Honesty controls

- Every result is labelled as **testnet**, **self-hosted verifier**, or
  **simulated** — never implying a live-network compromise that did not happen.
- Negative results (attacks that fail against a defense) are reported with equal
  weight; they show which designs are robust.
- Raw logs are retained and the setup is reproducible so claims can be checked
  independently.
