from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import BasicAuthMiddleware


def test_basic_auth_keeps_health_open():
    mini = FastAPI()

    @mini.get("/health")
    def health():
        return {"ok": True}

    @mini.get("/x")
    def private():
        return {"ok": True}

    mini.add_middleware(BasicAuthMiddleware, username="user", password="test-only")
    client = TestClient(mini)
    assert client.get("/health").status_code == 200
    assert client.get("/x").status_code == 401
    assert client.get("/x", auth=("user", "test-only")).status_code == 200
