"""MCP server (stdio) over the ansible-runner wrapper. Read-only by construction."""
from pathlib import Path

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from step2_runner import runner
from step3_mcp import compliance

mcp = FastMCP("netops", log_level="WARNING")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


@mcp.tool(annotations=READ_ONLY)
def list_devices() -> dict[str, str]:
    """List the network devices and their platform."""
    return runner.devices()


@mcp.tool(annotations=READ_ONLY)
def list_supported_commands(device: str) -> list[str]:
    """List the show commands supported on a device. {interface} is a placeholder
    for an interface name such as Ethernet1/1 or GigabitEthernet0/1."""
    return runner.supported_commands(device)


@mcp.tool(annotations=READ_ONLY)
async def run_show_commands(device: str, commands: list[str]) -> dict:
    """Run up to 8 supported show commands on one device and return their raw CLI
    output. Read-only. Batch related commands: each call opens one SSH session."""
    return await anyio.to_thread.run_sync(runner.run_show_commands, device, commands)


@mcp.tool(annotations=READ_ONLY)
async def check_compliance(device: str) -> dict:
    """Check one device against the written standards (telnet, SNMP community, syslog,
    NTP sync, approved software). The verdict is computed in code."""
    return await anyio.to_thread.run_sync(compliance.check, device)


@mcp.tool(annotations=READ_ONLY)
def get_documented_topology() -> str:
    """The documented links between devices, to compare with what the devices report."""
    return Path(__file__).with_name("topology.yml").read_text()


if __name__ == "__main__":
    mcp.run()
