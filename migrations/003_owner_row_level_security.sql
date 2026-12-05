-- Require an independently provisioned, non-superuser application role.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'raheb_runtime') THEN
    RAISE EXCEPTION 'Create the restricted raheb_runtime role before applying migration 003';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'raheb_runtime' AND (rolsuper OR rolbypassrls)) THEN
    RAISE EXCEPTION 'raheb_runtime must not be a superuser or have BYPASSRLS';
  END IF;
END $$;

ALTER TABLE representatives ENABLE ROW LEVEL SECURITY;
ALTER TABLE representatives FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS representatives_owner_isolation ON representatives;
CREATE POLICY representatives_owner_isolation ON representatives
  USING (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''));

ALTER TABLE knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS knowledge_owner_isolation ON knowledge;
CREATE POLICY knowledge_owner_isolation ON knowledge
  USING (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''));

ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tasks_owner_isolation ON tasks;
CREATE POLICY tasks_owner_isolation ON tasks
  USING (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''));

ALTER TABLE evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS evidence_owner_isolation ON evidence;
CREATE POLICY evidence_owner_isolation ON evidence
  USING (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('raheb.owner_id', true), ''));

GRANT SELECT, INSERT, UPDATE, DELETE ON representatives, knowledge, tasks, evidence TO raheb_runtime;
GRANT USAGE, SELECT ON SEQUENCE evidence_seq_seq TO raheb_runtime;
GRANT SELECT ON schema_migrations TO raheb_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON users, sessions, consent, auth_rate_limits TO raheb_runtime;
