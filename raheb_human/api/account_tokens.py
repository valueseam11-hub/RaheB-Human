"""Secure primitives for one-time account action tokens.

This module deliberately does not send email or activate public registration.
Callers must persist only the returned digest, deliver the raw token through an
approved mail provider, and redeem it with an atomic conditional UPDATE.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Final

TOKEN_BYTES: Final = 32
PURPOSES: Final = frozenset({"email_verification", "password_reset"})
DEFAULT_TTLS: Final = {
    "email_verification": timedelta(hours=24),
    "password_reset": timedelta(minutes=30),
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_account_token(purpose: str, pepper: str, *, now: datetime | None = None,
                         ttl: timedelta | None = None) -> tuple[str, str, datetime]:
    """Return (raw bearer token, keyed digest, expiry); persist only the digest."""
    if purpose not in PURPOSES:
        raise ValueError("Unsupported account-token purpose")
    if not isinstance(pepper, str) or len(pepper) < 32:
        raise ValueError("A high-entropy token pepper of at least 32 characters is required")
    issued_at = now or utc_now()
    if issued_at.tzinfo is None or issued_at.utcoffset() is None:
        raise ValueError("Token timestamps must be timezone-aware")
    lifetime = ttl if ttl is not None else DEFAULT_TTLS[purpose]
    if lifetime <= timedelta(0) or lifetime > timedelta(days=2):
        raise ValueError("Token lifetime must be positive and no longer than 48 hours")
    raw = secrets.token_urlsafe(TOKEN_BYTES)
    return raw, account_token_digest(raw, purpose, pepper), issued_at + lifetime


def account_token_digest(raw_token: str, purpose: str, pepper: str) -> str:
    """Purpose-bound HMAC digest; raw bearer tokens must never be stored."""
    if purpose not in PURPOSES:
        raise ValueError("Unsupported account-token purpose")
    if not isinstance(pepper, str) or len(pepper) < 32:
        raise ValueError("A high-entropy token pepper of at least 32 characters is required")
    if not isinstance(raw_token, str) or not raw_token or len(raw_token) > 256:
        raise ValueError("Invalid account token")
    message = purpose.encode("ascii") + b":" + raw_token.encode("utf-8")
    return hmac.new(pepper.encode("utf-8"), message, hashlib.sha256).hexdigest()


def token_is_usable(*, expires_at: datetime, consumed_at: datetime | None,
                    invalidated_at: datetime | None, now: datetime | None = None) -> bool:
    """Check token state; callers must still consume it atomically in the database."""
    current = now or utc_now()
    for value in (expires_at, current, consumed_at, invalidated_at):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Token timestamps must be timezone-aware")
    return consumed_at is None and invalidated_at is None and expires_at > current


def consume_account_token(con, raw_token: str, purpose: str, pepper: str,
                          *, now: datetime | None = None) -> str | None:
    """Atomically consume one valid token and return its user ID, or None.

    The conditional UPDATE is the single-use boundary under concurrent requests.
    The connection must already be inside a transaction.
    """
    current = now or utc_now()
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("Token timestamps must be timezone-aware")
    digest = account_token_digest(raw_token, purpose, pepper)
    row = con.execute(
        """UPDATE account_action_tokens
           SET consumed_at=?
           WHERE token_digest=? AND purpose=? AND consumed_at IS NULL
             AND invalidated_at IS NULL AND expires_at>?
           RETURNING user_id""",
        (current.isoformat(), digest, purpose, current.isoformat()),
    ).fetchone()
    return row["user_id"] if row else None
