"""Manage the identities.

python -m step6_identity.admin setup                    give every identity a key
python -m step6_identity.admin list                     who exists, what they may do, status
python -m step6_identity.admin disable|enable <name>    switch an identity off or on
python -m step6_identity.admin rotate <name>            replace its key
python -m step6_identity.admin try <name> <tool> [json] call a tool as that agent (no model)
python -m step6_identity.admin audit [lines]            what was allowed and refused
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from step6_identity import identity


async def call(token: str, tool: str, arguments: dict) -> tuple[bool, str]:
    """Call one tool the way an agent holding this token would."""
    server = StdioServerParameters(command=sys.executable, args=["-m", "step6_identity.server"],
                                   cwd=identity.HERE.parent, env={**os.environ, "NETOPS_TOKEN": token})
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        result = await session.call_tool(tool, arguments)
        return not result.isError, "\n".join(block.text for block in result.content)


def status(name: str) -> str:
    if name in identity.disabled():
        return "disabled"
    return "active" if identity.has_key(name) else "no key"


def show_list() -> None:
    print(f"{'identity':22} {'owner':19} {'status':9} {'config':7} devices / may ask")
    for name, spec in identity.REGISTER.items():
        reach = ", ".join(spec.get("devices", [])) or "-"
        ask = f"  asks: {', '.join(spec['may_ask'])}" if spec.get("may_ask") else ""
        config = "-" if "devices" not in spec else "read" if spec.get("read_config") else "no"
        print(f"{name:22} {spec['owner']:19} {status(name):9} {config:7} {reach}{ask}")


def main() -> int:
    args = sys.argv[1:]
    verb, name = (args + ["", ""])[:2]
    if args == ["setup"]:
        print(f"Created {len(identity.setup())} keys in {identity.keys_dir()}. Keep them private.")
    elif args == ["list"]:
        show_list()
    elif verb == "audit" and len(args) <= 2:
        print("\n".join(identity.line(e) for e in identity.entries()[-int(name or 20):]))
    elif verb in ("disable", "enable", "rotate") and len(args) == 2 and name in identity.REGISTER:
        if verb == "rotate":
            identity.create_key(name)
        else:
            identity.set_disabled(name, verb == "disable")
        identity.record(name, verb, "admin")
        print(f"{name}: {'new key' if verb == 'rotate' else status(name)}")
    elif verb == "try" and len(args) in (3, 4):
        try:
            token = identity.issue(name)
        except identity.Refused as refusal:
            identity.record(name, args[2], "deny", reason=str(refusal))
            print(f"Refused: {refusal}")
            return 1
        ok, text = asyncio.run(call(token, args[2], json.loads(args[3]) if len(args) == 4 else {}))
        print(text)
        return 0 if ok else 1
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
