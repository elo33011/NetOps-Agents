"""Step 3 checkpoint: the wrapper is usable as MCP tools."""
import asyncio
import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from labtest import ROOT, call, outputs

TOOLS = {"list_devices", "list_supported_commands", "run_show_commands", "check_compliance",
         "get_documented_topology"}


def test_the_server_offers_exactly_these_read_only_tools():
    async def tools():
        server = StdioServerParameters(command=sys.executable, args=["-m", "step3_mcp.server"], cwd=ROOT)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return (await session.list_tools()).tools

    found = asyncio.run(tools())
    assert {t.name for t in found} == TOOLS
    assert all(t.annotations.readOnlyHint for t in found)


def test_show_commands_through_the_tool():
    assert "IOS" in outputs("branch-rtr1", ["show version"])["show version"]


def test_refusal_reaches_the_client_as_a_tool_error():
    result = call("run_show_commands", {"device": "branch-rtr1", "commands": ["reload"]})
    assert result.isError and "not supported" in result.content[0].text


@pytest.mark.parametrize("device,failed", [
    ("branch-rtr1", {"Telnet disabled"}),
    ("dc-sw1", set()),
    ("leaf1", {"No default SNMP community", "Clock synchronised to NTP"}),
])
def test_compliance_finds_the_planted_issues(device, failed):
    result = call("check_compliance", {"device": device})
    report = json.loads(result.content[0].text)
    assert {c["rule"] for c in report["checks"] if not c["ok"]} == failed, report
    assert "FAKE" not in result.content[0].text and "N3tM0n" not in result.content[0].text
    version = next(c["evidence"] for c in report["checks"] if c["rule"] == "Approved software version")
    assert any(ch.isdigit() for ch in version), version


def test_documented_topology_is_served():
    assert "branch-rtr1" in call("get_documented_topology", {}).content[0].text
