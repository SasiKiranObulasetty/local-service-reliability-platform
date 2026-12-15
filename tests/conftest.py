"""Pytest fixtures providing an isolated temporary SQLite database per test."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend import db as db_module  # noqa: E402
from backend.app import app, startup_init  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Create an isolated temporary SQLite DB, seed demo data, and return a FastAPI TestClient."""
    test_db_path = tmp_path / "test_platform.db"
    db_url = f"sqlite:///{test_db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("AUTH_SECRET", "pytest-isolated-secret-key-0123456789")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")

    db_module.configure_database(db_url)
    startup_init(force_seed=True)

    with TestClient(app) as test_client:
        yield test_client

    db_module.engine.dispose()


def login_token(client: TestClient, email: str, password: str = "DemoUser123!") -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
