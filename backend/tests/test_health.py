"""Health endpoint smoke test."""
from __future__ import annotations


def test_health_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["service"] == "CostPilot AI"
    # Phase 1: engines must report as not implemented, not faked.
    assert body["modules"]["schematic_engine"] == "not_implemented"
    assert body["modules"]["project_crud"] is True
