from fastapi.testclient import TestClient

from raheb_human.api import app as api


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "DB_PATH", tmp_path / "raheb-test.sqlite3")
    monkeypatch.setattr(api, "DATABASE_URL", None)
    monkeypatch.setattr(api, "RUNTIME_DATABASE_URL", None)
    monkeypatch.setattr(api, "RAHEB_ENV", "test")
    monkeypatch.setattr(api, "COOKIE_SECURE", False)
    monkeypatch.setattr(api, "SESSION_PEPPER", "test-session-pepper-not-for-production-000000")
    return TestClient(api.app)


def test_demo_session_creation_is_rate_limited(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        for _ in range(api.DEMO_SESSION_MAX_ATTEMPTS):
            response = client.post("/api/demo/session")
            assert response.status_code == 200
            assert response.json()["mode"] == "synthetic_demo"
            client.cookies.clear()

        blocked = client.post("/api/demo/session")
        assert blocked.status_code == 429
        assert "limit" in blocked.json()["detail"].lower()
        assert api.SESSION_COOKIE not in client.cookies


def test_existing_demo_session_can_resume_after_creation_limit(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        first = client.post("/api/demo/session")
        assert first.status_code == 200
        original_cookie = client.cookies.get(api.SESSION_COOKIE)

        for _ in range(api.DEMO_SESSION_MAX_ATTEMPTS - 1):
            client.cookies.clear()
            response = client.post("/api/demo/session")
            assert response.status_code == 200

        client.cookies.clear()
        client.cookies.set(api.SESSION_COOKIE, original_cookie)
        resumed = client.post("/api/demo/session")
        assert resumed.status_code == 200
        assert resumed.json()["resumed"] is True
        assert resumed.json()["mode"] == "synthetic_demo"


def test_rate_limited_attempt_does_not_create_demo_user(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        for _ in range(api.DEMO_SESSION_MAX_ATTEMPTS):
            assert client.post("/api/demo/session").status_code == 200
            client.cookies.clear()

        with api.db() as con:
            before = con.execute("SELECT COUNT(*) AS n FROM users WHERE id LIKE 'demo-%'").fetchone()["n"]

        response = client.post("/api/demo/session")
        assert response.status_code == 429

        with api.db() as con:
            after = con.execute("SELECT COUNT(*) AS n FROM users WHERE id LIKE 'demo-%'").fetchone()["n"]

        assert after == before
