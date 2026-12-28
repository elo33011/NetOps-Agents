"""MCP server that lets an agent talk to the other agents over A2A.

MCP connects the model to a tool. The tool here is an A2A client, so the model decides
when to talk to another agent and what to say.
"""
import json
import os
import sys
import uuid

import httpx
from mcp.server.fastmcp import FastMCP

from extension_a2a import client, registry

ME = sys.argv[1] if len(sys.argv) > 1 else ""
mcp = FastMCP("peers", log_level="WARNING")


def context_for(peer: str) -> str:
    """One continuing conversation with each peer, for as long as ours lasts."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{os.environ.get('A2A_CONTEXT', '')}/{ME}/{peer}"))


@mcp.tool()
async def list_agents() -> list[dict]:
    """The other agents you can ask, as described by their A2A agent cards."""
    found = []
    async with httpx.AsyncClient(timeout=10) as http:
        for name in registry.AGENTS:
            if name == ME:
                continue
            try:
                card = await client.card(registry.url(name), http)
                found.append({"name": card.name, "description": card.description,
                              "skills": [skill.name for skill in card.skills]})
            except Exception as error:
                found.append({"name": name, "unreachable": str(error)})
    return found


@mcp.tool()
async def ask_agent(name: str, message: str) -> str:
    """Send a message to another agent and wait for its answer. It remembers your earlier messages."""
    if name not in registry.AGENTS or name == ME:
        return f"No such agent. Ask one of: {', '.join(n for n in registry.AGENTS if n != ME)}"
    token = json.loads(os.environ.get("A2A_TOKENS", "{}")).get(name)
    if not token:
        return f"You may not ask {name}."
    try:
        result = await client.ask(registry.url(name), message, token, context_for(name))
    except Exception as error:
        return f"Could not reach {name}: {error}"
    return result["answer"] if result["state"] == "completed" else f"{name} {result['state']}: {result['answer']}"


if __name__ == "__main__":
    mcp.run()
