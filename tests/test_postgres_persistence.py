"""PostgreSQL integration test for the persistent demo workflow.

Runs against a disposable PostgreSQL database supplied by CI. It never uses
production credentials or user data.
"""
from __future__ import annotations

import os
import unittest

from fastapi.testclient import TestClient
from raheb_human.api import app as api


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Requires the dedicated PostgreSQL CI service")
class PostgreSQLPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_database_url = api.DATABASE_URL
        cls.original_runtime_database_url = api.RUNTIME_DATABASE_URL
        dsn = os.environ["TEST_DATABASE_URL"]
        runtime_dsn = os.environ["TEST_RUNTIME_DATABASE_URL"]
        api.DATABASE_URL = dsn
        api.RUNTIME_DATABASE_URL = runtime_dsn
        api.init_db()

    def setUp(self):
        with api.db(migration=True) as con:
            for table in ("sessions", "evidence", "tasks", "knowledge", "representatives", "consent", "users"):
                con.execute(f"DELETE FROM {table}")
        self.client = TestClient(api.app)

    def tearDown(self):
        self.client.close()

    def test_postgresql_demo_workflow_persists_and_verifies_evidence(self):
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200, health.text)
        self.assertEqual(health.json()["database_backend"], "postgresql")

        session = self.client.post("/api/demo/session", json={})
        self.assertEqual(session.status_code, 200, session.text)

        representative = self.client.post("/api/representatives", json={
            "label": "PostgreSQL Demo Representative",
            "profession": "Financial Operations",
        })
        self.assertEqual(representative.status_code, 201, representative.text)
        representative_id = representative.json()["id"]

        source = self.client.post("/api/knowledge", json={
            "representative_id": representative_id,
            "fixture_id": "month_end",
        })
        self.assertEqual(source.status_code, 201, source.text)
        self.assertEqual(source.json()["state"], "PENDING_OWNER_REVIEW")

        approved = self.client.post(
            f"/api/knowledge/{source.json()['id']}/approve", json={}
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["state"], "APPROVED")

        task = self.client.post("/api/tasks", json={
            "representative_id": representative_id,
            "task_type": "reconciliation_checklist",
            "request_text": "Prepare a synthetic reconciliation checklist for review.",
        })
        self.assertEqual(task.status_code, 201, task.text)
        self.assertEqual(task.json()["state"], "AWAITING_HUMAN_REVIEW")

        reviewed = self.client.post(f"/api/tasks/{task.json()['id']}/review", json={
            "decision": "approve_draft",
            "note": "Reviewed in PostgreSQL integration test.",
        })
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()["state"], "HUMAN_REVIEWED_DRAFT")
        self.assertFalse(reviewed.json()["external_action_performed"])

        evidence = self.client.get("/api/evidence")
        self.assertEqual(evidence.status_code, 200, evidence.text)
        self.assertTrue(evidence.json()["integrity_valid"])
        self.assertGreaterEqual(len(evidence.json()["records"]), 4)

        # Verify a fresh connection sees committed state, not process memory.
        persisted = self.client.get("/api/tasks")
        self.assertEqual(persisted.status_code, 200, persisted.text)
        self.assertEqual(persisted.json()[0]["state"], "HUMAN_REVIEWED_DRAFT")

    def test_runtime_role_enforces_cross_tenant_isolation(self):
        import uuid
        import psycopg

        owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())
        rep_a, rep_b = str(uuid.uuid4()), str(uuid.uuid4())
        now = api.iso_now()
        with api.db(migration=True) as admin:
            for owner_id, suffix in ((owner_a, "a"), (owner_b, "b")):
                admin.execute(
                    "INSERT INTO users(id,email,password_hash,created_at,disabled) VALUES(?,?,?,?,?)",
                    (owner_id, f"rls-{suffix}-{owner_id}@example.test", "test-only", now, 0),
                )
                admin.execute(
                    "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (rep_a if suffix == "a" else rep_b, owner_id, f"RLS {suffix}", "Test", 1, "DRAFT", "AI representative", now),
                )

        with api.db(owner_a) as runtime:
            visible = runtime.execute("SELECT id FROM representatives").fetchall()
            self.assertEqual([row["id"] for row in visible], [rep_a])
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                runtime.execute(
                    "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (str(uuid.uuid4()), owner_b, "Cross-tenant write", "Test", 1, "DRAFT", "AI representative", now),
                )

        with api.db(owner_b) as runtime:
            visible = runtime.execute("SELECT id FROM representatives").fetchall()
            self.assertEqual([row["id"] for row in visible], [rep_b])

    def test_rls_isolates_all_owner_tables_for_reads_writes_updates_and_missing_context(self):
        import uuid
        import psycopg

        owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())
        rep_a, rep_b = str(uuid.uuid4()), str(uuid.uuid4())
        knowledge_a, knowledge_b = str(uuid.uuid4()), str(uuid.uuid4())
        task_a, task_b = str(uuid.uuid4()), str(uuid.uuid4())
        consent_a, consent_b = str(uuid.uuid4()), str(uuid.uuid4())
        now = api.iso_now()
        with api.db(migration=True) as admin:
            for owner_id, suffix, rep_id in ((owner_a, "a", rep_a), (owner_b, "b", rep_b)):
                admin.execute(
                    "INSERT INTO users(id,email,password_hash,created_at,disabled) VALUES(?,?,?,?,?)",
                    (owner_id, f"rls-full-{suffix}-{owner_id}@example.test", "test-only", now, 0),
                )
                admin.execute(
                    "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (rep_id, owner_id, f"RLS {suffix}", "Test", 1, "DRAFT", "AI representative", now),
                )
            for owner_id, rep_id, knowledge_id, task_id, suffix in (
                (owner_a, rep_a, knowledge_a, task_a, "a"),
                (owner_b, rep_b, knowledge_b, task_b, "b"),
            ):
                admin.execute(
                    "INSERT INTO knowledge(id,owner_id,representative_id,title,source_type,source_origin,content,content_digest,data_scope,version,state,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (knowledge_id, owner_id, rep_id, f"Knowledge {suffix}", "SYNTHETIC", "test-fixture", "synthetic content", "digest", "professional", 1, "APPROVED", now),
                )
                admin.execute(
                    "INSERT INTO tasks(id,owner_id,representative_id,task_type,request_text,draft_json,source_ids_json,state,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (task_id, owner_id, rep_id, "test_task", "synthetic request", "{}", "[]", "AWAITING_HUMAN_REVIEW", now),
                )
                admin.execute(
                    "INSERT INTO evidence(owner_id,event_type,subject_id,payload_json,occurred_at,previous_digest,record_digest) VALUES(?,?,?,?,?,?,?)",
                    (owner_id, "TEST", rep_id, "{}", now, "GENESIS", f"digest-{suffix}"),
                )
                admin.execute(
                    "INSERT INTO consent(id,user_id,purpose,granted,document_version,document_hash,recorded_at) VALUES(?,?,?,?,?,?,?)",
                    (consent_a if suffix == "a" else consent_b, owner_id, "service_processing", 1, "test-v1", "test-hash", now),
                )

        # No owner context is a deny-by-default state: protected tables expose no rows.
        with api.db() as unscoped:
            for table in ("representatives", "knowledge", "tasks", "evidence"):
                self.assertEqual(unscoped.execute(f"SELECT owner_id FROM {table}").fetchall(), [], table)
            self.assertEqual(unscoped.execute("SELECT user_id FROM consent").fetchall(), [])

        # Owner A sees only A's records, even when the query omits an owner filter.
        with api.db(owner_a) as runtime:
            for table, expected_id in (("representatives", rep_a), ("knowledge", knowledge_a), ("tasks", task_a)):
                rows = runtime.execute(f"SELECT id FROM {table}").fetchall()
                self.assertEqual([row["id"] for row in rows], [expected_id], table)
            evidence = runtime.execute("SELECT owner_id FROM evidence").fetchall()
            self.assertEqual([row["owner_id"] for row in evidence], [owner_a])
            consents = runtime.execute("SELECT id,user_id FROM consent").fetchall()
            self.assertEqual([(row["id"], row["user_id"]) for row in consents], [(consent_a, owner_a)])
            self.assertEqual(runtime.execute("UPDATE representatives SET label='cross-tenant mutation' WHERE id=?", (rep_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("DELETE FROM representatives WHERE id=?", (rep_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("UPDATE knowledge SET title='cross-tenant mutation' WHERE id=?", (knowledge_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("DELETE FROM knowledge WHERE id=?", (knowledge_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("UPDATE tasks SET state='cross-tenant mutation' WHERE id=?", (task_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("DELETE FROM tasks WHERE id=?", (task_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("UPDATE evidence SET event_type='cross-tenant mutation' WHERE owner_id=?", (owner_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("DELETE FROM evidence WHERE owner_id=?", (owner_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("UPDATE consent SET granted=0 WHERE id=?", (consent_b,)).rowcount, 0)
            self.assertEqual(runtime.execute("DELETE FROM consent WHERE id=?", (consent_b,)).rowcount, 0)

        # A forged owner_id cannot be used to create rows in any protected table.
        insert_attempts = [
            ("representatives", "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)", (str(uuid.uuid4()), owner_b, "forged", "Test", 1, "DRAFT", "AI representative", now)),
            ("knowledge", "INSERT INTO knowledge(id,owner_id,representative_id,title,source_type,source_origin,content,content_digest,data_scope,version,state,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (str(uuid.uuid4()), owner_b, rep_b, "forged", "SYNTHETIC", "test", "x", "x", "professional", 1, "PENDING_OWNER_REVIEW", now)),
            ("tasks", "INSERT INTO tasks(id,owner_id,representative_id,task_type,request_text,draft_json,source_ids_json,state,created_at) VALUES(?,?,?,?,?,?,?,?,?)", (str(uuid.uuid4()), owner_b, rep_b, "test", "x", "{}", "[]", "DRAFT", now)),
            ("evidence", "INSERT INTO evidence(owner_id,event_type,subject_id,payload_json,occurred_at,previous_digest,record_digest) VALUES(?,?,?,?,?,?,?)", (owner_b, "FORGED", rep_b, "{}", now, "GENESIS", str(uuid.uuid4()))),
            ("consent", "INSERT INTO consent(id,user_id,purpose,granted,document_version,document_hash,recorded_at) VALUES(?,?,?,?,?,?,?)", (str(uuid.uuid4()), owner_b, "service_processing", 1, "test-v1", "test-hash", now)),
        ]
        for table, statement, parameters in insert_attempts:
            with self.subTest(table=table), api.db(owner_a) as runtime:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    runtime.execute(statement, parameters)

        # Missing context also rejects writes; it must never default to a tenant.
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with api.db() as unscoped:
                unscoped.execute(
                    "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (str(uuid.uuid4()), owner_a, "unscoped", "Test", 1, "DRAFT", "AI representative", now),
                )

        with api.db(owner_b) as runtime:
            visible = runtime.execute("SELECT id FROM representatives").fetchall()
            self.assertEqual([row["id"] for row in visible], [rep_b])

    def test_current_runtime_role_can_forge_custom_owner_context_known_gap(self):
        """Demonstrate why the current custom-GUC RLS context is not a trust boundary.

        This is an intentionally passing proof of the current weakness. When a
        protected-context migration is implemented, replace this expectation
        with the opposite assertion: forged context must expose zero rows.
        """
        import uuid

        owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())
        rep_a, rep_b = str(uuid.uuid4()), str(uuid.uuid4())
        now = api.iso_now()
        with api.db(migration=True) as admin:
            for owner_id, rep_id, suffix in (
                (owner_a, rep_a, "context-a"),
                (owner_b, rep_b, "context-b"),
            ):
                admin.execute(
                    "INSERT INTO users(id,email,password_hash,created_at,disabled) VALUES(?,?,?,?,?)",
                    (owner_id, f"{suffix}-{owner_id}@example.test", "test-only", now, 0),
                )
                admin.execute(
                    "INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (rep_id, owner_id, suffix, "Test", 1, "DRAFT", "AI representative", now),
                )

        # A connection initially scoped as owner A can set the same custom GUC
        # to owner B. The database then returns B's row. This is the known gap.
        with api.db(owner_a) as runtime:
            runtime.execute("SELECT set_config('raheb.owner_id', ?, true)", (owner_b,))
            visible = runtime.execute("SELECT id FROM representatives").fetchall()

        self.assertEqual([row["id"] for row in visible], [rep_b])

    @classmethod
    def tearDownClass(cls):
        if getattr(api, "DATABASE_URL", None):
            with api.db(migration=True) as con:
                for table in ("sessions", "evidence", "tasks", "knowledge", "representatives", "consent", "users"):
                    con.execute(f"DELETE FROM {table}")
        api.DATABASE_URL = cls.original_database_url
        api.RUNTIME_DATABASE_URL = cls.original_runtime_database_url


    def test_concurrent_audit_appends_preserve_one_linear_owner_chain(self):
        from concurrent.futures import ThreadPoolExecutor
        import uuid

        owner_id = "audit-concurrency-" + str(uuid.uuid4())
        now = api.iso_now()
        with api.db(migration=True) as admin:
            admin.execute(
                "INSERT INTO users(id,email,password_hash,created_at,disabled) VALUES(?,?,?,?,?)",
                (owner_id, owner_id + "@example.test", "test-only", now, 0),
            )

        def append_record(index):
            with api.db(owner_id) as runtime:
                api.audit(runtime, owner_id, "CONCURRENT_TEST", f"event-{index}", {"index": index})

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(append_record, range(24)))

        with api.db(owner_id) as runtime:
            self.assertTrue(api.verify_evidence(runtime, owner_id))
            count = runtime.execute("SELECT COUNT(*) AS n FROM evidence WHERE owner_id=?", (owner_id,)).fetchone()["n"]
        self.assertEqual(count, 24)


if __name__ == "__main__":
    unittest.main(verbosity=2)
