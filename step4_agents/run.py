"""Run any agent defined in .claude/agents as a Claude Managed Agent.

  python -m step4_agents.run health-check "Check the whole network"
  python -m step4_agents.run list
"""
import asyncio
import sys

from step4_agents import common, prompts


async def main() -> None:
    names = sorted(p.stem for p in prompts.AGENTS.glob("*.md"))
    if len(sys.argv) < 3 or sys.argv[1] not in names:
        print(__doc__ + "\nAgents: " + ", ".join(names))
        return
    name = sys.argv[1]
    async with common.mcp_session() as mcp:
        tools = await common.mcp_tools(mcp, prompts.tool_names(name))
        async with common.conversation(name, prompts.load(name), tools) as chat:
            await chat.ask(" ".join(sys.argv[2:]))


if __name__ == "__main__":
    asyncio.run(main())
