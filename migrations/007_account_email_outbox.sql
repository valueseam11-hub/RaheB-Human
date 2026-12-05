-- Durable account email delivery queue. Bearer tokens must be AES-GCM encrypted
-- by the application with a dedicated mail-encryption key; never store plaintext.
CREATE TABLE IF NOT EXISTS account_email_outbox (
    id TEXT PRIMARY KEY,
    recipient TEXT NOT NULL,
    encrypted_payload TEXT NOT NULL,
    token_digest TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('password_reset','email_verification')),
    created_at TEXT NOT NULL,
    available_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    locked_until TEXT,
    lock_token TEXT,
    sent_at TEXT,
    failed_at TEXT,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_account_email_outbox_ready
    ON account_email_outbox(sent_at,failed_at,available_at,locked_until);
