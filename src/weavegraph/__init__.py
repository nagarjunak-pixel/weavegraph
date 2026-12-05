"""WeaveGraph: Semantic Code-Graph Worktree Scheduler & 3-Way AST Merge Verifier."""

__version__ = "1.2.0"

from weavegraph.mcp.portable_connector_manifest import (
    PortableConnectorBundle,
    export_portable_connector_manifest,
)
from weavegraph.scheduler.drift_advisor import (
    DriftAdvisorVerdict,
    DriftMonitorAdvisorGate,
    SessionDriftSummary,
    TrajectoryStepTrace,
)
from weavegraph.scheduler.scoped_state_envelope import (
    ScopedStateEnvelope,
    WaveStageTask,
    schedule_plan_build_validate_waves,
)
from weavegraph.types import (
    AgentLane,
    ConflictKind,
    DependencyEdge,
    EdgeKind,
    ImpactReport,
    MergeVerdict,
    MergeVerificationReport,
    RepoGraphSummary,
    SemanticConflict,
    SymbolKind,
    SymbolNode,
    TaskItem,
    WorktreePlan,
)

__all__ = [
    "__version__",
    "AgentLane",
    "ConflictKind",
    "DependencyEdge",
    "DriftAdvisorVerdict",
    "DriftMonitorAdvisorGate",
    "EdgeKind",
    "ImpactReport",
    "MergeVerdict",
    "MergeVerificationReport",
    "PortableConnectorBundle",
    "RepoGraphSummary",
    "ScopedStateEnvelope",
    "SemanticConflict",
    "SessionDriftSummary",
    "SymbolKind",
    "SymbolNode",
    "TaskItem",
    "TrajectoryStepTrace",
    "WaveStageTask",
    "WorktreePlan",
    "export_portable_connector_manifest",
    "schedule_plan_build_validate_waves",
]
