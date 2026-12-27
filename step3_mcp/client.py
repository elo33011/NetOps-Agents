"""Call the MCP server by hand, with no model involved.

  python -m step3_mcp.client                      # list the tools
  python -m step3_mcp.client list_devices
  python -m step3_mcp.client run_show_commands '{"device": "leaf1", "commands": ["show vlan"]}'
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    server = StdioServerParameters(command=sys.executable, args=["-m", "step3_mcp.server"], cwd=ROOT)
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        if len(sys.argv) == 1:
            for tool in (await session.list_tools()).tools:
                print(f"{tool.name}({', '.join(tool.inputSchema.get('properties', {}))})")
                print(f"    {' '.join(tool.description.split())}\n")
            return
        arguments = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        result = await session.call_tool(sys.argv[1], arguments)
        print(("ERROR: " if result.isError else "") + "\n".join(c.text for c in result.content))


if __name__ == "__main__":
    asyncio.run(main())
