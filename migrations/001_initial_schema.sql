-- Baseline schema. Idempotent so legacy development databases can be baselined safely.
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,created_at TEXT NOT NULL,disabled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires_at TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consent (id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,purpose TEXT NOT NULL,granted INTEGER NOT NULL,document_version TEXT NOT NULL,document_hash TEXT NOT NULL,recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS representatives (id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,label TEXT NOT NULL,profession TEXT NOT NULL,version INTEGER NOT NULL,state TEXT NOT NULL,ai_disclosure TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS knowledge (id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,representative_id TEXT NOT NULL REFERENCES representatives(id) ON DELETE CASCADE,title TEXT NOT NULL,source_type TEXT NOT NULL,source_origin TEXT NOT NULL,content TEXT NOT NULL,content_digest TEXT NOT NULL,data_scope TEXT NOT NULL,version INTEGER NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,representative_id TEXT NOT NULL REFERENCES representatives(id) ON DELETE CASCADE,task_type TEXT NOT NULL,request_text TEXT NOT NULL,draft_json TEXT NOT NULL,source_ids_json TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,reviewed_at TEXT,review_note TEXT);
CREATE TABLE IF NOT EXISTS evidence (seq INTEGER PRIMARY KEY AUTOINCREMENT,owner_id TEXT NOT NULL,event_type TEXT NOT NULL,subject_id TEXT NOT NULL,payload_json TEXT NOT NULL,occurred_at TEXT NOT NULL,previous_digest TEXT NOT NULL,record_digest TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_owner_state ON knowledge(owner_id,state);
CREATE INDEX IF NOT EXISTS idx_tasks_owner ON tasks(owner_id,created_at);
CREATE INDEX IF NOT EXISTS idx_evidence_owner_seq ON evidence(owner_id,seq);
