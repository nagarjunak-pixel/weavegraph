"""Scoped state envelopes (app:/user:/session:) & Plan -> Build -> Validate wave scheduling.

Enforces two multi-agent orchestration invariants inspired by Google ADK, Orca, and OpenCode:
1. ``ScopedStateEnvelope``: immutable copy-on-write state container separating ``app:*``,
   ``user:*``, and ``session:<lane_id>:*`` keys so parallel ``builder`` and ``validator``
   lanes cannot overwrite global configuration, user preferences, or sibling worktree state.
2. ``schedule_plan_build_validate_waves``: Kahn topological scheduler enforcing strict
   ``plan -> build -> validate`` stage monotonicity alongside explicit task dependencies.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

AgentRole = Literal["orchestrator", "planner", "builder", "validator"]
StageKind = Literal["plan", "build", "validate"]

_STAGE_ORDER: dict[StageKind, int] = {
    "plan": 0,
    "build": 1,
    "validate": 2,
}


@dataclass(frozen=True, slots=True)
class WaveStageTask:
    """Task node annotated with an explicit lifecycle stage and upstream dependencies."""

    task_id: str
    stage: StageKind
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScopedStateEnvelope:
    """Immutable copy-on-write multi-agent state store with strict prefix write ACLs."""

    entries: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        copied = dict(self.entries)
        for key in copied:
            self._validate_key_syntax(key)
        object.__setattr__(self, "entries", copied)

    @staticmethod
    def _validate_key_syntax(key: str) -> tuple[str, str]:
        parts = key.split(":", 2)
        if len(parts) < 2 or parts[0] not in ("app", "user", "session") or not parts[1].strip():
            raise ValueError(
                f"State key {key!r} must use 'app:<name>', 'user:<name>', or 'session:<lane>:<name>'"
            )
        if parts[0] == "session" and (len(parts) < 3 or not parts[2].strip()):
            raise ValueError(
                f"Session key {key!r} must include lane namespace 'session:<lane_id>:<name>'"
            )
        return parts[0], parts[1]

    @classmethod
    def check_write_permission(cls, *, role: AgentRole, lane_id: str, key: str) -> None:
        """Verify that ``role`` running in ``lane_id`` is authorized to mutate ``key``."""
        if not lane_id.strip():
            raise ValueError("lane_id must be non-empty")
        scope, second = cls._validate_key_syntax(key)
        if role == "orchestrator":
            return
        if scope in ("app", "user"):
            raise PermissionError(
                f"Role {role!r} (lane {lane_id!r}) cannot mutate {scope}:* key {key!r}"
            )
        if role == "planner":
            if second not in ("plan", lane_id):
                raise PermissionError(
                    f"Planner lane {lane_id!r} can only write 'session:plan:*' or 'session:{lane_id}:*'"
                )
            return
        # builder or validator: strictly confined to their own lane_id
        if second != lane_id:
            raise PermissionError(
                f"Role {role!r} in lane {lane_id!r} cannot mutate sibling key {key!r}"
            )

    def apply_patch(
        self,
        *,
        role: AgentRole,
        lane_id: str,
        updates: Mapping[str, Any],
    ) -> ScopedStateEnvelope:
        """Atomically validate all keys in ``updates`` and return a new immutable envelope."""
        if not updates:
            raise ValueError("updates must be non-empty")
        for key in updates:
            self.check_write_permission(role=role, lane_id=lane_id, key=key)
        merged = dict(self.entries)
        merged.update(updates)
        return ScopedStateEnvelope(entries=merged)

    def state_digest_sha256(self) -> str:
        """Canonical SHA-256 digest of all scoped state entries."""
        canonical = json.dumps(
            dict(sorted(self.entries.items())), sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def schedule_plan_build_validate_waves(
    tasks: Sequence[WaveStageTask],
) -> tuple[tuple[str, ...], ...]:
    """Schedule tasks into parallel waves respecting dependencies and Plan->Build->Validate order."""
    if not tasks:
        raise ValueError("tasks must be non-empty")

    by_id: dict[str, WaveStageTask] = {}
    for t in tasks:
        if not t.task_id.strip():
            raise ValueError("task_id must be non-empty")
        if t.task_id in by_id:
            raise ValueError(f"Duplicate task_id: {t.task_id!r}")
        by_id[t.task_id] = t

    indegree: dict[str, int] = {tid: 0 for tid in by_id}
    dependents: dict[str, list[str]] = {tid: [] for tid in by_id}

    for tid, task in by_id.items():
        for dep in task.depends_on:
            if dep not in by_id:
                raise ValueError(f"Task {tid!r} depends on unknown task {dep!r}")
            dep_task = by_id[dep]
            if _STAGE_ORDER[dep_task.stage] > _STAGE_ORDER[task.stage]:
                raise ValueError(
                    f"Lifecycle inversion: {task.stage!r} task {tid!r} cannot depend on "
                    f"later-stage {dep_task.stage!r} task {dep!r}"
                )
            dependents[dep].append(tid)
            indegree[tid] += 1

    # Also enforce global barrier: all 'plan' tasks precede 'build', and all 'build' precede 'validate'
    stage_groups: dict[StageKind, list[str]] = {"plan": [], "build": [], "validate": []}
    for tid, task in by_id.items():
        stage_groups[task.stage].append(tid)

    stage_transitions: tuple[tuple[StageKind, StageKind], ...] = (
        ("plan", "build"),
        ("build", "validate"),
    )
    for earlier, later in stage_transitions:
        for e_id in stage_groups[earlier]:
            for l_id in stage_groups[later]:
                if l_id not in dependents[e_id]:
                    dependents[e_id].append(l_id)
                    indegree[l_id] += 1

    waves: list[tuple[str, ...]] = []
    remaining = set(by_id.keys())
    while remaining:
        ready = sorted(tid for tid in remaining if indegree[tid] == 0)
        if not ready:
            raise ValueError("Dependency cycle detected in wave stage tasks")
        waves.append(tuple(ready))
        for tid in ready:
            remaining.remove(tid)
            for nxt in dependents[tid]:
                indegree[nxt] -= 1

    return tuple(waves)
