"""Tests for out-of-session DriftMonitorAdvisorGate (v1.2.0, arXiv:2612.06122)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from weavegraph import DriftMonitorAdvisorGate, TrajectoryStepTrace
from weavegraph.api.app import create_app


def test_drift_advisor_clean_session_vs_unrequested_edits_and_thrash() -> None:
    gate = DriftMonitorAdvisorGate(
        goal_text="Implement OData pagination cursor inside src/odata/pagination.py and tests",
        allowed_paths=["src/odata/pagination.py", "tests"],
        escalation_threshold=45.0,
    )
    clean_steps = [
        TrajectoryStepTrace(
            step_index=i,
            step_summary="Implement OData pagination cursor and run tests",
            touched_paths=("src/odata/pagination.py", "tests/test_pagination.py"),
            repeated_error_count=0,
            checks_passed=True,
        )
        for i in range(49)
    ]
    drifting_step = TrajectoryStepTrace(
        step_index=49,
        step_summary="Unrelated refactor Retry failure loop",
        touched_paths=("src/odata/pagination.py",),
        repeated_error_count=2,
        checks_passed=False,
    )
    summary = gate.evaluate_session([*clean_steps, drifting_step])
    assert summary.total_steps == 50
    assert summary.advisor_escalations == 1
    assert summary.advisor_escalation_rate == pytest.approx(0.02)
    assert summary.total_unrequested_files == 0

    rogue = gate.evaluate_step(
        TrajectoryStepTrace(
            step_index=3,
            step_summary="Implement OData pagination cursor and tweak auth config",
            touched_paths=("src/odata/pagination.py", "src/auth/config.py"),
        )
    )
    assert rogue.decision == "HALT_UNREQUESTED_FILE_MUTATION"
    assert rogue.unrequested_files == ("src/auth/config.py",)
    assert rogue.escalate_to_frontier_advisor is True


def test_drift_advisor_validation_errors() -> None:
    with pytest.raises(ValueError):
        DriftMonitorAdvisorGate(goal_text="   ", allowed_paths=["src"])
    with pytest.raises(ValueError):
        DriftMonitorAdvisorGate(goal_text="a b", allowed_paths=["src"])
    with pytest.raises(ValueError):
        DriftMonitorAdvisorGate(goal_text="valid goal text", allowed_paths=[])
    with pytest.raises(ValueError):
        DriftMonitorAdvisorGate(goal_text="valid goal text", allowed_paths=["   "])
    with pytest.raises(ValueError):
        DriftMonitorAdvisorGate(
            goal_text="valid goal text", allowed_paths=["src"], escalation_threshold=99.0
        )

    gate = DriftMonitorAdvisorGate(goal_text="valid goal text", allowed_paths=["src/app.py"])
    with pytest.raises(ValueError):
        gate.evaluate_step(TrajectoryStepTrace(step_index=-1, step_summary="valid"))
    with pytest.raises(ValueError):
        gate.evaluate_session([])


def test_drift_advisor_fastapi_endpoint() -> None:
    client = TestClient(create_app())
    ok = client.post(
        "/api/v1/drift-advisor",
        json={
            "goal_text": "Update worktree scheduler partition logic",
            "allowed_paths": ["src/weavegraph/scheduler"],
            "steps": [
                {
                    "step_index": 0,
                    "step_summary": "Update worktree scheduler partition logic",
                    "touched_paths": ["src/weavegraph/scheduler/planner.py"],
                }
            ],
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["advisor_escalations"] == 0
    assert body["verdicts"][0]["decision"] == "SCOPE_CLEAN_CONTINUE"

    bad = client.post(
        "/api/v1/drift-advisor",
        json={
            "goal_text": "a b",
            "allowed_paths": ["src"],
            "steps": [{"step_index": 0, "step_summary": "x"}],
        },
    )
    assert bad.status_code == 422
