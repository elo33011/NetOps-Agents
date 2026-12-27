"""Helpers shared by the step tests."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent
DEVICES = ["branch-rtr1", "dc-sw1", "leaf1"]


def change(name):
    subprocess.run([sys.executable, str(ROOT / "simulator" / "apply_change.py"), name], check=True)


def task(*args):
    subprocess.run([sys.executable, str(ROOT / "simulator" / "tasks.py"), *args], check=True, capture_output=True)


def call(tool, arguments):
    """Call one tool on a freshly started MCP server."""
    async def go():
        server = StdioServerParameters(command=sys.executable, args=["-m", "step3_mcp.server"], cwd=ROOT)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return await session.call_tool(tool, arguments)

    return asyncio.run(go())


def outputs(device, commands):
    """Command outputs through the MCP tool, keyed by command."""
    result = call("run_show_commands", {"device": device, "commands": commands})
    assert not result.isError, result.content
    data = json.loads(result.content[0].text)
    assert data["ok"], data
    return {r["command"]: r["output"] for r in data["results"]}
