"""End-to-end project CRUD via the FastAPI TestClient (real HTTP round-trip)."""
from __future__ import annotations


def test_create_and_get_project(client):
    r = client.post("/api/projects", json={"name": "Demo Board", "description": "d"})
    assert r.status_code == 201
    created = r.json()
    assert created["name"] == "Demo Board"
    assert created["id"]

    r2 = client.get(f"/api/projects/{created['id']}")
    assert r2.status_code == 200
    got = r2.json()
    assert got["id"] == created["id"]
    assert got["name"] == "Demo Board"


def test_list_includes_created(client):
    client.post("/api/projects", json={"name": "A"})
    client.post("/api/projects", json={"name": "B"})
    r = client.get("/api/projects")
    assert r.status_code == 200
    names = [p["name"] for p in r.json()]
    assert "A" in names and "B" in names


def test_update_project(client):
    pid = client.post("/api/projects", json={"name": "Old"}).json()["id"]
    r = client.put(f"/api/projects/{pid}", json={"name": "New", "description": "upd"})
    assert r.status_code == 200
    assert r.json()["name"] == "New"
    assert r.json()["description"] == "upd"


def test_delete_project(client):
    pid = client.post("/api/projects", json={"name": "ToDelete"}).json()["id"]
    r = client.delete(f"/api/projects/{pid}")
    assert r.status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_get_missing_returns_404(client):
    assert client.get("/api/projects/does-not-exist").status_code == 404


def test_create_empty_name_rejected(client):
    r = client.post("/api/projects", json={"name": ""})
    assert r.status_code == 422  # pydantic min_length on the request schema
