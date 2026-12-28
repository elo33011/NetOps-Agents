"""Start both agents, ask one of them, and print the conversation between them as it happens.

    python -m extension_a2a.demo
    python -m extension_a2a.demo --to dc-agent "The db server is unreachable from the branch."
"""
import argparse
import asyncio
import json
import subprocess
import sys
import textwrap

import httpx

from extension_a2a import client, registry
from step6_identity import identity

QUESTION = "Branch users cannot reach the servers. Find the cause."


async def wait_for(name: str) -> None:
    async with httpx.AsyncClient(timeout=2) as http:
        for _ in range(100):
            try:
                await client.card(registry.url(name), http)
                return
            except Exception:
                await asyncio.sleep(0.1)
    sys.exit(f"{name} did not start. Is port {registry.AGENTS[name]['port']} already in use?")


def show(entry: dict) -> None:
    agent, peer = entry["agent"], entry["peer"]
    if entry["kind"] == "step":
        print(f"      {agent} .. {entry['text']}", flush=True)
        return
    head = f"{peer} -> {agent}" if entry["kind"] == "request" else f"{agent} -> {peer}"
    body = textwrap.indent(entry["text"], "    ")
    print(f"\n[{entry['kind']}] {head}\n{body}\n", flush=True)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?", default=QUESTION)
    parser.add_argument("--to", default="wan-agent", choices=list(registry.AGENTS))
    args = parser.parse_args()

    try:
        token = identity.issue("operator", args.to)  # you, asking
    except identity.Refused as refusal:
        sys.exit(f"Refused: {refusal}")
    registry.LOG.unlink(missing_ok=True)
    servers = [subprocess.Popen([sys.executable, "-m", "extension_a2a.server", name], cwd=registry.ROOT)
               for name in registry.AGENTS]
    try:
        for name in registry.AGENTS:
            await wait_for(name)
        task = asyncio.create_task(client.ask(registry.url(args.to), args.question, token))
        seen = 0
        while True:
            done = task.done()
            lines = registry.LOG.read_text().splitlines() if registry.LOG.exists() else []
            for line in lines[seen:]:
                show(json.loads(line))
            seen = len(lines)
            if done:
                break
            await asyncio.sleep(0.5)
        result = task.result()
        replies = [e for e in map(json.loads, lines) if e["kind"] == "reply"]
        print(f"Task {result['state']}. {len(replies)} A2A replies, "
              f"{sum(e['tokens'] for e in replies):,} tokens, ${sum(e['cost_usd'] for e in replies):.3f}. "
              f"Transcript: {registry.LOG.relative_to(registry.ROOT)}")
        return 0 if result["state"] == "completed" else 1
    finally:
        for server in servers:
            server.terminate()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
