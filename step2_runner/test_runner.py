"""Step 2 checkpoint: the wrapper validates, runs the right playbook and returns clean data."""
import pytest

from labtest import DEVICES, change
from step2_runner import runner


def one(device, command):
    response = runner.run_show_commands(device, [command])
    assert response["ok"], response
    return response["results"][0]["output"]


def test_platform_comes_from_the_inventory():
    assert runner.devices() == {"branch-rtr1": "cisco_ios", "dc-sw1": "cisco_nxos", "leaf1": "arista_eos"}


@pytest.mark.parametrize("device,interface", [
    ("branch-rtr1", "GigabitEthernet0/1"), ("dc-sw1", "Ethernet1/1"), ("leaf1", "Ethernet1"),
])
def test_every_allowed_command_works(device, interface):
    commands = [c.replace("{interface}", interface).replace("{address}", "10.10.10.10")
                for c in runner.supported_commands(device)]
    for start in range(0, len(commands), runner.MAX_COMMANDS):
        response = runner.run_show_commands(device, commands[start:start + runner.MAX_COMMANDS])
        assert response["ok"], response
        for item in response["results"]:
            assert item["output"] and "Invalid input" not in item["output"], item["command"]


@pytest.mark.parametrize("command", [
    "reload", "configure terminal", "show startup-config", "show version | redirect tftp://x/y",
    "show ip route 10.0.0.1 | redirect tftp://x", "show version ; reload", "show version\nreload",
    "show interfaces {{ lookup('env','HOME') }}",
])
def test_refused_before_ansible_starts(command):
    with pytest.raises(runner.RequestError, match="not supported"):
        runner.run_show_commands("branch-rtr1", [command])


def test_unknown_device_is_refused():
    with pytest.raises(runner.RequestError, match="Unknown device"):
        runner.run_show_commands("all", ["show version"])


def test_faults_are_visible_and_changes_fix_them():
    change("reset")
    assert "EXSTART" in one("branch-rtr1", "show ip ospf neighbor")
    assert "10,20\n" in one("leaf1", "show interfaces trunk")
    change("fix-mtu")
    change("add-vlan30")
    assert "FULL" in one("branch-rtr1", "show ip ospf neighbor")
    assert "10,20,30" in one("leaf1", "show interfaces trunk")
    change("reset")


@pytest.mark.parametrize("device", DEVICES)
def test_running_config_has_no_secrets(device):
    config = one(device, "show running-config")
    assert "<redacted>" in config and f"hostname {device}" in config
    for secret in ("FAKE", "N3tM0n", "$9$", "$6$", "$5$", "public"):
        assert secret not in config, secret
