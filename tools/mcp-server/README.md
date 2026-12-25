# Trioptix MCP server

A small program that lets an MCP client (Claude Desktop, Claude Code, or any other) work with
Trioptix. It calls the Trioptix REST API with one person's **personal access token**. It holds
no data of its own, and it sees and changes only what that person may.

## Tools

| Tool | What it does |
|---|---|
| `search` | Records of one kind whose name or reference matches, with links |
| `get` | One record by kind and id |
| `dashboard` | The dashboard figures |
| `xray` | The inconsistencies X-ray finds |
| `create_applied_control` | A new applied control in a domain |
| `update_applied_control` | A control's name, description, status or due date |
| `link_evidence` | Links a piece of evidence to a control |

The kinds are `applied-controls`, `risk-scenarios`, `findings`, `incidents`, `vulnerabilities`,
`assets`, `evidences`, `compliance-assessments`, `requirement-assessments`, `vendors` and
`folders` (domains).

The four read tools are marked read-only to the client. The three that write go through the API's
own checks, so the token's user needs the right to change the control.

## Set up

1. In Trioptix, open **Settings → Access tokens** and create a token for the client. Use a person
   whose access fits what the client should do. A reader's token can only read.
2. Install the server (Python 3.12 or later):

   ```sh
   pip install ./tools/mcp-server
   ```

3. Point your client at it. In Claude Desktop's `claude_desktop_config.json`:

   ```json
   {
     "mcpServers": {
       "trioptix": {
         "command": "trioptix-mcp",
         "env": {
           "TRIOPTIX_URL": "https://grc.example.org",
           "TRIOPTIX_TOKEN": "<the token>"
         }
       }
     }
   }
   ```

   With Claude Code: `claude mcp add trioptix --env TRIOPTIX_URL=https://grc.example.org --env TRIOPTIX_TOKEN=<the token> -- trioptix-mcp`.

To serve several clients over HTTP instead of stdio, run
`trioptix-mcp --transport streamable-http --host 127.0.0.1 --port 8765`. It listens on localhost;
put it behind your own proxy with TLS before you open it to others.

For a test install with a self-signed certificate only, set `TRIOPTIX_VERIFY_TLS=false`.

## Revoking

Revoke the token in **Settings → Access tokens**. From the next call, the server is refused.

## Tests

The tools are plain functions in `trioptix_mcp/tools.py`. Trioptix's backend suite runs them
against the real API (`backend/assistant/tests/test_mcp_server.py`).

## Licence

Apache-2.0, like Trioptix. It depends on the MCP Python SDK (MIT) and httpx (BSD-3-Clause).
