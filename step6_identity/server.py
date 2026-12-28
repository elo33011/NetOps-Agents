"""The step 3 tools behind an identity check. Same tool names, so the agents do not change.

The token arrives in NETOPS_TOKEN, put there by whoever starts the agent. It is checked on
every call, so expiry and disabling take effect at once.
"""
import os

from mcp.server.fastmcp import FastMCP

from step3_mcp import server as tools
from step6_identity import identity

mcp = FastMCP("netops", log_level="WARNING")


def check(action: str, device: str | None = None, commands: list[str] = ()) -> dict:
    claims, detail = None, {"device": device, "commands": list(commands)}
    try:
        claims = identity.verify(os.environ.get("NETOPS_TOKEN", ""))
        identity.authorize(claims, action, device, commands)
    except identity.Refused as refusal:
        identity.record(claims["sub"] if claims else "unverified", action, "deny", reason=str(refusal), **detail)
        raise ValueError(f"Refused: {refusal}") from None
    identity.record(claims["sub"], action, "allow", token=claims["jti"], **detail)
    return identity.REGISTER[claims["sub"]]


def expose(function):
    """Register under the step 3 name, with the step 3 description."""
    return mcp.tool(name=function.__name__, description=getattr(tools, function.__name__).__doc__,
                    annotations=tools.READ_ONLY)(function)


@expose
def list_devices() -> dict[str, str]:
    mine = check("list_devices")["devices"]
    return {name: platform for name, platform in tools.list_devices().items() if name in mine}


@expose
def list_supported_commands(device: str) -> list[str]:
    check("list_supported_commands", device)
    return tools.list_supported_commands(device)


@expose
async def run_show_commands(device: str, commands: list[str]) -> dict:
    check("run_show_commands", device, commands)
    return await tools.run_show_commands(device, commands)


@expose
async def check_compliance(device: str) -> dict:
    check("check_compliance", device)
    return await tools.check_compliance(device)


@expose
def get_documented_topology() -> str:
    check("get_documented_topology")
    return tools.get_documented_topology()


if __name__ == "__main__":
    mcp.run()
