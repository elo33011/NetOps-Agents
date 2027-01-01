"""An MCP server with one tool per device and command, used only to measure what many tools cost.

The real server (step 3) offers a few general tools. This one offers the same read-only commands
as dozens of separate tools, which is how a server grows when every action becomes its own tool.
Every tool still goes through the step 2 wrapper.
"""
import re

from mcp.server.fastmcp import FastMCP

from step2_runner import runner

server = FastMCP("netmany")


def name(device: str, command: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", f"{command} on {device}".lower()).strip("_")


def tools() -> dict[str, tuple[str, str]]:
    """Tool name -> (device, command), one for each command that needs no argument."""
    return {name(device, command): (device, command)
            for device in runner.devices()
            for command in runner.supported_commands(device) if "{" not in command}


def add(tool: str, device: str, command: str) -> None:
    async def call() -> dict:
        return runner.run_show_commands(device, [command])

    server.add_tool(call, name=tool, description=f"Run '{command}' on {device} and return its raw CLI output. Read-only.")


for tool, (device, command) in tools().items():
    add(tool, device, command)

if __name__ == "__main__":
    server.run()
