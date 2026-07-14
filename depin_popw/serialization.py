"""Canonical, byte-stable serialization for signed proof payloads.

Every signed proof (a sensor reading, a beacon, a witness report, a GPS fix)
must serialize the *same fields* to the *same bytes* for signing and for
re-verification, or the signature check would spuriously fail. Centralising the
rule here -- sorted keys, compact separators, UTF-8 -- guarantees that byte
stability and removes the near-identical ``json.dumps`` call that was previously
copy-pasted into every proof model's ``signed_payload``.
"""
from __future__ import annotations

import json
from typing import Any

__all__ = ["canonical_json"]


def canonical_json(payload: dict[str, Any]) -> bytes:
    """Serialize ``payload`` to canonical, byte-stable JSON bytes.

    Sorted keys and compact separators guarantee identical bytes are produced
    for signing and for verification regardless of insertion order.
    """
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
