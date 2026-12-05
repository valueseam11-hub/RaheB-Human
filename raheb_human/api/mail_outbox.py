"""Authenticated encryption helpers for the account email outbox."""
from __future__ import annotations

import base64
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _key() -> bytes:
    encoded = os.environ.get("RAHEB_MAIL_ENCRYPTION_KEY", "")
    try:
        key = base64.urlsafe_b64decode(encoded.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("RAHEB_MAIL_ENCRYPTION_KEY must be URL-safe base64 for 32 random bytes.") from exc
    if len(key) != 32:
        raise RuntimeError("RAHEB_MAIL_ENCRYPTION_KEY must decode to exactly 32 bytes.")
    return key


def encrypt_mail_payload(outbox_id: str, raw_token: str) -> str:
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, raw_token.encode("utf-8"), outbox_id.encode("utf-8"))
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_mail_payload(outbox_id: str, encrypted_payload: str) -> str:
    packed = base64.urlsafe_b64decode(encrypted_payload.encode("ascii"))
    if len(packed) < 12 + 16:
        raise ValueError("Encrypted mail payload is truncated.")
    return AESGCM(_key()).decrypt(packed[:12], packed[12:], outbox_id.encode("utf-8")).decode("utf-8")
