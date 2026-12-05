import unittest
import sqlite3
from datetime import datetime, timedelta, timezone

from raheb_human.api.account_tokens import (
    account_token_digest, consume_account_token, create_account_token, token_is_usable,
)

PEPPER = "test-only-account-token-pepper-0123456789"
NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


class AccountTokenPrimitiveTests(unittest.TestCase):
    def test_creation_returns_bearer_digest_and_expiry_without_persisting_raw(self):
        raw, digest, expiry = create_account_token("password_reset", PEPPER, now=NOW)
        self.assertTrue(raw)
        self.assertEqual(len(digest), 64)
        self.assertNotEqual(raw, digest)
        self.assertEqual(expiry, NOW + timedelta(minutes=30))

    def test_digest_is_keyed_and_purpose_bound(self):
        raw = "opaque-token"
        first = account_token_digest(raw, "email_verification", PEPPER)
        self.assertNotEqual(first, account_token_digest(raw, "password_reset", PEPPER))
        self.assertNotEqual(first, account_token_digest(raw, "email_verification", PEPPER + "-different"))

    def test_unknown_purpose_and_weak_pepper_are_rejected(self):
        with self.assertRaises(ValueError):
            create_account_token("login", PEPPER, now=NOW)
        with self.assertRaises(ValueError):
            create_account_token("password_reset", "weak", now=NOW)

    def test_token_expiry_and_single_use_state_fail_closed(self):
        expiry = NOW + timedelta(minutes=1)
        self.assertTrue(token_is_usable(expires_at=expiry, consumed_at=None,
                                        invalidated_at=None, now=NOW))
        self.assertFalse(token_is_usable(expires_at=expiry, consumed_at=None,
                                         invalidated_at=None, now=expiry))
        self.assertFalse(token_is_usable(expires_at=expiry, consumed_at=NOW,
                                         invalidated_at=None, now=NOW))
        self.assertFalse(token_is_usable(expires_at=expiry, consumed_at=None,
                                         invalidated_at=NOW, now=NOW))

    def test_database_redemption_is_single_use_and_purpose_bound(self):
        con = sqlite3.connect(':memory:')
        con.row_factory = sqlite3.Row
        con.execute('CREATE TABLE account_action_tokens (token_digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, purpose TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT NOT NULL, consumed_at TEXT, invalidated_at TEXT)')
        raw, digest, expiry = create_account_token('password_reset', PEPPER, now=NOW)
        con.execute('INSERT INTO account_action_tokens VALUES(?,?,?,?,?,?,?)', (digest, 'user-1', 'password_reset', expiry.isoformat(), NOW.isoformat(), None, None))
        con.commit()
        self.assertIsNone(consume_account_token(con, raw, 'email_verification', PEPPER, now=NOW))
        self.assertEqual(consume_account_token(con, raw, 'password_reset', PEPPER, now=NOW), 'user-1')
        con.commit()
        self.assertIsNone(consume_account_token(con, raw, 'password_reset', PEPPER, now=NOW))
        con.close()

    def test_expired_database_token_cannot_be_redeemed(self):
        con = sqlite3.connect(':memory:')
        con.row_factory = sqlite3.Row
        con.execute('CREATE TABLE account_action_tokens (token_digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, purpose TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT NOT NULL, consumed_at TEXT, invalidated_at TEXT)')
        raw, digest, expiry = create_account_token('email_verification', PEPPER, now=NOW)
        con.execute('INSERT INTO account_action_tokens VALUES(?,?,?,?,?,?,?)', (digest, 'user-2', 'email_verification', expiry.isoformat(), NOW.isoformat(), None, None))
        con.commit()
        self.assertIsNone(consume_account_token(con, raw, 'email_verification', PEPPER, now=expiry))
        con.close()

    def test_naive_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            token_is_usable(expires_at=datetime(2030, 1, 2), consumed_at=None,
                            invalidated_at=None, now=NOW)


if __name__ == "__main__":
    unittest.main()
