"""WeaveGraph: Semantic Code-Graph Worktree Scheduler & 3-Way AST Merge Verifier."""

__version__ = "1.1.0"

from weavegraph.mcp.portable_connector_manifest import (
    PortableConnectorBundle,
    export_portable_connector_manifest,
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
    "EdgeKind",
    "ImpactReport",
    "MergeVerdict",
    "MergeVerificationReport",
    "PortableConnectorBundle",
    "RepoGraphSummary",
    "ScopedStateEnvelope",
    "SemanticConflict",
    "SymbolKind",
    "SymbolNode",
    "TaskItem",
    "WaveStageTask",
    "WorktreePlan",
    "export_portable_connector_manifest",
    "schedule_plan_build_validate_waves",
]
