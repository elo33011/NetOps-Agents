"""Network operator agent.

  python -m step4_agents.troubleshoot "Branch users cannot reach the web servers in VLAN 10"
  python -m step4_agents.troubleshoot            # interactive
"""
import asyncio
import sys

from step4_agents import common, prompts


async def main() -> None:
    async with common.mcp_session() as mcp:
        tools = await common.mcp_tools(mcp, prompts.tool_names("network-operator"))
        async with common.conversation("operator", prompts.load("network-operator"), tools) as chat:
            if sys.argv[1:]:
                await chat.ask(" ".join(sys.argv[1:]))
                return
            while True:
                try:
                    question = (await asyncio.to_thread(input, "\noperator> ")).strip()
                except EOFError:
                    break
                if question in ("exit", "quit"):
                    break
                if question:
                    await chat.ask(question)


if __name__ == "__main__":
    asyncio.run(main())
