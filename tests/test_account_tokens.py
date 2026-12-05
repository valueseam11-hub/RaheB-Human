import unittest
from datetime import datetime, timedelta, timezone

from raheb_human.api.account_tokens import (
    account_token_digest, create_account_token, token_is_usable,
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

    def test_naive_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            token_is_usable(expires_at=datetime(2030, 1, 2), consumed_at=None,
                            invalidated_at=None, now=NOW)


if __name__ == "__main__":
    unittest.main()
