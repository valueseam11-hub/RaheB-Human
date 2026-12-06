import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from raheb_human.api import app as api

class WebApplicationTests(unittest.TestCase):
    def setUp(self):
        self.original_database_url=api.DATABASE_URL
        api.DATABASE_URL=None
        self.temp=tempfile.TemporaryDirectory()
        api.DB_PATH=Path(self.temp.name)/"test.sqlite3"
        api.AGREEMENT_PATH=Path(self.temp.name)/"missing-agreement.md"
        api.PRIVACY_PATH=Path(self.temp.name)/"missing-privacy.md"
        api.init_db()
        self.client=TestClient(api.app)

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()
        api.DATABASE_URL=self.original_database_url

    def demo_session(self):
        response=self.client.post("/api/demo/session",json={})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def test_demo_session_resume_uses_the_keyed_session_digest(self):
        first=self.client.post("/api/demo/session",json={})
        self.assertEqual(first.status_code,200,first.text)
        first_user=self.client.get("/api/auth/me")
        self.assertEqual(first_user.status_code,200,first_user.text)
        resumed=self.client.post("/api/demo/session",json={})
        self.assertEqual(resumed.status_code,200,resumed.text)
        self.assertTrue(resumed.json()["resumed"])
        second_user=self.client.get("/api/auth/me")
        self.assertEqual(second_user.status_code,200,second_user.text)
        self.assertEqual(second_user.json()["user"]["id"],first_user.json()["user"]["id"])
    def test_health_and_security_headers(self):
        response=self.client.get("/api/health")
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json()["external_actions_enabled"])
        self.assertEqual(response.headers["x-frame-options"],"DENY")

    def test_public_config_fails_closed(self):
        config=self.client.get("/api/public-config").json()
        self.assertFalse(config["account_creation_enabled"])
        self.assertFalse(config["personal_data_upload_enabled"])
        self.assertFalse(config["external_actions_enabled"])

    def test_registration_disabled_without_legal_documents(self):
        response=self.client.post("/api/auth/register",json={
            "email":"person@example.test","password":"long-enough-demo-password"
        })
        self.assertEqual(response.status_code,403)

    def test_private_routes_require_authentication(self):
        self.assertEqual(self.client.get("/api/representatives").status_code,401)
        self.assertEqual(self.client.get("/api/evidence").status_code,401)

    def test_session_token_digest_is_keyed_and_separate_from_plain_digest(self):
        token="opaque-session-token-for-test"
        original=api.SESSION_PEPPER
        try:
            api.SESSION_PEPPER="first-test-secret"
            first=api.session_token_digest(token)
            self.assertNotEqual(first,api.digest(token))
            api.SESSION_PEPPER="second-test-secret"
            second=api.session_token_digest(token)
            self.assertNotEqual(first,second)
            self.assertEqual(len(first),64)
        finally:
            api.SESSION_PEPPER=original

    def test_versioned_migrations_are_applied_and_current(self):
        from raheb_human.api.migrations import assert_schema_current
        assert_schema_current()
        with api.db() as con:
            versions=[row["version"] for row in con.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()]
        self.assertEqual(versions,[1,2,5,7])
        with api.db() as con:
            columns={row['name'] for row in con.execute('PRAGMA table_info(account_action_tokens)').fetchall()}
        self.assertTrue({'token_digest','user_id','purpose','expires_at','consumed_at','invalidated_at'}.issubset(columns))

    def _create_password_reset_user(self,email="reset@example.test"):
        user_id="user-reset-test"
        with api.db() as con:
            con.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                        (user_id,email,api.password_hash("old-password-long-enough"),api.iso_now()))
            con.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                        (api.session_token_digest("existing-session"),user_id,
                         (api.utcnow()+api.SESSION_TTL).isoformat(),api.iso_now()))
        return user_id

    def test_password_reset_request_queues_encrypted_email_for_worker(self):
        import base64
        from raheb_human.api import mail_worker
        api.ACCOUNT_TOKEN_PEPPER='test-account-token-pepper-0123456789'
        encryption_key=base64.urlsafe_b64encode(b'K'*32).decode('ascii')
        self._create_password_reset_user()
        env={
            'RAHEB_MAIL_ENCRYPTION_KEY':encryption_key,
            'RAHEB_SMTP_HOST':'smtp.example.test','RAHEB_SMTP_USERNAME':'test',
            'RAHEB_SMTP_PASSWORD':'test-only','RAHEB_EMAIL_FROM':'no-reply@example.test',
            'RAHEB_PASSWORD_RESET_URL':'https://example.test/reset'
        }
        with patch.dict('os.environ',env):
            known=self.client.post('/api/auth/password-reset/request',json={'email':'reset@example.test'})
            unknown=self.client.post('/api/auth/password-reset/request',json={'email':'missing@example.test'})
            self.assertEqual(known.status_code,202)
            self.assertEqual(unknown.status_code,202)
            self.assertEqual(known.json(),unknown.json())
            with api.db() as con:
                queued=con.execute('SELECT id,recipient,encrypted_payload,token_digest,purpose FROM account_email_outbox').fetchall()
            self.assertEqual(len(queued),1)
            self.assertEqual(queued[0]['recipient'],'reset@example.test')
            self.assertEqual(queued[0]['purpose'],'password_reset')
            self.assertNotIn('token=',queued[0]['encrypted_payload'])
            sent=[]
            with patch.object(api,'_send_password_reset_email',side_effect=lambda email,token:sent.append((email,token))):
                self.assertTrue(mail_worker.process_one())
            self.assertEqual(len(sent),1)
            self.assertEqual(sent[0][0],'reset@example.test')
            with api.db() as con:
                completed=con.execute('SELECT sent_at,recipient,encrypted_payload FROM account_email_outbox WHERE id=?',(queued[0]['id'],)).fetchone()
            self.assertIsNotNone(completed['sent_at'])
            self.assertEqual(completed['recipient'],'')
            self.assertEqual(completed['encrypted_payload'],'')
    def test_password_reset_consumes_token_changes_password_and_revokes_sessions(self):
        from raheb_human.api.account_tokens import create_account_token
        api.ACCOUNT_TOKEN_PEPPER="test-account-token-pepper-0123456789"
        user_id=self._create_password_reset_user()
        raw,digest,expires=create_account_token("password_reset",api.ACCOUNT_TOKEN_PEPPER)
        with api.db() as con:
            con.execute("INSERT INTO account_action_tokens(token_digest,user_id,purpose,expires_at,created_at) VALUES(?,?,?,?,?)",
                        (digest,user_id,"password_reset",expires.isoformat(),api.iso_now()))
        result=self.client.post("/api/auth/password-reset/complete",json={
            "token":raw,"password":"new-password-long-enough"
        })
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(result.json()["sessions_revoked"])
        with api.db() as con:
            sessions=con.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id=?",(user_id,)).fetchone()["n"]
        self.assertEqual(sessions,0)
        with api.db() as con:
            row=con.execute("SELECT password_hash FROM users WHERE id=?",(user_id,)).fetchone()
        self.assertTrue(api.password_matches("new-password-long-enough",row["password_hash"]))
        self.assertFalse(api.password_matches("old-password-long-enough",row["password_hash"]))
        replay=self.client.post("/api/auth/password-reset/complete",json={
            "token":raw,"password":"another-password-long-enough"
        })
        self.assertEqual(replay.status_code,400)

    def test_password_reset_request_invalidates_previous_unconsumed_token(self):
        import base64
        from raheb_human.api.account_tokens import create_account_token
        api.ACCOUNT_TOKEN_PEPPER='test-account-token-pepper-0123456789'
        user_id=self._create_password_reset_user()
        old_raw,old_digest,old_expiry=create_account_token('password_reset',api.ACCOUNT_TOKEN_PEPPER)
        with api.db() as con:
            con.execute('INSERT INTO account_action_tokens(token_digest,user_id,purpose,expires_at,created_at) VALUES(?,?,?,?,?)',(old_digest,user_id,'password_reset',old_expiry.isoformat(),api.iso_now()))
            con.execute("INSERT INTO account_email_outbox(id,recipient,encrypted_payload,token_digest,purpose,created_at,available_at) VALUES(?,?,?,?,?,?,?)",('old-mail','reset@example.test','old-ciphertext',old_digest,'password_reset',api.iso_now(),api.iso_now()))
        with patch.dict('os.environ',{'RAHEB_MAIL_ENCRYPTION_KEY':base64.urlsafe_b64encode(b'Z'*32).decode('ascii'),'RAHEB_SMTP_HOST':'smtp.example.test','RAHEB_SMTP_USERNAME':'test','RAHEB_SMTP_PASSWORD':'test-only','RAHEB_EMAIL_FROM':'no-reply@example.test','RAHEB_PASSWORD_RESET_URL':'https://example.test/reset'}):
            response=self.client.post('/api/auth/password-reset/request',json={'email':'reset@example.test'})
        self.assertEqual(response.status_code,202)
        with api.db() as con:
            old=con.execute('SELECT invalidated_at FROM account_action_tokens WHERE token_digest=?',(old_digest,)).fetchone()
            queued=con.execute('SELECT failed_at,last_error,encrypted_payload FROM account_email_outbox WHERE token_digest=?',(old_digest,)).fetchone()
        self.assertIsNotNone(old['invalidated_at'])
        self.assertIsNotNone(queued['failed_at'])
        self.assertEqual(queued['last_error'],'superseded')
        self.assertEqual(queued['encrypted_payload'],'')
        replay=self.client.post('/api/auth/password-reset/complete',json={'token':old_raw,'password':'another-password-long-enough'})
        self.assertEqual(replay.status_code,400)
    def test_login_rate_limit_persists_failed_attempts(self):
        for attempt in range(api.AUTH_MAX_ATTEMPTS):
            response=self.client.post("/api/auth/login",json={
                "email":"unknown@example.test","password":"not-the-password"
            })
            self.assertEqual(response.status_code,401,response.text)
        blocked=self.client.post("/api/auth/login",json={
            "email":"unknown@example.test","password":"not-the-password"
        })
        self.assertEqual(blocked.status_code,429,blocked.text)

    def test_password_verifier_accepts_legacy_pbkdf2_hash(self):
        salt=b"0123456789abcdef"
        derived=__import__("hashlib").pbkdf2_hmac("sha256",b"legacy-password",salt,310000)
        stored="pbkdf2_sha256$310000$"+salt.hex()+"$"+derived.hex()
        self.assertTrue(api.password_matches("legacy-password",stored))
        self.assertFalse(api.password_matches("incorrect",stored))

    def test_password_hash_is_salted_and_verified(self):
        first=api.password_hash("a-strong-password")
        second=api.password_hash("a-strong-password")
        self.assertNotEqual(first,second)
        self.assertTrue(api.password_matches("a-strong-password",first))
        self.assertFalse(api.password_matches("wrong-password",first))

    def test_demo_workspace_persists_owner_scoped_workflow_and_evidence(self):
        self.demo_session()
        rep=self.client.post("/api/representatives",json={
            "label":"Synthetic Finance Twin","profession":"Financial Operations"
        })
        self.assertEqual(rep.status_code,201,rep.text)
        rep_id=rep.json()["id"]
        self.assertEqual(rep.json()["state"],"DRAFT")
        source=self.client.post("/api/knowledge",json={
            "representative_id":rep_id,"fixture_id":"month_end"
        })
        self.assertEqual(source.status_code,201,source.text)
        self.assertEqual(source.json()["state"],"PENDING_OWNER_REVIEW")
        approved=self.client.post("/api/knowledge/"+source.json()["id"]+"/approve",json={})
        self.assertEqual(approved.status_code,200,approved.text)
        self.assertEqual(approved.json()["state"],"APPROVED")
        task=self.client.post("/api/tasks",json={
            "representative_id":rep_id,"task_type":"reconciliation_checklist",
            "request_text":"Prepare a reconciliation checklist from the approved synthetic source."
        })
        self.assertEqual(task.status_code,201,task.text)
        self.assertFalse(task.json()["external_action_performed"])
        reviewed=self.client.post("/api/tasks/"+task.json()["id"]+"/review",json={
            "decision":"approve_draft","note":"Reviewed synthetic draft"
        })
        self.assertEqual(reviewed.status_code,200,reviewed.text)
        self.assertEqual(reviewed.json()["state"],"HUMAN_REVIEWED_DRAFT")
        evidence=self.client.get("/api/evidence")
        self.assertTrue(evidence.json()["integrity_valid"])
        self.assertGreaterEqual(len(evidence.json()["records"]),4)

    def test_custom_synthetic_knowledge_is_pending_and_owner_scoped(self):
        self.demo_session()
        rep=self.client.post("/api/representatives",json={"label":"Synthetic Finance Twin","profession":"Financial Operations"}).json()
        content="Fictional Cedarline sample. Match INV-204 for NGN 125000. Flag unmatched NGN 15000 and bank fee NGN 2500 for human review."
        created=self.client.post("/api/knowledge",json={"representative_id":rep["id"],"title":"Cedarline synthetic reconciliation","content":content})
        self.assertEqual(created.status_code,201,created.text)
        self.assertEqual(created.json()["state"],"PENDING_OWNER_REVIEW")
        self.assertEqual(created.json()["content"],content)
        self.assertEqual(self.client.get("/api/knowledge").json()[0]["state"],"PENDING_OWNER_REVIEW")
        blocked=self.client.post("/api/tasks",json={"representative_id":rep["id"],"task_type":"reconciliation_checklist","request_text":"Prepare checklist"})
        self.assertEqual(blocked.status_code,409)
        approved=self.client.post("/api/knowledge/"+created.json()["id"]+"/approve",json={})
        self.assertEqual(approved.status_code,200,approved.text)
        task=self.client.post("/api/tasks",json={"representative_id":rep["id"],"task_type":"reconciliation_checklist","request_text":"Prepare checklist"})
        self.assertEqual(task.status_code,201,task.text)
        self.assertEqual(task.json()["source_refs"][0]["title"],"Cedarline synthetic reconciliation")
        listed=self.client.get("/api/tasks").json()[0]
        self.assertEqual(listed["source_refs"][0]["id"],created.json()["id"])
        self.assertFalse(task.json()["ai_model_invoked"])
        self.assertFalse(task.json()["external_action_performed"])

    def test_custom_synthetic_knowledge_requires_title_and_content_together(self):
        self.demo_session()
        rep=self.client.post("/api/representatives",json={"label":"Synthetic Finance Twin","profession":"Financial Operations"}).json()
        missing_content=self.client.post("/api/knowledge",json={"representative_id":rep["id"],"title":"Only a title"})
        missing_title=self.client.post("/api/knowledge",json={"representative_id":rep["id"],"content":"This is a sufficiently long synthetic content sample."})
        self.assertEqual(missing_content.status_code,422)
        self.assertEqual(missing_title.status_code,422)

    def test_builtin_month_end_fixture_uses_supported_identifier(self):
        self.demo_session()
        rep=self.client.post("/api/representatives",json={"label":"Synthetic Finance Twin","profession":"Financial Operations"}).json()
        source=self.client.post("/api/knowledge",json={"representative_id":rep["id"],"fixture_id":"month_end"})
        self.assertEqual(source.status_code,201,source.text)
        self.assertEqual(source.json()["title"],"Month-end reconciliation procedure")

    def test_cross_site_state_change_is_rejected(self):
        response=self.client.post("/api/demo/session",json={},headers={"sec-fetch-site":"cross-site"})
        self.assertEqual(response.status_code,403)

    def test_https_same_host_origin_is_accepted_behind_tls_terminating_proxy(self):
        # TestClient uses an internal http base URL by default. Railway's public
        # browser request is https, while the Host authority remains unchanged.
        response=self.client.post(
            "/api/demo/session",
            json={},
            headers={"origin":"https://testserver","host":"testserver"},
        )
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["mode"],"synthetic_demo")

    def test_foreign_origin_is_rejected_even_when_scheme_is_https(self):
        response=self.client.post(
            "/api/demo/session",
            json={},
            headers={"origin":"https://attacker.example","host":"testserver"},
        )
        self.assertEqual(response.status_code,403)

    def test_demo_session_deletion_removes_owner_data(self):
        self.demo_session()
        rep=self.client.post("/api/representatives",json={
            "label":"Temporary Twin","profession":"Analyst"
        })
        self.assertEqual(rep.status_code,201)
        ended=self.client.delete("/api/demo/session")
        self.assertTrue(ended.json()["ended"])
        self.assertEqual(self.client.get("/api/representatives").status_code,401)

    def test_mail_worker_lease_prevents_parallel_claim_and_recovers_expired_lease(self):
        from raheb_human.api import mail_worker
        with api.db() as con:
            con.execute("INSERT INTO account_email_outbox(id,recipient,encrypted_payload,token_digest,purpose,created_at,available_at) VALUES(?,?,?,?,?,?,?)",('lease-test','test@example.test','ciphertext','digest','password_reset',api.iso_now(),api.iso_now()))
        first=mail_worker.claim_one()
        self.assertIsNotNone(first)
        self.assertIsNone(mail_worker.claim_one())
        with api.db() as con:
            con.execute("UPDATE account_email_outbox SET locked_until=? WHERE id=?",((api.utcnow()-api.SESSION_TTL).isoformat(),'lease-test'))
        recovered=mail_worker.claim_one()
        self.assertIsNotNone(recovered)
        self.assertNotEqual(first['lock_token'],recovered['lock_token'])

    def test_mail_worker_retries_and_invalidates_token_after_terminal_failure(self):
        from raheb_human.api import mail_worker
        from raheb_human.api.account_tokens import create_account_token
        api.ACCOUNT_TOKEN_PEPPER='test-account-token-pepper-0123456789'
        raw,digest,expires=create_account_token('password_reset',api.ACCOUNT_TOKEN_PEPPER)
        user_id=self._create_password_reset_user()
        with api.db() as con:
            con.execute("INSERT INTO account_action_tokens(token_digest,user_id,purpose,expires_at,created_at) VALUES(?,?,?,?,?)",(digest,user_id,'password_reset',expires.isoformat(),api.iso_now()))
            con.execute("INSERT INTO account_email_outbox(id,recipient,encrypted_payload,token_digest,purpose,created_at,available_at) VALUES(?,?,?,?,?,?,?)",('retry-test','test@example.test','!invalid-ciphertext',digest,'password_reset',api.iso_now(),api.iso_now()))
        self.assertTrue(mail_worker.process_one())
        with api.db() as con:
            row=con.execute("SELECT attempts,failed_at,last_error FROM account_email_outbox WHERE id='retry-test'").fetchone()
        self.assertEqual(row['attempts'],1)
        self.assertIsNone(row['failed_at'])
        # Error subclasses vary by the crypto/base64 failure path; assert the
        # persisted diagnostic is a bounded exception class, not a brittle name.
        self.assertTrue(row['last_error'])
        self.assertLessEqual(len(row['last_error']),80)
        self.assertNotIn('invalid-ciphertext',row['last_error'])
        with api.db() as con:
            con.execute("UPDATE account_email_outbox SET attempts=7,available_at=?,locked_until=NULL,lock_token=NULL WHERE id='retry-test'",(api.iso_now(),))
        self.assertTrue(mail_worker.process_one())
        with api.db() as con:
            row=con.execute("SELECT attempts,failed_at,recipient,encrypted_payload FROM account_email_outbox WHERE id='retry-test'").fetchone()
            token=con.execute("SELECT invalidated_at FROM account_action_tokens WHERE token_digest=?",(digest,)).fetchone()
        self.assertEqual(row['attempts'],8)
        self.assertIsNotNone(row['failed_at'])
        self.assertEqual(row['recipient'],'')
        self.assertEqual(row['encrypted_payload'],'')
        self.assertIsNotNone(token['invalidated_at'])

    def test_private_workspace_and_api_responses_are_not_cacheable_and_production_uses_hsts(self):
        original=api.RAHEB_ENV
        try:
            api.RAHEB_ENV="development"
            for path in ("/app","/api/public-config"):
                response=self.client.get(path)
                self.assertIn("no-store",response.headers.get("cache-control",""))
                self.assertEqual(response.headers.get("pragma"),"no-cache")
            api.RAHEB_ENV="production"
            response=self.client.get("/app")
            self.assertIn("max-age=31536000",response.headers.get("strict-transport-security",""))
            self.assertEqual(response.headers.get("x-permitted-cross-domain-policies"),"none")
            self.assertEqual(response.headers.get("cross-origin-opener-policy"),"same-origin")
        finally:
            api.RAHEB_ENV=original

    if __name__=="__main__":
    unittest.main()
