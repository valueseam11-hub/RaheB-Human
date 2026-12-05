-- PostgreSQL-only grant for the pre-authentication account token service.
-- Migration 005 remains portable and is exercised by SQLite test suites.
GRANT SELECT, INSERT, UPDATE, DELETE ON account_action_tokens TO raheb_runtime;
