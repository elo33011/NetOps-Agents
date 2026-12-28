"""Step 6 checkpoint: only the right identity gets through. No model is called."""
import asyncio

import jwt
import pytest

from step4_agents import prompts
from step6_identity import admin, identity


@pytest.fixture(autouse=True)
def own_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("NETOPS_KEYS", str(tmp_path / "keys"))
    monkeypatch.setenv("NETOPS_AUDIT", str(tmp_path / "audit.jsonl"))
    identity.setup()


def test_every_agent_has_an_identity_and_the_same_tools():
    for path in prompts.AGENTS.glob("*.md"):
        assert set(identity.REGISTER[path.stem]["tools"]) == prompts.tool_names(path.stem), path.stem
    assert set(identity.REGISTER) == {path.stem for path in prompts.AGENTS.glob("*.md")}


def test_a_genuine_token_proves_who_is_calling():
    assert identity.verify(identity.issue("health-check"))["sub"] == "health-check"


def test_claiming_another_name_does_not_work():
    # signed with health-check's key, but says it is compliance-checker
    claims = jwt.decode(identity.issue("health-check"), options={"verify_signature": False}) | {"sub": "compliance-checker"}
    forged = jwt.encode(claims, (identity.keys_dir() / "health-check.key").read_bytes(), algorithm="EdDSA")
    with pytest.raises(identity.Refused, match="signature does not match"):
        identity.verify(forged)


@pytest.mark.parametrize("options, reason", [
    ({"ttl": -10}, "expired"),
    ({"ttl": 10_000}, "longer than allowed"),
    ({"audience": "another-service"}, "different service"),
])
def test_bad_tokens_are_refused(options, reason):
    with pytest.raises(identity.Refused, match=reason):
        identity.verify(identity.issue("health-check", **options))


def test_disable_and_rotate_stop_tokens_already_issued():
    token = identity.issue("health-check")
    identity.set_disabled("health-check", True)
    with pytest.raises(identity.Refused, match="disabled"):
        identity.verify(token)
    with pytest.raises(identity.Refused, match="disabled"):
        identity.issue("health-check")
    identity.set_disabled("health-check", False)
    identity.create_key("health-check")
    with pytest.raises(identity.Refused, match="signature"):
        identity.verify(token)


def test_permissions_are_enforced_by_the_tool_server():
    def call(name, tool, **arguments):
        return asyncio.run(admin.call(identity.issue(name), tool, arguments))

    ok, devices = call("health-check", "list_devices")
    assert ok and "leaf1" in devices
    for name, tool, arguments, reason in [
        ("topology-mapper", "run_show_commands", {"device": "leaf1", "commands": ["show running-config"]},
         "may not read device configuration"),
        ("health-check", "check_compliance", {"device": "leaf1"}, "may not use check_compliance"),
    ]:
        ok, text = call(name, tool, **arguments)
        assert not ok and reason in text
        assert identity.entries()[-1]["decision"] == "deny" and identity.entries()[-1]["agent"] == name


def test_an_identity_can_be_limited_to_some_devices(monkeypatch):
    monkeypatch.setitem(identity.REGISTER, "health-check", identity.REGISTER["health-check"] | {"devices": ["dc-sw1"]})
    claims = identity.verify(identity.issue("health-check"))
    identity.authorize(claims, "run_show_commands", "dc-sw1")
    with pytest.raises(identity.Refused, match="may not access leaf1"):
        identity.authorize(claims, "run_show_commands", "leaf1")


def test_no_token_no_access():
    ok, text = asyncio.run(admin.call("", "list_devices", {}))
    assert not ok and "no identity token" in text
