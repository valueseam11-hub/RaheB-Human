-- Consent records contain purpose and disclosure choices and must be owner-isolated.
-- The application sets raheb.owner_id transaction-locally after authenticating the owner.
ALTER TABLE consent ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS consent_owner_isolation ON consent;
CREATE POLICY consent_owner_isolation ON consent
  USING (user_id = NULLIF(current_setting('raheb.owner_id', true), ''))
  WITH CHECK (user_id = NULLIF(current_setting('raheb.owner_id', true), ''));
