"""The workflow's control flow, with the model replaced by fixed answers. Devices are the simulator."""
import asyncio

import pytest

from labtest import change
from step5_orchestration import orchestrator

PROPOSAL = {"fixable": True, "root_cause": "MTU", "title": "Fix MTU", "steps": "mtu 1500", "rollback": "mtu 9216",
            "success_criteria": ["OSPF FULL"],
            "checks": [{"device": "dc-sw1", "commands": ["show interface Ethernet1/1", "reload"]}]}


def run(pre, post=None, reply="done", apply=None):
    calls, prompts_seen = [], []

    def ask(agent, prompt, schema):
        calls.append(agent)
        prompts_seen.append(prompt)
        if agent == "network-operator":
            return PROPOSAL
        verdict = pre if prompt.startswith("PRE-CHECK") else post
        return {"verdict": verdict, "summary": "", "rollback": "", "checks": []}

    def confirm(_):
        if apply:
            change(apply)
        return reply

    code = asyncio.run(orchestrator.cycle("OSPF down", ask=ask, confirm=confirm))
    return code, calls, prompts_seen


@pytest.fixture(autouse=True)
def clean():
    change("reset")


def test_full_cycle_passes_and_post_check_sees_the_change():
    code, calls, seen = run("GO", "PASS", apply="fix-mtu")
    assert code == 0 and calls == ["network-operator", "change-validator", "change-validator"]
    assert "+10.255.0.2" in seen[-1] and "reload" not in seen[1]


def test_no_go_never_asks_for_the_change():
    code, calls, _ = run("NO_GO", apply="fix-mtu")
    assert code == 1 and len(calls) == 2


def test_stopping_at_the_prompt_skips_the_post_check():
    code, calls, _ = run("GO", reply="no")
    assert code == 1 and len(calls) == 2


def test_failed_post_check_returns_failure():
    assert run("GO", "FAIL")[0] == 1
