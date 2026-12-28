"""Extension checkpoint: discovery, messaging and limits work. No model is called."""
import asyncio
import json

import httpx
import pytest

from step2_runner import runner
from extension_a2a import brain, client, registry, server


def test_an_agent_is_limited_to_its_own_devices(monkeypatch):
    monkeypatch.setenv("NETOPS_DEVICES", "branch-rtr1")
    assert list(runner.devices()) == ["branch-rtr1"]
    with pytest.raises(runner.RequestError, match="Unknown device 'leaf1'"):
        runner.validate("leaf1", ["show vlan"])


def test_every_device_belongs_to_exactly_one_agent():
    owned = [d for spec in registry.AGENTS.values() for d in spec["devices"]]
    assert sorted(owned) == sorted(runner.devices())


def test_an_asked_agent_cannot_ask_onward():
    def parts(hops):
        args = brain.command("wan-agent", "q", hops, "ctx")
        servers = json.loads(args[args.index("--mcp-config") + 1])["mcpServers"]
        return servers, args[args.index("--allowedTools") + 1]

    servers, tools = parts(0)
    assert "peers" in servers and "ask_agent" in tools
    assert servers["netops"]["env"]["NETOPS_DEVICES"] == "branch-rtr1"
    servers, tools = parts(brain.MAX_HOPS)
    assert "peers" not in servers and "ask_agent" not in tools


class FakeBrain:
    """Stands in for the model, and records what the A2A server handed to it."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def __call__(self, name, question, hops, context_id, session_id):
        self.calls.append((question, hops, session_id))
        yield "step", "looking"
        if self.fail:
            yield "error", "boom"
        else:
            yield "done", {"answer": f"{name} got: {question}", "session_id": "s1", "tokens": 1, "cost_usd": 0.0}


def talk(brain_, *messages, **options):
    async def go():
        transport = httpx.ASGITransport(app=server.app("dc-agent", brain_))
        async with httpx.AsyncClient(transport=transport) as http:
            url = registry.url("dc-agent")
            return await client.card(url, http), [
                await client.ask(url, text, "one-conversation", http=http, **options) for text in messages]

    return asyncio.run(go())


@pytest.fixture(autouse=True)
def log_elsewhere(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "LOG", tmp_path / "a2a.jsonl")


def test_card_message_and_follow_up():
    fake, steps = FakeBrain(), []
    card, results = talk(fake, "MTU?", "And VLANs?", sender="wan-agent", hops=1, on_step=steps.append)
    assert card.name == "dc-agent" and "leaf1" in card.skills[0].name
    assert [r["state"] for r in results] == ["completed", "completed"]
    assert results[0]["answer"] == "dc-agent got: MTU?"
    assert steps == ["looking", "looking"]
    # the hop count travels with the message, and the second message continues the first conversation
    assert fake.calls == [("MTU?", 1, None), ("And VLANs?", 1, "s1")]
    logged = [json.loads(line) for line in registry.LOG.read_text().splitlines()]
    assert [e["kind"] for e in logged[:3]] == ["request", "step", "reply"]
    assert logged[0]["peer"] == "wan-agent"


def test_a_failure_reaches_the_caller():
    _, results = talk(FakeBrain(fail=True), "MTU?")
    assert results[0]["state"] == "failed" and results[0]["answer"] == "boom"
