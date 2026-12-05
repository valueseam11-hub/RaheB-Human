-- Store only keyed opaque bucket identifiers; never store raw email or IP in this table.
CREATE TABLE IF NOT EXISTS auth_rate_limits (bucket_key TEXT PRIMARY KEY,window_started_at TEXT NOT NULL,attempts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_auth_rate_limits_window ON auth_rate_limits(window_started_at);
