import json

import pytest
from fastapi.testclient import TestClient

from cirrus.api.app import create_app

ALEX = {"X-API-Key": "demo-alex-key"}
ADMIN = {"X-API-Key": "demo-admin-key"}


@pytest.fixture(scope="module")
def client(settings, pipeline):
    s = settings.with_overrides({"security": {"allow_debug": True}})
    return TestClient(create_app(s, pipeline))


def test_health_and_auth(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.post("/v1/query", json={"question": "x"}).status_code == 401
    assert client.post("/v1/query", json={"question": "x"}, headers={"X-API-Key": "bad"}).status_code == 401
    assert client.get("/v1/me", headers=ALEX).json()["user_id"] == "alex"


def test_query_and_debug_is_admin_only(client):
    r = client.post(
        "/v1/query",
        json={"question": "How many days of annual leave do employees get?", "as_of": "2026-06-30", "debug": True},
        headers=ALEX,
    )
    body = r.json()
    assert r.status_code == 200 and body["decision"] == "ANSWER" and "debug" not in body


def test_documents_listing_respects_permissions(client):
    ids = {d["document_id"] for d in client.get("/v1/documents", headers=ALEX).json()}
    assert "HR-POL-LEAVE-v3" in ids and "HR-SALARY-BANDS-2026" not in ids and "FIN-EXP-FY2025" not in ids


def test_ingest_requires_admin_and_access_scope(client):
    files = {"file": ("note.md", b"The bike shed is painted green.", "text/markdown")}
    assert client.post("/v1/ingest", files=files, data={"metadata": "{}"}, headers=ALEX).status_code == 403
    assert client.post("/v1/ingest", files=files, data={"metadata": "{}"}, headers=ADMIN).status_code == 400
    meta = json.dumps({"document_id": "SHED", "access_scope": ["all_staff"], "source_type": "knowledge_base"})
    r = client.post("/v1/ingest", files=files, data={"metadata": meta}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["chunks"] == 1
    assert client.delete("/v1/documents/SHED", headers=ADMIN).json() == {"deleted": "SHED"}


def test_ui_served(client):
    assert "CIRRUS-RAG" in client.get("/").text
