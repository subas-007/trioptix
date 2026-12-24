"""The MCP server: the tools of tools.py, over stdio or streamable HTTP.

Configuration, from the environment:
  TRIOPTIX_URL         the Trioptix address, e.g. https://grc.example.org
  TRIOPTIX_TOKEN       a personal access token (Settings -> Access tokens)
  TRIOPTIX_VERIFY_TLS  "false" to accept a self-signed certificate (a test install only)
"""

from __future__ import annotations

import argparse
import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from trioptix_mcp import tools

INSTRUCTIONS = (
    "Trioptix is a governance, risk and compliance application. These tools reach it as one "
    "person, through their personal access token, so they see and change only what that person "
    "may. Find records with search, read one with get, and use the record's link when you show it."
)
READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)
KINDS = ", ".join(tools.KINDS)


def build(api: tools.Api) -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer("Trioptix", instructions=INSTRUCTIONS, version="0.1.0")

    @server.tool(
        annotations=READ, description=f"Search records by words in their name or reference. Kinds: {KINDS}."
    )
    def search(kind: str, query: str = "", limit: int = 20) -> dict[str, Any]:
        return tools.search(api, kind, query, limit)

    @server.tool(annotations=READ, description=f"Read one record by kind and id. Kinds: {KINDS}.")
    def get(kind: str, id: str) -> dict[str, Any]:
        return tools.get(api, kind, id)

    @server.tool(annotations=READ, description="The dashboard: compliance, risk and control figures.")
    def dashboard() -> dict[str, Any]:
        return tools.dashboard(api)

    @server.tool(annotations=READ, description="X-ray: the inconsistencies Trioptix finds in the records.")
    def xray() -> list[dict[str, Any]]:
        return tools.xray(api)

    @server.tool(
        annotations=WRITE,
        description=(
            "Create an applied control in a domain (find the domain's id with search kind=folders). "
            f"Status: one of {', '.join(tools.STATUSES)}. eta: a date, YYYY-MM-DD, or empty."
        ),
    )
    def create_applied_control(
        name: str, domain_id: str, description: str = "", status: str = "to_do", eta: str = ""
    ) -> dict[str, Any]:
        return tools.create_applied_control(api, name, domain_id, description, status, eta)

    @server.tool(
        annotations=WRITE, description="Change an applied control's name, description, status or eta."
    )
    def update_applied_control(
        id: str,
        name: str = "",
        description: str = "",
        status: str = "",
        eta: str = "",
    ) -> dict[str, Any]:
        return tools.update_applied_control(api, id, name, description, status, eta)

    @server.tool(annotations=WRITE, description="Link a piece of evidence to an applied control.")
    def link_evidence(control_id: str, evidence_id: str) -> dict[str, Any]:
        return tools.link_evidence(api, control_id, evidence_id)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Trioptix MCP server")
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    url, token = os.environ.get("TRIOPTIX_URL", ""), os.environ.get("TRIOPTIX_TOKEN", "")
    if not url or not token:
        parser.error("set TRIOPTIX_URL and TRIOPTIX_TOKEN")
    verify = os.environ.get("TRIOPTIX_VERIFY_TLS", "true").lower() not in ("false", "0", "no")
    server = build(tools.Api(url, token, verify=verify))
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
