"""Tests for ScopedStateEnvelope, Plan->Build->Validate waves, and portable MCP connectors."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from weavegraph.api.app import create_app
from weavegraph.mcp.portable_connector_manifest import export_portable_connector_manifest
from weavegraph.scheduler.scoped_state_envelope import (
    ScopedStateEnvelope,
    WaveStageTask,
    schedule_plan_build_validate_waves,
)


def test_scoped_state_envelope_enforces_write_acls_and_immutability() -> None:
    base = ScopedStateEnvelope(
        entries={"app:repo_branch": "main", "user:theme": "dark", "session:lane-1:step": 0}
    )
    d0 = base.state_digest_sha256()

    # Orchestrator can update app/user/session
    orch = base.apply_patch(
        role="orchestrator",
        lane_id="coord",
        updates={"app:repo_branch": "release/1.1"},
    )
    assert orch.entries["app:repo_branch"] == "release/1.1"
    assert base.entries["app:repo_branch"] == "main"
    assert orch.state_digest_sha256() != d0

    # Planner can write session:plan:* or its own lane, not app:* or sibling lane
    plan_env = orch.apply_patch(
        role="planner",
        lane_id="planner-a",
        updates={"session:plan:dag_ready": True, "session:planner-a:notes": "ok"},
    )
    assert plan_env.entries["session:plan:dag_ready"] is True

    with pytest.raises(PermissionError, match="Planner lane"):
        plan_env.apply_patch(
            role="planner",
            lane_id="planner-a",
            updates={"session:lane-1:step": 99},
        )

    # Builder confined to own lane
    b_env = plan_env.apply_patch(
        role="builder",
        lane_id="lane-1",
        updates={"session:lane-1:step": 2},
    )
    assert b_env.entries["session:lane-1:step"] == 2

    with pytest.raises(PermissionError, match="cannot mutate app"):
        b_env.apply_patch(
            role="builder",
            lane_id="lane-1",
            updates={"app:repo_branch": "hacked"},
        )
    with pytest.raises(PermissionError, match="sibling key"):
        b_env.apply_patch(
            role="validator",
            lane_id="val-1",
            updates={"session:lane-1:step": 3},
        )

    # Syntax & input validation
    with pytest.raises(ValueError, match="State key"):
        ScopedStateEnvelope(entries={"invalid_prefix:x": 1})
    with pytest.raises(ValueError, match="Session key"):
        ScopedStateEnvelope(entries={"session:only_two_parts": 1})
    with pytest.raises(ValueError, match="lane_id"):
        base.apply_patch(role="builder", lane_id="  ", updates={"session:a:b": 1})
    with pytest.raises(ValueError, match="updates"):
        base.apply_patch(role="builder", lane_id="a", updates={})


def test_schedule_plan_build_validate_waves_and_guards() -> None:
    waves = schedule_plan_build_validate_waves(
        [
            WaveStageTask("plan-api", "plan"),
            WaveStageTask("plan-db", "plan"),
            WaveStageTask("build-db", "build", depends_on=("plan-db",)),
            WaveStageTask("build-api", "build", depends_on=("build-db",)),
            WaveStageTask("val-e2e", "validate", depends_on=("build-api",)),
        ]
    )
    assert waves == (
        ("plan-api", "plan-db"),
        ("build-db",),
        ("build-api",),
        ("val-e2e",),
    )

    with pytest.raises(ValueError, match="non-empty"):
        schedule_plan_build_validate_waves([])
    with pytest.raises(ValueError, match="task_id"):
        schedule_plan_build_validate_waves([WaveStageTask("  ", "plan")])
    with pytest.raises(ValueError, match="Duplicate"):
        schedule_plan_build_validate_waves(
            [WaveStageTask("t1", "plan"), WaveStageTask("t1", "build")]
        )
    with pytest.raises(ValueError, match="unknown task"):
        schedule_plan_build_validate_waves([WaveStageTask("t1", "build", depends_on=("ghost",))])
    with pytest.raises(ValueError, match="Lifecycle inversion"):
        schedule_plan_build_validate_waves(
            [
                WaveStageTask("b1", "build"),
                WaveStageTask("p1", "plan", depends_on=("b1",)),
            ]
        )
    with pytest.raises(ValueError, match="cycle"):
        schedule_plan_build_validate_waves(
            [
                WaveStageTask("b1", "build", depends_on=("b2",)),
                WaveStageTask("b2", "build", depends_on=("b1",)),
            ]
        )


def test_portable_connector_manifest_and_api_endpoints() -> None:
    bundle = export_portable_connector_manifest(
        service_name="weavegraph",
        extra_tools=[
            {
                "name": "custom_lint_gate",
                "description": "Run custom lint checks",
                "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}},
            }
        ],
    )
    assert bundle.offline_capable is True
    assert bundle.vendor_lock_in is False
    assert "custom_lint_gate" in bundle.tool_names
    assert "/tools/weavegraph_verify_merge" in bundle.openapi_paths
    assert len(bundle.manifest_sha256) == 64

    with pytest.raises(ValueError, match="service_name"):
        export_portable_connector_manifest(service_name="  ")
    with pytest.raises(ValueError, match="non-empty 'name'"):
        export_portable_connector_manifest(extra_tools=[{"name": ""}])
    with pytest.raises(ValueError, match="Duplicate tool"):
        export_portable_connector_manifest(
            extra_tools=[{"name": "weavegraph_index_repo", "inputSchema": {"type": "object"}}]
        )
    with pytest.raises(ValueError, match="object JSON Schema"):
        export_portable_connector_manifest(
            extra_tools=[{"name": "bad_schema", "inputSchema": {"type": "array"}}]
        )

    client = TestClient(create_app())
    r_ok = client.post(
        "/api/v1/state-envelope/apply",
        json={
            "initial_entries": {"app:env": "prod"},
            "role": "builder",
            "lane_id": "lane-2",
            "updates": {"session:lane-2:status": "compiled"},
            "stage_tasks": [
                {"task_id": "p1", "stage": "plan"},
                {"task_id": "b1", "stage": "build", "depends_on": ["p1"]},
            ],
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["scheduled_waves"] == [["p1"], ["b1"]]

    r_403 = client.post(
        "/api/v1/state-envelope/apply",
        json={
            "initial_entries": {"app:env": "prod"},
            "role": "builder",
            "lane_id": "lane-2",
            "updates": {"app:env": "staging"},
        },
    )
    assert r_403.status_code == 403

    r_422 = client.post(
        "/api/v1/state-envelope/apply",
        json={
            "role": "builder",
            "lane_id": "lane-2",
            "updates": {},
        },
    )
    assert r_422.status_code == 422

    r_conn = client.post(
        "/api/v1/connectors/export",
        json={"service_name": "weavegraph"},
    )
    assert r_conn.status_code == 200
    assert r_conn.json()["offline_capable"] is True

    r_conn_err = client.post(
        "/api/v1/connectors/export",
        json={"service_name": "   "},
    )
    assert r_conn_err.status_code == 422
