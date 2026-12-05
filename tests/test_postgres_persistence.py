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

    @classmethod
    def tearDownClass(cls):
        if getattr(api, "DATABASE_URL", None):
            with api.db(migration=True) as con:
                for table in ("sessions", "evidence", "tasks", "knowledge", "representatives", "consent", "users"):
                    con.execute(f"DELETE FROM {table}")
        api.DATABASE_URL = cls.original_database_url
        api.RUNTIME_DATABASE_URL = cls.original_runtime_database_url


if __name__ == "__main__":
    unittest.main(verbosity=2)
