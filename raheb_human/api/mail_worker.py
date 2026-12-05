"""Durable account email outbox worker.

Run as a separate process with the restricted runtime database identity.
The worker leases one row atomically, decrypts only in memory, and clears
recipient/payload after successful delivery. Failures are retried with bounded
exponential backoff; terminal failures invalidate the corresponding token.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import os
import secrets
import time
from datetime import timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import app as api
from .account_tokens import account_token_digest


MAX_ATTEMPTS = 8
LEASE = timedelta(minutes=2)


def _key() -> bytes:
    encoded = os.environ.get("RAHEB_MAIL_ENCRYPTION_KEY", "")
    try:
        key = base64.urlsafe_b64decode(encoded.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("RAHEB_MAIL_ENCRYPTION_KEY must be URL-safe base64 for 32 random bytes.") from exc
    if len(key) != 32:
        raise RuntimeError("RAHEB_MAIL_ENCRYPTION_KEY must decode to exactly 32 bytes.")
    return key


def decrypt_payload(outbox_id: str, encrypted_payload: str) -> str:
    packed = base64.urlsafe_b64decode(encrypted_payload.encode("ascii"))
    if len(packed) < 12 + 16:
        raise ValueError("Encrypted mail payload is truncated.")
    return AESGCM(_key()).decrypt(packed[:12], packed[12:], outbox_id.encode("utf-8")).decode("utf-8")


def claim_one():
    now = api.utcnow()
    now_text = now.isoformat()
    lease_until = (now + LEASE).isoformat()
    lock_token = secrets.token_urlsafe(24)
    with api.db() as con:
        row = con.execute(
            """SELECT id FROM account_email_outbox
               WHERE sent_at IS NULL AND failed_at IS NULL AND available_at<=?
                 AND (locked_until IS NULL OR locked_until<=?)
               ORDER BY created_at,id LIMIT 1""",
            (now_text, now_text),
        ).fetchone()
        if not row:
            return None
        claimed = con.execute(
            """UPDATE account_email_outbox
               SET locked_until=?,lock_token=?
               WHERE id=? AND sent_at IS NULL AND failed_at IS NULL
                 AND (locked_until IS NULL OR locked_until<=?)
               RETURNING id,recipient,encrypted_payload,purpose,attempts,lock_token""",
            (lease_until, lock_token, row["id"], now_text),
        ).fetchone()
        if not claimed:
            return None
        return dict(claimed)


def _finish_success(item):
    with api.db() as con:
        con.execute(
            """UPDATE account_email_outbox
               SET sent_at=?,recipient='',encrypted_payload='',locked_until=NULL,
                   lock_token=NULL,last_error=NULL
               WHERE id=? AND lock_token=? AND sent_at IS NULL""",
            (api.iso_now(), item["id"], item["lock_token"]),
        )


def _finish_failure(item, error: Exception):
    attempts = int(item["attempts"]) + 1
    terminal = attempts >= MAX_ATTEMPTS
    now = api.utcnow()
    delay = min(60 * (2 ** min(attempts, 8)), 6 * 60 * 60)
    next_at = (now + timedelta(seconds=delay)).isoformat()
    safe_error = type(error).__name__[:80]
    with api.db() as con:
        con.execute(
            """UPDATE account_email_outbox
               SET attempts=?,available_at=?,failed_at=?,last_error=?,
                   locked_until=NULL,lock_token=NULL,
                   recipient=CASE WHEN ? THEN '' ELSE recipient END,
                   encrypted_payload=CASE WHEN ? THEN '' ELSE encrypted_payload END
               WHERE id=? AND lock_token=? AND sent_at IS NULL""",
            (attempts, next_at, now.isoformat() if terminal else None, safe_error,
             terminal, terminal, item["id"], item["lock_token"]),
        )
        if terminal and item["purpose"] == "password_reset":
            # The worker still has the token only in memory; caller supplies digest
            # below through the item to avoid persisting bearer material.
            digest = item.get("token_digest")
            if digest:
                con.execute(
                    "UPDATE account_action_tokens SET invalidated_at=? WHERE token_digest=? AND consumed_at IS NULL",
                    (now.isoformat(), digest),
                )


def process_one() -> bool:
    item = claim_one()
    if not item:
        return False
    try:
        raw_token = decrypt_payload(item["id"], item["encrypted_payload"])
        item["lock_token"] = item.pop("lock_token", None)
        # Digest is safe to keep in memory and is used only for terminal invalidation.
        item["token_digest"] = account_token_digest(
            raw_token, item["purpose"], os.environ.get("RAHEB_ACCOUNT_TOKEN_PEPPER", "")
        )
        api._send_password_reset_email(item["recipient"], raw_token)
        _finish_success(item)
    except Exception as exc:
        _finish_failure(item, exc)
    return True


def main():
    parser = argparse.ArgumentParser(description="Process RaheB Human account email outbox.")
    parser.add_argument("--once", action="store_true", help="Process at most one message and exit.")
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    args = parser.parse_args()
    if args.poll_seconds < 0.25 or args.poll_seconds > 60:
        parser.error("--poll-seconds must be between 0.25 and 60.")
    _key()  # Fail closed before polling if encryption is misconfigured.
    while True:
        worked = process_one()
        if args.once:
            return
        if not worked:
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
