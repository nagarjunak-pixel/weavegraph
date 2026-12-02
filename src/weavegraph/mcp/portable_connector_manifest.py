"""Vendor-neutral portable MCP + OpenAPI 3.1 connector manifest exporter.

Exports WeaveGraph and custom agent tool contracts into a deterministic, offline-capable
bundle (JSON-RPC MCP tool schemas + OpenAPI 3.1 paths + canonical SHA-256 digest) so teams
avoid proprietary hosted agent runtime lock-in.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PortableConnectorBundle:
    """Deterministic MCP + OpenAPI 3.1 portable tool manifest."""

    service_name: str
    schema_version: str
    offline_capable: bool
    vendor_lock_in: bool
    tool_names: tuple[str, ...]
    mcp_manifest: dict[str, Any]
    openapi_paths: dict[str, Any]
    manifest_sha256: str


def export_portable_connector_manifest(
    *,
    service_name: str = "weavegraph",
    extra_tools: Sequence[dict[str, Any]] = (),
) -> PortableConnectorBundle:
    """Build a canonical offline-capable MCP + OpenAPI 3.1 tool bundle."""
    clean_name = service_name.strip()
    if not clean_name:
        raise ValueError("service_name must be non-empty")

    from weavegraph import __version__
    from weavegraph.mcp.server import MCP_TOOLS

    combined_tools: list[dict[str, Any]] = [dict(t) for t in MCP_TOOLS]
    seen_names = {str(t["name"]) for t in combined_tools}

    for tool in extra_tools:
        name = str(tool.get("name", "")).strip()
        if not name:
            raise ValueError("Each extra tool must define a non-empty 'name'")
        if name in seen_names:
            raise ValueError(f"Duplicate tool name in connector manifest: {name!r}")
        schema = tool.get("inputSchema")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ValueError(f"Tool {name!r} must provide an object JSON Schema in 'inputSchema'")
        seen_names.add(name)
        combined_tools.append(
            {
                "name": name,
                "description": str(tool.get("description", "")),
                "inputSchema": schema,
            }
        )

    combined_tools.sort(key=lambda item: str(item["name"]))
    openapi_paths: dict[str, Any] = {}
    for t in combined_tools:
        t_name = str(t["name"])
        openapi_paths[f"/tools/{t_name}"] = {
            "post": {
                "operationId": t_name,
                "summary": str(t.get("description", "")),
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": t["inputSchema"],
                        }
                    },
                },
                "responses": {
                    "200": {"description": "Deterministic tool execution payload"},
                },
            }
        }

    mcp_manifest: dict[str, Any] = {
        "protocol": "mcp-jsonrpc-2.0",
        "service": clean_name,
        "version": __version__,
        "offline_stdio_supported": True,
        "tools": combined_tools,
    }
    canonical_payload = json.dumps(
        {"mcp": mcp_manifest, "openapi_paths": openapi_paths},
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    return PortableConnectorBundle(
        service_name=clean_name,
        schema_version="1.0",
        offline_capable=True,
        vendor_lock_in=False,
        tool_names=tuple(str(t["name"]) for t in combined_tools),
        mcp_manifest=mcp_manifest,
        openapi_paths=openapi_paths,
        manifest_sha256=digest,
    )
