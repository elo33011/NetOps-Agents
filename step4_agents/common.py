"""Shared plumbing: a Claude Managed Agent whose custom tools are served by the local MCP server.

Anthropic runs the agent loop. The tool calls come back to this process, which
forwards them to the MCP server, so devices and credentials stay on your side.
"""
import asyncio
import contextlib
import hashlib
import json
import sys
from pathlib import Path

import anthropic
from anthropic.lib.tools.mcp import async_mcp_tool
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "step4_agents" / ".state.json"
MODEL = "claude-opus-5-6"


@contextlib.asynccontextmanager
async def mcp_session():
    server = StdioServerParameters(command=sys.executable, args=["-m", "step3_mcp.server"], cwd=ROOT)
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        yield session


async def mcp_tools(session: ClientSession, only: set[str] | None = None) -> list:
    return [async_mcp_tool(tool, session) for tool in (await session.list_tools()).tools
            if only is None or tool.name in only]


async def ensure_agent(client, role: str, system: str, tools: list) -> tuple[str, str]:
    """Create the agent and environment once; update the agent if prompt or tools change."""
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    spec = {
        "name": f"netops-{role}",
        "model": MODEL,
        "system": system,
        "tools": [{"type": "custom", **tool.to_dict()} for tool in tools],
    }
    digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()

    if "environment_id" not in state:
        environment = await client.beta.environments.create(
            name="netops-lab",
            # The agent's sandbox needs no network: every device query goes through our custom tools.
            config={"type": "cloud", "networking": {"type": "limited"}},
        )
        state["environment_id"] = environment.id

    agent = state.get(role)
    if not agent:
        created = await client.beta.agents.create(**spec)
        state[role] = {"id": created.id, "digest": digest}
    elif agent["digest"] != digest:
        current = await client.beta.agents.retrieve(agent["id"])
        await client.beta.agents.update(agent["id"], version=current.version, **spec)
        agent["digest"] = digest
    STATE_FILE.write_text(json.dumps(state, indent=2))
    return state[role]["id"], state["environment_id"]


class Conversation:
    """One Managed Agents session. ask() sends a message and waits for the turn to end."""

    def __init__(self, client, session_id: str):
        self.client, self.session_id, self.seen = client, session_id, set()

    async def ask(self, text: str) -> None:
        events = self.client.beta.sessions.events
        sent = False
        while True:
            try:
                # Open the stream before sending, so no event is missed
                async with await events.stream(self.session_id) as stream:
                    if not sent:
                        await events.send(self.session_id, events=[
                            {"type": "user.message", "content": [{"type": "text", "text": text}]}])
                        sent = True
                    # After a reconnect, history fills the gap
                    async for event in events.list(self.session_id):
                        if event.processed_at and self._handle(event):
                            return
                    async for event in stream:
                        if self._handle(event):
                            return
            except anthropic.APIConnectionError as error:
                print(f"[stream dropped, reconnecting: {error}]", file=sys.stderr)
            await asyncio.sleep(1)

    def _handle(self, event) -> bool:
        """Print the event. True means the turn is over."""
        if event.id in self.seen:
            return False
        self.seen.add(event.id)
        if event.type == "agent.message":
            print("\n" + "".join(b.text for b in event.content if b.type == "text"), flush=True)
        elif event.type == "agent.custom_tool_use":
            print(f"  -> {event.name} {json.dumps(event.input)}", flush=True)
        elif event.type == "session.error":
            print(f"[session error: {event.error.message}]", file=sys.stderr)
        elif event.type == "session.status_idle":
            if event.stop_details:
                print(f"[stopped early: {event.stop_details.type}]", file=sys.stderr)
            return event.stop_reason.type != "requires_action"
        return event.type == "session.status_terminated"


@contextlib.asynccontextmanager
async def conversation(role: str, system: str, tools: list):
    client = anthropic.AsyncAnthropic()
    agent_id, environment_id = await ensure_agent(client, role, system, tools)
    session = await client.beta.sessions.create(
        agent=agent_id, environment_id=environment_id, async_tools={"type": "enabled"})
    print(f"session {session.id}")
    # The SDK runner executes our tools whenever the session asks for one
    runner = client.beta.sessions.events.tool_runner(session.id, tools=tools, max_idle=None)
    task = asyncio.create_task(runner.until_done())
    try:
        yield Conversation(client, session.id)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
