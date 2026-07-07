"""Thin Ed25519 wrapper used to model DePIN device signing keys.

Real environmental-sensing and coverage networks sign device submissions with an
asymmetric key (Ed25519 / ECDSA). We use Ed25519 so the reference verifier's
signature check is faithful rather than a stand-in. The *strength* that a valid
signature confers depends on where the key lives -- see ``Attestation`` in
``proofs.py``; a software-held key proves possession only, which is exactly the
weakness the attestation-emulation attack class (built later) targets.
"""
from __future__ import annotations

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

__all__ = ["generate_keypair", "sign", "verify"]


def generate_keypair() -> tuple[str, str]:
    """Return ``(private_key_hex, public_key_hex)`` for a fresh Ed25519 key."""
    priv = Ed25519PrivateKey.generate()
    priv_hex = priv.private_bytes_raw().hex()
    pub_hex = priv.public_key().public_bytes_raw().hex()
    return priv_hex, pub_hex


def sign(private_key_hex: str, payload: bytes) -> str:
    """Sign ``payload`` with the given private key, returning a hex signature."""
    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    return priv.sign(payload).hex()


def verify(public_key_hex: str, payload: bytes, signature_hex: str) -> bool:
    """Return ``True`` iff ``signature_hex`` is a valid signature over ``payload``."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        pub.verify(bytes.fromhex(signature_hex), payload)
        return True
    except (InvalidSignature, ValueError):
        return False
