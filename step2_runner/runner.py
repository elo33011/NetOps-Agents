"""ansible-runner wrapper: validate the request, pick the platform playbook, run it.

CLI:  python -m step2_runner.runner list
      python -m step2_runner.runner run dc-sw1 "show interface trunk" "show logging"
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import ansible_runner
import yaml

from step2_runner.redact import redact

ROOT = Path(__file__).resolve().parent.parent
ANSIBLE_DIR = ROOT / "step1_playbooks"
INVENTORY = Path(os.environ.get("NETOPS_INVENTORY", ANSIBLE_DIR / "inventory" / "hosts.yml"))
CATALOG = yaml.safe_load(Path(__file__).with_name("commands.yml").read_text())

MAX_COMMANDS = 8
INTERFACE_RE = r"(?:GigabitEthernet|Gi|Ethernet|Eth|Et|Loopback|Vlan|Port-channel)\d+(?:/\d+){0,2}"
ADDRESS_RE = r"(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)"
PLACEHOLDERS = {"{interface}": INTERFACE_RE, "{address}": ADDRESS_RE}
# Output of these can carry credentials
SENSITIVE = ("show running-config", "show logging")


class RequestError(ValueError):
    """The request was refused before anything touched a device."""


def devices() -> dict[str, str]:
    """Map of device name to platform, read from the inventory."""
    children = yaml.safe_load(INVENTORY.read_text())["all"]["children"]
    found = {host: platform for platform, group in children.items() for host in group["hosts"]}
    # NETOPS_DEVICES limits this process to some devices, so an agent sees only its own (A2A extension)
    scope = os.environ.get("NETOPS_DEVICES")
    if scope is None:
        return found
    return {host: platform for host, platform in found.items() if host in scope.split(",")}


def platform_of(device: str) -> str:
    try:
        return devices()[device]
    except KeyError:
        raise RequestError(f"Unknown device {device!r}. Known: {', '.join(devices())}") from None


def supported_commands(device: str) -> list[str]:
    return CATALOG[platform_of(device)]


def validate(device: str, commands: list[str]) -> list[str]:
    """Refuse anything not on the allowlist, before Ansible starts."""
    allowed = supported_commands(device)
    patterns = [re.escape(c) for c in allowed]
    for name, value in PLACEHOLDERS.items():
        patterns = [p.replace(re.escape(name), value) for p in patterns]
    if not 1 <= len(commands) <= MAX_COMMANDS:
        raise RequestError(f"Send between 1 and {MAX_COMMANDS} commands.")
    for command in commands:
        # fullmatch: no pipes, newlines, separators or Jinja braces can get through.
        if not any(re.fullmatch(p, command) for p in patterns):
            raise RequestError(f"{command!r} is not supported on {device}. Supported: {allowed}")
    return commands


def run_show_commands(device: str, commands: list[str]) -> dict:
    """Run allowlisted show commands on one device, with secrets removed."""
    response = execute(device, commands)
    for item in response.get("results", []):
        if item["command"] in SENSITIVE:
            item["output"] = redact(item["output"])
    return response


def execute(device: str, commands: list[str]) -> dict:
    """Unredacted result. For code that must inspect raw values; never return it to a model."""
    validate(device, commands)
    platform = platform_of(device)
    with tempfile.TemporaryDirectory(prefix="netops-") as workdir:
        result = ansible_runner.run(
            private_data_dir=workdir,
            playbook=str(ANSIBLE_DIR / f"show_{platform}.yml"),
            inventory=str(INVENTORY.resolve()),
            extravars={"target": device, "show_commands": commands},
            envvars={
                "ANSIBLE_CONFIG": str(ANSIBLE_DIR / "ansible.cfg"),
                # ansible-playbook must be found even when the venv is not activated
                "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}",
                "ANSIBLE_PERSISTENT_CONTROL_PATH_DIR": f"{workdir}/cp",
            },
            quiet=True,  # stdout belongs to the MCP protocol
            timeout=120,
        )
        outputs, errors = None, []
        for event in result.events:
            data = event.get("event_data", {})
            res = data.get("res", {})
            if event["event"] == "runner_on_ok" and data.get("task") == "netops_result":
                outputs = res["msg"]
            elif event["event"] in ("runner_item_on_failed", "runner_on_failed", "runner_on_unreachable"):
                message = str(res.get("msg"))
                if message != "One or more items failed" and message not in errors:
                    errors.append(message)
        status = result.status

    if outputs is None:
        return {"device": device, "platform": platform, "ok": False,
                "error": "; ".join(errors) or f"ansible-runner status: {status}"}
    return {"device": device, "platform": platform, "ok": True,
            "results": [{"command": c, "output": o} for c, o in zip(commands, outputs)]}


def main() -> int:
    args = sys.argv[1:]
    if args == ["list"]:
        for name, platform in devices().items():
            print(f"{name:14} {platform}")
        return 0
    if len(args) >= 3 and args[0] == "run":
        try:
            response = run_show_commands(args[1], args[2:])
        except RequestError as error:
            print(error, file=sys.stderr)
            return 2
        print(json.dumps(response, indent=2))
        return 0 if response["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
