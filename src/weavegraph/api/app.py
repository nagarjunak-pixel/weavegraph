"""FastAPI service endpoints for WeaveGraph."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from weavegraph import __version__
from weavegraph.demo import run_demo_bundle
from weavegraph.indexer import build_file_graph, compute_blast_radius, summarize_graph
from weavegraph.kernels import backend_name
from weavegraph.mcp.portable_connector_manifest import export_portable_connector_manifest
from weavegraph.merge import verify_three_way_merge
from weavegraph.scheduler import plan_worktrees
from weavegraph.scheduler.drift_advisor import (
    DriftMonitorAdvisorGate,
    TrajectoryStepTrace,
)
from weavegraph.scheduler.scoped_state_envelope import (
    AgentRole,
    ScopedStateEnvelope,
    StageKind,
    WaveStageTask,
    schedule_plan_build_validate_waves,
)
from weavegraph.types import (
    ImpactReport,
    MergeVerificationReport,
    RepoGraphSummary,
    TaskItem,
    WorktreePlan,
)


class IndexRequest(BaseModel):
    files: dict[str, str]


class BlastRadiusRequest(BaseModel):
    files: dict[str, str]
    seed_files: list[str]


class PlanRequest(BaseModel):
    files: dict[str, str]
    num_agents: int = Field(default=3, ge=1, le=32)
    tasks: list[TaskItem] = Field(default_factory=list)


class VerifyMergeRequest(BaseModel):
    base_tree: dict[str, str]
    agent_a_tree: dict[str, str]
    agent_b_tree: dict[str, str]
    agent_a_name: str = "agent-a"
    agent_b_name: str = "agent-b"


class WaveStageTaskInput(BaseModel):
    task_id: str = Field(min_length=1)
    stage: StageKind
    depends_on: list[str] = Field(default_factory=list)


class StateEnvelopeApplyRequest(BaseModel):
    initial_entries: dict[str, Any] = Field(default_factory=dict)
    role: AgentRole
    lane_id: str = Field(min_length=1)
    updates: dict[str, Any]
    stage_tasks: list[WaveStageTaskInput] | None = None


class ConnectorExportRequest(BaseModel):
    service_name: str = "weavegraph"
    extra_tools: list[dict[str, Any]] = Field(default_factory=list)


class StepTracePayload(BaseModel):
    step_index: int = Field(ge=0)
    step_summary: str = Field(min_length=1)
    touched_paths: list[str] = Field(default_factory=list)
    repeated_error_count: int = Field(default=0, ge=0)
    checks_passed: bool = True


class DriftAdvisorRequest(BaseModel):
    goal_text: str = Field(min_length=1)
    allowed_paths: list[str] = Field(min_length=1)
    escalation_threshold: float = Field(default=45.0, ge=5.0, le=95.0)
    steps: list[StepTracePayload] = Field(min_length=1)


def create_app() -> FastAPI:
    """Create configured FastAPI application."""
    application = FastAPI(
        title="WeaveGraph API",
        version=__version__,
        description="Semantic Code-Graph Worktree Scheduler & 3-Way AST Merge Verifier",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "backend": backend_name()}

    @application.get("/api/v1/demo")
    def demo() -> dict[str, Any]:
        return run_demo_bundle()

    @application.post("/api/v1/index", response_model=RepoGraphSummary)
    def index_files(req: IndexRequest) -> RepoGraphSummary:
        graph = build_file_graph(req.files)
        return summarize_graph(graph)

    @application.post("/api/v1/blast-radius", response_model=ImpactReport)
    def blast_radius_endpoint(req: BlastRadiusRequest) -> ImpactReport:
        graph = build_file_graph(req.files)
        return compute_blast_radius(graph, req.seed_files)

    @application.post("/api/v1/plan", response_model=WorktreePlan)
    def plan_endpoint(req: PlanRequest) -> WorktreePlan:
        graph = build_file_graph(req.files)
        return plan_worktrees(graph, num_agents=req.num_agents, tasks=req.tasks)

    @application.post("/api/v1/verify-merge", response_model=MergeVerificationReport)
    def verify_merge_endpoint(req: VerifyMergeRequest) -> MergeVerificationReport:
        return verify_three_way_merge(
            req.base_tree,
            req.agent_a_tree,
            req.agent_b_tree,
            agent_a_name=req.agent_a_name,
            agent_b_name=req.agent_b_name,
        )

    @application.post("/api/v1/state-envelope/apply")
    def apply_state_envelope_endpoint(req: StateEnvelopeApplyRequest) -> dict[str, Any]:
        try:
            env = ScopedStateEnvelope(entries=req.initial_entries)
            next_env = env.apply_patch(
                role=req.role,
                lane_id=req.lane_id,
                updates=req.updates,
            )
            waves: list[list[str]] | None = None
            if req.stage_tasks:
                scheduled = schedule_plan_build_validate_waves(
                    [
                        WaveStageTask(
                            task_id=t.task_id,
                            stage=t.stage,
                            depends_on=tuple(t.depends_on),
                        )
                        for t in req.stage_tasks
                    ]
                )
                waves = [list(w) for w in scheduled]
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "entries": dict(next_env.entries),
            "state_digest_sha256": next_env.state_digest_sha256(),
            "scheduled_waves": waves,
        }

    @application.post("/api/v1/connectors/export")
    def export_connectors_endpoint(req: ConnectorExportRequest) -> dict[str, Any]:
        try:
            bundle = export_portable_connector_manifest(
                service_name=req.service_name,
                extra_tools=req.extra_tools,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "service_name": bundle.service_name,
            "schema_version": bundle.schema_version,
            "offline_capable": bundle.offline_capable,
            "vendor_lock_in": bundle.vendor_lock_in,
            "tool_names": list(bundle.tool_names),
            "manifest_sha256": bundle.manifest_sha256,
            "openapi_path_count": len(bundle.openapi_paths),
        }

    @application.post("/api/v1/drift-advisor")
    def drift_advisor_endpoint(req: DriftAdvisorRequest) -> dict[str, Any]:
        try:
            gate = DriftMonitorAdvisorGate(
                goal_text=req.goal_text,
                allowed_paths=req.allowed_paths,
                escalation_threshold=req.escalation_threshold,
            )
            summary = gate.evaluate_session(
                [
                    TrajectoryStepTrace(
                        step_index=s.step_index,
                        step_summary=s.step_summary,
                        touched_paths=tuple(s.touched_paths),
                        repeated_error_count=s.repeated_error_count,
                        checks_passed=s.checks_passed,
                    )
                    for s in req.steps
                ]
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "total_steps": summary.total_steps,
            "advisor_escalations": summary.advisor_escalations,
            "advisor_escalation_rate": summary.advisor_escalation_rate,
            "total_unrequested_files": summary.total_unrequested_files,
            "task_check_pass_rate": summary.task_check_pass_rate,
            "verdicts": [
                {
                    "step_index": v.step_index,
                    "drift_score": v.drift_score,
                    "unrequested_files": list(v.unrequested_files),
                    "unrequested_file_delta": v.unrequested_file_delta,
                    "escalate_to_frontier_advisor": v.escalate_to_frontier_advisor,
                    "decision": v.decision,
                }
                for v in summary.verdicts
            ],
        }

    return application


app = create_app()
