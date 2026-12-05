"""PostgreSQL integration test for the persistent demo workflow.

Runs against a disposable PostgreSQL database supplied by CI. It never uses
production credentials or user data.
"""
from __future__ import annotations

import os
import unittest

from fastapi.testclient import TestClient
from raheb_human.api import app as api


     backend/postgres-persistence-and-workflow-v0.1
@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "PostgreSQL service is not configured for this test run")
class PostgreSQLPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dsn = os.environ.get("TEST_DATABASE_URL")
        if not dsn:
            raise RuntimeError("TEST_DATABASE_URL is required for PostgreSQL integration tests")
        cls.original_database_url = api.DATABASE_URL

@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Requires the dedicated PostgreSQL CI service")
class PostgreSQLPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_database_url = api.DATABASE_URL
        dsn = os.environ["TEST_DATABASE_URL"]
        main
        api.DATABASE_URL = dsn
        api.init_db()

    def setUp(self):
        with api.db() as con:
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

    @classmethod
    def tearDownClass(cls):
        if getattr(api, "DATABASE_URL", None):
            with api.db() as con:
                for table in ("sessions", "evidence", "tasks", "knowledge", "representatives", "consent", "users"):
                    con.execute(f"DELETE FROM {table}")
        api.DATABASE_URL = cls.original_database_url


if __name__ == "__main__":
    unittest.main(verbosity=2)
