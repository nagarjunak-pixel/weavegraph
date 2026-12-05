# WeaveGraph

**Semantic Code-Graph Worktree Scheduler, Min-Cut Multi-Agent Task Partitioner & 3-Way AST Semantic Merge Verifier**

WeaveGraph addresses a core failure mode in parallel multi-agent software engineering: coding agents (`Claude Code`, `Codex`, `OpenCode`, `Orca`) running in `git worktree` lanes frequently edit coupled files and pass text-based `git merge` cleanly while silently breaking function signatures, keyword parameters, imports, or schema fields.

## Key Capabilities

1. **Native C++20 CSR Graph Engine (`csrc/weavegraph_kernels.cpp`):**
   - Iterative **Tarjan Strongly Connected Components** ($O(V+E)$)
   - Shortest-hop **Reverse-Dependency Blast Radius BFS**
   - **Fiduccia-Mattheyses / Kernighan-Lin Min-Cut Partitioning** minimizing cross-agent coupling across $K$ parallel git worktrees
   - **Topological Dependency Wave Scheduling** over condensed SCC DAGs
2. **3-Way Semantic AST Merge Verifier (`verify-merge`):**
   - Catches 5 classes of silent cross-agent contract breaks invisible to `git merge`: `SIGNATURE_ARITY_BREAK`, `REMOVED_KEYWORD_PARAM`, `DANGLING_IMPORT_OR_SYMBOL`, `CONTRACT_FIELD_REMOVED`, and `DUPLICATE_DEFINITION_CLASH`.
3. **Drop-In CLI, FastAPI REST Server & Stdio MCP Server (`.mcp.json`):**
   - Exposes `weavegraph_index_repo`, `weavegraph_blast_radius`, `weavegraph_plan_worktrees`, and `weavegraph_verify_merge` to Claude Code, Cursor, and Codex.
4. **Interactive React 18 + TypeScript Workbench (`ui/`):**
   - Visualizes worktree lanes, cross-agent coupling reduction, semantic merge violations, and blast-radius hops.
5. **`v1.1.0` — Scoped State Envelopes (`app:`/`user:`/`session:`), `Plan -> Build -> Validate` Wave Barrier & Portable MCP/OpenAPI Connectors:**
   - `ScopedStateEnvelope` (`src/weavegraph/scheduler/scoped_state_envelope.py`): immutable copy-on-write state store preventing `builder` and `validator` lanes from mutating global `app:*`, `user:*`, or sibling `session:<other_lane>:*` state, paired with `schedule_plan_build_validate_waves`.
   - `export_portable_connector_manifest` (`src/weavegraph/mcp/portable_connector_manifest.py`): vendor-neutral, offline-capable MCP + OpenAPI 3.1 connector bundle exporter (`SHA-256` attested) avoiding proprietary hosted runtime lock-in.
6. **`v1.2.0` — Out-of-Session Trajectory Drift Scorer & Exception-Only Frontier Escalation (`src/weavegraph/scheduler/drift_advisor.py`, `POST /api/v1/drift-advisor`):**
   - `DriftMonitorAdvisorGate` (`arXiv:2612.06122`): scores coding-agent steps from `0` to `100` outside the worker session, escalating to a heavyweight frontier advisor only when drift crosses threshold while enforcing zero unrequested file edits (`unrequested_file_delta == 0`).

## Quickstart

```bash
uv sync --python 3.13 --all-extras
uv run weavegraph demo
uv run weavegraph scan .
uv run weavegraph plan . --agents 3
uv run weavegraph serve --port 8150
```

## Verification & Quality Gates

```bash
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src tests
uv run pytest --cov=weavegraph --cov-report=term-missing --cov-fail-under=95
cd ui && npm ci && npm run build
```

---

## Author & Portfolio
Built by **[Nagarjuna Reddy Kamireddy](https://nagarjunak-pixel.github.io/)** (*Nagarjuna Kamireddy / Nagarjuna K*) — Lead AI Architect (22 years across Enterprise Data, SAP HANA & Production AI; AWS Certified Solutions Architect – Professional & NVIDIA-Certified Professional: Agentic AI).

- **Portfolio & Technical Articles:** [nagarjunak-pixel.github.io](https://nagarjunak-pixel.github.io/) · [Architecture Articles](https://nagarjunak-pixel.github.io/articles.html) · [Field Guides](https://nagarjunak-pixel.github.io/handbooks.html)
- **LinkedIn:** [linkedin.com/in/nagarjuna-kamireddy](https://www.linkedin.com/in/nagarjuna-kamireddy/)
