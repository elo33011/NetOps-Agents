"""Step 4 checkpoint: agents only use real tools, and each lab task has something to find."""
import asyncio
import json
import subprocess
import sys

import pytest

from labtest import ROOT, call, change, outputs, task
from step4_agents import common, prompts


def test_every_agent_lists_only_tools_the_server_has():
    async def names():
        async with common.mcp_session() as mcp:
            return {t.name for t in (await mcp.list_tools()).tools}

    available = asyncio.run(names())
    for path in prompts.AGENTS.glob("*.md"):
        assert prompts.tool_names(path.stem) <= available, path.stem
        assert prompts.load(path.stem)


def test_validator_snapshot_shows_a_bad_change():
    change("reset")

    def validator(phase):
        return subprocess.run([sys.executable, "-m", "step4_agents.validator", phase,
                               "step4_agents/changes/CHG002.yml", "--snapshot-only"],
                              cwd=ROOT, capture_output=True, text=True, check=True).stdout

    validator("pre")
    change("add-vlan30-wrong")
    out = validator("post")
    change("reset")
    assert "-Et1             10,20\n+Et1             30" in out


def show(device, command):
    return outputs(device, [command])[command]


def failed_rules():
    return {(d, c["rule"]) for d in ("branch-rtr1", "dc-sw1", "leaf1")
            for c in json.loads(call("check_compliance", {"device": d}).content[0].text)["checks"] if not c["ok"]}


SYMPTOMS = {
    1: lambda: "errdisabled" in show("leaf1", "show interfaces Ethernet20"),
    2: lambda: "EXSTART" in show("branch-rtr1", "show ip ospf neighbor"),
    3: lambda: "temp-sw9" in show("leaf1", "show lldp neighbors"),
    4: lambda: "10,20\n" in show("leaf1", "show interfaces trunk"),
    5: lambda: len(failed_rules()) == 3,
    6: lambda: failed_rules() == {("dc-sw1", "Approved software version")},
    7: lambda: "91.0" in show("leaf1", "show processes top once") and "4821 CRC" in show("dc-sw1", "show interface Ethernet1/1"),
    8: lambda: "not in table" in show("branch-rtr1", "show ip route 10.10.30.10")
               and "10.10.20.0/24" in show("branch-rtr1", "show ip route"),
}


@pytest.fixture(autouse=True)
def restore():
    yield
    task("reset")


@pytest.mark.parametrize("number", SYMPTOMS)
def test_task_problem_is_visible(number):
    task("start", str(number))
    assert SYMPTOMS[number]()
    if number not in (5, 6):
        assert not failed_rules(), "other tasks must start compliant"
