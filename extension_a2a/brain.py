"""What is behind an A2A agent here: one Claude Code run, with its own instructions and tools.

A2A does not care what is inside an agent. This file could be replaced by another framework
and the other agent would not notice.
"""
import asyncio
import json
import sys

from extension_a2a.registry import AGENTS, CONFIG, ROOT
from step6_identity import identity

MAX_HOPS = 1  # an agent that was asked by an agent does not ask onward, so they cannot loop
NETOPS = ["mcp__netops__list_devices", "mcp__netops__list_supported_commands", "mcp__netops__run_show_commands"]
PEERS = ["mcp__peers__list_agents", "mcp__peers__ask_agent"]


def command(name: str, question: str, hops: int, context_id: str, session_id: str | None = None) -> list[str]:
    spec, may_ask = AGENTS[name], hops < MAX_HOPS
    servers = {"netops": {"command": sys.executable, "args": ["-m", "step6_identity.server"],
                          # the step 6 server enforces what this identity may touch, not the prompt
                          "env": {"NETOPS_TOKEN": identity.issue(name)}}}
    if may_ask:
        # one token per agent it may ask, each useless anywhere else
        tokens = {peer: identity.issue(name, peer, hop=hops + 1) for peer in identity.REGISTER[name]["may_ask"]}
        servers["peers"] = {"command": sys.executable, "args": ["-m", "extension_a2a.peers", name],
                            "env": {"A2A_TOKENS": json.dumps(tokens), "A2A_CONTEXT": context_id}}
    tools = NETOPS + (PEERS if may_ask else [])
    prompt = CONFIG["instructions"].format(
        name=name, description=spec["description"], devices=", ".join(spec["devices"]),
        peer_rule=CONFIG["ask_rule" if may_ask else "answer_rule"].strip())
    agent = {name: {"description": spec["description"], "prompt": prompt, "tools": tools}}
    args = ["claude", "-p", question, "--agents", json.dumps(agent), "--agent", name,
            "--mcp-config", json.dumps({"mcpServers": servers}), "--strict-mcp-config",
            "--allowedTools", ",".join(tools), "--output-format", "stream-json", "--verbose"]
    return args + (["--resume", session_id] if session_id else [])


def describe(block: dict) -> str:
    """One line for a tool call, sent to the caller as progress."""
    tool, given = block["name"].split("__")[-1], block.get("input", {})
    if tool == "run_show_commands":
        return f"{given.get('device')}: {'; '.join(given.get('commands', []))}"
    if tool == "ask_agent":
        return f"asking {given.get('name')}"
    return f"{tool} {given.get('device', '')}".strip()


async def run(name: str, question: str, hops: int, context_id: str, session_id: str | None):
    """Yields ("step", text) while working, then ("done", result) or ("error", text)."""
    try:
        arguments = command(name, question, hops, context_id, session_id)
    except identity.Refused as refusal:
        yield "error", f"Refused: {refusal}"
        return
    process = await asyncio.create_subprocess_exec(
        *arguments, cwd=ROOT, limit=2**24,
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        finished = False
        async for line in process.stdout:
            event = json.loads(line)
            if event["type"] == "assistant":
                for block in event["message"]["content"]:
                    if block["type"] == "tool_use":
                        yield "step", describe(block)
            elif event["type"] == "result":
                finished = True
                if event.get("is_error"):
                    yield "error", str(event.get("result") or event.get("subtype"))
                else:
                    yield "done", {"answer": event["result"], "session_id": event["session_id"],
                                   "cost_usd": event.get("total_cost_usd", 0),
                                   "tokens": sum(sum(m.get(k, 0) for k in (
                                       "inputTokens", "cacheCreationInputTokens",
                                       "cacheReadInputTokens", "outputTokens"))
                                       for m in event.get("modelUsage", {}).values())}
        if not finished:
            yield "error", (await process.stderr.read()).decode()[-500:] or "claude ended without a result"
    finally:
        if process.returncode is None:
            try:
                await asyncio.wait_for(process.wait(), 10)
            except (TimeoutError, asyncio.CancelledError):
                process.kill()
