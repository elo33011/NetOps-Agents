"""SSH servers that behave enough like IOS, NX-OS and EOS for Ansible network_cli."""
import asyncio
import json
import os
import sys

import asyncssh

from extras import extra
from render import DEVICES, load_state

PASSWORD = os.environ.get("NETOPS_PASSWORD", "lab123")
INVALID = "% Invalid input detected at '^' marker."
# Session setup commands Ansible sends before anything else
SILENT = ("terminal ", "screen-length")


def answer(device: str, command: str) -> str:
    if os.environ.get("SIM_DEBUG"):
        print(f"[{device}] < {command!r}", file=sys.stderr, flush=True)
    if not command or command.startswith(SILENT):
        return ""
    render = DEVICES[device][1]
    # Ansible probes the platform with these while connecting
    if device == "leaf1" and command == "show version | json":
        return json.dumps({"modelName": "cEOSLab", "version": "4.32.2F"})
    if device == "leaf1" and command == "show hostname | json":
        return json.dumps({"hostname": "leaf1", "fqdn": "leaf1"})
    output = render(command, load_state())
    if output is None:
        output = extra(device, command, load_state())
    if output is None:
        print(f"[{device}] unsupported: {command!r}", file=sys.stderr, flush=True)
        return INVALID
    return output


class Server(asyncssh.SSHServer):
    def begin_auth(self, username):
        return True

    def password_auth_supported(self):
        return True

    def validate_password(self, username, password):
        return password == PASSWORD


def handler(device: str):
    async def session(process: asyncssh.SSHServerProcess):
        prompt = f"{device}#"
        process.stdout.write("\n" + prompt)  # NX-OS prompt detection needs the newline
        try:
            while line := await process.stdin.readline():
                command = line.strip()
                if command in ("exit", "logout"):
                    break
                output = answer(device, command)
                process.stdout.write("\n" + (output + "\n" if output else "") + prompt)
        except (asyncssh.BreakReceived, asyncssh.TerminalSizeChanged):
            pass
        process.exit(0)
    return session


async def main():
    key = asyncssh.generate_private_key("ssh-ed25519")
    rsa = asyncssh.generate_private_key("ssh-rsa", 2048)
    for device, (port, _) in DEVICES.items():
        await asyncssh.create_server(Server, "127.0.0.1", port, server_host_keys=[key, rsa],
                                     process_factory=handler(device))
        print(f"{device:14} ssh://127.0.0.1:{port}", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
