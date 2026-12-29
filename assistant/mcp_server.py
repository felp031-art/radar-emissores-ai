"""The same tools over MCP, for Claude, Cursor or any other MCP client.

Run: python -m assistant.mcp_server
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from assistant.tools import FUNCTIONS

server = MCPServer("radar-emissores")
for _name, (_function, _schema) in FUNCTIONS.items():
    server.add_tool(_function, name=_name, description=_function.__doc__)

if __name__ == "__main__":
    server.run()
