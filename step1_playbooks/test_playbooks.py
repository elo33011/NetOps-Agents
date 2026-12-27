"""Step 1 checkpoint: one playbook per platform runs show commands and refuses other requests."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PLATFORMS = {"cisco_ios": "branch-rtr1", "cisco_nxos": "dc-sw1", "arista_eos": "leaf1"}


def playbook(platform, device, commands):
    extra_vars = json.dumps({"target": device, "show_commands": commands})
    bin_dir = Path(sys.executable).parent
    return subprocess.run([str(bin_dir / "ansible-playbook"), f"show_{platform}.yml", "-e", extra_vars],
                          cwd=HERE, capture_output=True, text=True, timeout=240,
                          env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(Path.home()), "LANG": "C.UTF-8"})


@pytest.mark.parametrize("platform", PLATFORMS)
def test_show_commands_run(platform):
    done = playbook(platform, PLATFORMS[platform], ["show version", "show ip interface brief", "show logging"])
    assert done.returncode == 0, done.stdout[-3000:]
    assert "Invalid input" not in done.stdout


@pytest.mark.parametrize("command", ["reload", "configure terminal"])
def test_non_show_commands_are_refused_before_reaching_the_device(command):
    done = playbook("cisco_ios", "branch-rtr1", ["show version", command])
    assert done.returncode != 0 and "Refused" in done.stdout
    assert "TASK [Run show commands]" not in done.stdout


def test_a_device_of_another_platform_is_refused():
    done = playbook("cisco_ios", "leaf1", ["show version"])
    assert done.returncode != 0 and "Refused" in done.stdout
