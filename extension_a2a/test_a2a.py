"""Extension checkpoint: discovery, messaging and limits work. No model is called."""
import asyncio
import json

import httpx
import pytest

from extension_a2a import brain, client, registry, server
from step2_runner import runner
from step6_identity import identity


def test_every_device_belongs_to_exactly_one_agent():
    owned = [d for spec in registry.AGENTS.values() for d in spec["devices"]]
    assert sorted(owned) == sorted(runner.devices())


def test_an_agent_gets_its_own_tokens_and_an_asked_agent_cannot_ask_onward():
    def servers(hops):
        args = brain.command("wan-agent", "q", hops, "ctx")
        return json.loads(args[args.index("--mcp-config") + 1])["mcpServers"], args[args.index("--allowedTools") + 1]

    found, tools = servers(0)
    assert identity.verify(found["netops"]["env"]["NETOPS_TOKEN"])["sub"] == "wan-agent"
    peer = identity.verify(json.loads(found["peers"]["env"]["A2A_TOKENS"])["dc-agent"], audience="dc-agent")
    assert (peer["sub"], peer["hop"]) == ("wan-agent", 1) and "ask_agent" in tools
    found, tools = servers(brain.MAX_HOPS)
    assert "peers" not in found and "ask_agent" not in tools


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


def talk(brain_, *messages, token=None, **options):
    async def go():
        transport = httpx.ASGITransport(app=server.app("dc-agent", brain_))
        async with httpx.AsyncClient(transport=transport) as http:
            url = registry.url("dc-agent")
            return await client.card(url, http), [
                await client.ask(url, text, token if token is not None else identity.issue("wan-agent", "dc-agent", hop=1),
                                 "one-conversation", http=http, **options) for text in messages]

    return asyncio.run(go())


@pytest.fixture(autouse=True)
def own_files(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "LOG", tmp_path / "a2a.jsonl")
    monkeypatch.setenv("NETOPS_KEYS", str(tmp_path / "keys"))
    monkeypatch.setenv("NETOPS_AUDIT", str(tmp_path / "audit.jsonl"))
    identity.setup()


def test_card_message_and_follow_up():
    fake, steps = FakeBrain(), []
    card, results = talk(fake, "MTU?", "And VLANs?", on_step=steps.append)
    assert card.name == "dc-agent" and "leaf1" in card.skills[0].name
    assert "agent-token" in card.security_schemes
    assert [r["state"] for r in results] == ["completed", "completed"]
    assert results[0]["answer"] == "dc-agent got: MTU?"
    assert steps == ["looking", "looking"]
    # the hop count comes from the token, and the second message continues the first conversation
    assert fake.calls == [("MTU?", 1, None), ("And VLANs?", 1, "s1")]
    logged = [json.loads(line) for line in registry.LOG.read_text().splitlines()]
    assert [e["kind"] for e in logged[:3]] == ["request", "step", "reply"]
    assert logged[0]["peer"] == "wan-agent"


@pytest.mark.parametrize("caller", ["nobody", "wrong audience", "not allowed to ask"])
def test_a_caller_without_the_right_identity_is_turned_away(caller):
    token = {"nobody": "",
             "wrong audience": identity.issue("wan-agent", "wan-agent"),
             "not allowed to ask": identity.issue("health-check", "dc-agent")}[caller]
    fake = FakeBrain()
    with pytest.raises(Exception, match="401"):
        talk(fake, "MTU?", token=token)
    assert fake.calls == []
    assert identity.entries()[-1]["decision"] == "deny"


def test_a_failure_reaches_the_caller():
    _, results = talk(FakeBrain(fail=True), "MTU?")
    assert results[0]["state"] == "failed" and results[0]["answer"] == "boom"
