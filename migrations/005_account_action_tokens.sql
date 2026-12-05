-- One-time account action tokens. Store only keyed digests, never bearer tokens.
-- This table is intentionally separate from owner-scoped workspace data: token
-- redemption begins before an authenticated owner context exists. Application
-- code must query only by the complete keyed digest and consume atomically.
CREATE TABLE IF NOT EXISTS account_action_tokens (
    token_digest TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK (purpose IN ('email_verification','password_reset')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    consumed_at TEXT,
    invalidated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_account_action_tokens_user_purpose
    ON account_action_tokens(user_id,purpose);
CREATE INDEX IF NOT EXISTS idx_account_action_tokens_expiry
    ON account_action_tokens(expires_at);

-- Redemption happens before a user session exists. The restricted runtime role
-- may operate on this table only through the digest-bound token service.
GRANT SELECT, INSERT, UPDATE, DELETE ON account_action_tokens TO raheb_runtime;
