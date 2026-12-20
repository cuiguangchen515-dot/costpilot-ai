"""P0-MVP.4 `/api/design` 验收测试。

使用真实 DesignStore + 真实编排器 + 假适配器，验证 API 只做调用与读取，
不重新实现设计逻辑，也不依赖真实 EDA/ngspice。
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import design as design_api
from app.design.adapters import CallableAdapter, StageOutcome
from app.design.models import STAGE_ORDER
from app.design.orchestrator import DesignOrchestrator
from app.design.store import DesignStore
from app.main import create_app


@pytest.fixture
def design_client(tmp_path: Path):
    store = DesignStore(tmp_path / "designs", fsync=False)
    orchestrator = DesignOrchestrator(store)
    for stage in STAGE_ORDER:
        orchestrator.register(
            CallableAdapter(stage, lambda ctx, key=stage: StageOutcome.passed({"stage": key}))
        )
    app = create_app()
    app.dependency_overrides[design_api.get_store] = lambda: store
    app.dependency_overrides[design_api.get_orchestrator] = lambda: orchestrator
    return TestClient(app), store


def _wait(client: TestClient, design_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        payload = client.get(f"/api/design/tasks/{design_id}").json()
        if not payload.get("running"):
            return payload
        time.sleep(0.02)
    raise AssertionError(f"design {design_id} did not finish")


def test_create_task_without_auto_run(design_client):
    client, _ = design_client
    response = client.post(
        "/api/design/tasks",
        json={"requirement": "RC低通滤波器，截止频率2kHz", "auto_run": False},
    )
    assert response.status_code == 201
    task = response.json()
    assert task["design_id"].startswith("d-")
    assert task["overall_status"] == "CREATED"
    assert task["running"] is False
    assert len(task["stages"]) == 10


def test_inputs_then_background_run_and_artifacts(design_client):
    client, _ = design_client
    created = client.post(
        "/api/design/tasks", json={"requirement": "RC低通滤波器，截止频率2kHz"}
    ).json()
    design_id = created["design_id"]
    assert created["running"] is True

    supplied = client.post(
        f"/api/design/tasks/{design_id}/inputs",
        json={"source_impedance": 100, "load": 100000},
    )
    assert supplied.status_code in (200, 409)
    task = _wait(client, design_id)
    assert task["overall_status"] == "PASS"
    assert all(stage["status"] == "PASS" for stage in task["stages"][:9])

    artifacts = client.get(f"/api/design/tasks/{design_id}/artifacts").json()
    kinds = {item["kind"] for item in artifacts}
    assert {"requirement_ir", "parameter_report", "validation_report"} <= kinds

    content = client.get(f"/api/design/tasks/{design_id}/artifacts/parameter_report")
    assert content.status_code == 200
    assert content.json()["stage"] == "PARAMETER_CALC"

    stages = client.get(f"/api/design/tasks/{design_id}/stages").json()
    assert stages[0]["stage_key"] == "REQUIREMENT"
    stage = client.get(f"/api/design/tasks/{design_id}/stages/PARAMETER_CALC").json()
    assert stage["status"] == "PASS"

    trace = client.get(f"/api/design/tasks/{design_id}/trace").json()
    assert trace and trace[0]["run_id"] == design_id
    assert any(event["event_type"] == "STAGE_END" for event in trace)


def test_retry_endpoint(design_client):
    client, _ = design_client
    created = client.post(
        "/api/design/tasks", json={"requirement": "RC低通滤波器，截止频率1kHz", "auto_run": False}
    ).json()
    response = client.post(
        f"/api/design/tasks/{created['design_id']}/retry",
        json={"source_impedance": 100, "load": 100000},
    )
    assert response.status_code == 200
    task = _wait(client, created["design_id"])
    assert task["overall_status"] == "PASS"


def test_file_endpoint_rejects_traversal(design_client):
    client, _ = design_client
    created = client.post(
        "/api/design/tasks", json={"requirement": "RC低通滤波器，截止频率1kHz", "auto_run": False}
    ).json()
    response = client.get(
        f"/api/design/tasks/{created['design_id']}/files/../../../etc/passwd"
    )
    assert response.status_code == 404


def test_modify_requires_parent_pass(design_client):
    client, _ = design_client
    created = client.post(
        "/api/design/tasks", json={"requirement": "RC低通滤波器，截止频率1kHz", "auto_run": False}
    ).json()
    response = client.post(
        f"/api/design/tasks/{created['design_id']}/modify",
        json={"requirement": "把 C1 换成 22nF", "change": {"refdes": "C1"}},
    )
    assert response.status_code == 409


def test_modify_creates_child_task(design_client):
    client, _ = design_client
    parent = client.post(
        "/api/design/tasks", json={"requirement": "RC低通滤波器，截止频率1kHz"}
    ).json()
    parent = _wait(client, parent["design_id"])
    assert parent["overall_status"] == "PASS"

    response = client.post(
        f"/api/design/tasks/{parent['design_id']}/modify",
        json={
            "requirement": "把 C1 换成 22nF",
            "change": {"refdes": "C1", "new_device_key": "C_22N", "new_value": "22nF"},
        },
    )
    assert response.status_code == 201
    child = response.json()
    assert child["task_type"] == "MODIFY_DESIGN"
    assert child["design_id"] != parent["design_id"]
    child = _wait(client, child["design_id"])
    assert child["overall_status"] == "PASS"
    assert child["stages"][-1]["stage_key"] == "MODIFICATION"
    assert child["stages"][-1]["status"] == "PASS"


def test_unknown_task_returns_404(design_client):
    client, _ = design_client
    assert client.get("/api/design/tasks/d-00000000000000000000000000000000").status_code == 404
