"""The metric: run one agent and work out what each request cost.

  python -m extension_token_usage.meter network-operator "Branch users cannot reach the servers. Find the cause."
  python -m extension_token_usage.meter network-operator "..." --model haiku
  python -m extension_token_usage.meter network-operator "..." --effort low

This calls the model, so it costs tokens. It uses your Claude Code sign-in.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

import yaml

from step4_agents import common, prompts

PRICES = yaml.safe_load((Path(__file__).resolve().parent / "prices.yml").read_text())
# The CLAUDE.md in this project is for your own session. A measured run leaves it out.
WITHOUT_CLAUDE_MD = json.dumps({"claudeMdExcludes": ["**/CLAUDE.md"]})


def command(agent: str, model: str | None = None, effort: str | None = None, *, agents: dict | None = None,
            servers: str = ".mcp.json", tools: list[str] | None = None, claude_md: bool = False,
            extra: tuple = ()) -> list[str]:
    tools = tools or [f"mcp__netops__{t}" for t in sorted(prompts.tool_names(agent))]
    args = ["claude", "-p", "--agent", agent, "--mcp-config", servers, "--strict-mcp-config",
            "--allowedTools", ",".join(tools), "--output-format", "stream-json", "--verbose",
            "--include-partial-messages"]  # gives the final token counts of every request
    if agents:
        args += ["--agents", json.dumps(agents)]
    if not claude_md:
        args += ["--settings", WITHOUT_CLAUDE_MD]
    if model:
        args += ["--model", model]
    if effort:
        args += ["--effort", effort]
    return args + list(extra)


def cost(model: str, request: dict) -> float | None:
    """Dollars for one request: each kind of token times its own price."""
    price = PRICES.get(model)
    if price is None:
        return None
    return sum(request[kind] * price[kind] for kind in price) / 1e6


def kinds(usage: dict) -> dict:
    return {"input": usage.get("input_tokens", 0), "cache_write": usage.get("cache_creation_input_tokens", 0),
            "cache_read": usage.get("cache_read_input_tokens", 0), "output": usage.get("output_tokens", 0)}


def parse(stream: str) -> dict:
    """Turn Claude Code's stream-json output into one record of what the run used."""
    requests, tool_calls, result_chars, final, model, current = {}, [], 0, None, "", None
    asked = {}  # message id -> the tools that request asked for
    for line in stream.splitlines():
        event = json.loads(line)
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            model = event["model"]
        elif kind == "stream_event":
            part = event["event"]
            if part["type"] == "message_start":
                current = part["message"]["id"]
            elif part["type"] == "message_delta":  # the final numbers for this request
                requests[current] = kinds(part["usage"])
        elif kind == "assistant":
            message = event["message"]
            # One model request appears as several events (one per block) with the same id.
            requests.setdefault(message["id"], kinds(message["usage"]))
            for block in message["content"]:
                if block["type"] == "tool_use":
                    name = block["name"].split("__")[-1]
                    tool_calls.append(name)
                    asked.setdefault(message["id"], []).append({"tool": name, "arguments": block.get("input", {})})
        elif kind == "user" and isinstance(event["message"]["content"], list):
            for block in event["message"]["content"]:
                if block.get("type") == "tool_result":
                    content = block.get("content")
                    result_chars += len(content) if isinstance(content, str) else \
                        sum(len(part.get("text", "")) for part in content or [])
        elif kind == "result":
            final = event
    if final is None:
        raise ValueError("no result event: the run did not finish")

    per_model = final["modelUsage"].values()
    fresh = sum(m["inputTokens"] for m in per_model)
    written = sum(m["cacheCreationInputTokens"] for m in per_model)
    read = sum(m["cacheReadInputTokens"] for m in per_model)
    each = [request | {"cost": cost(model, request), "asked": asked.get(key, [])} for key, request in requests.items()]
    return {
        "model": model,
        "input_tokens": fresh + written + read,
        "uncached": fresh,
        "cache_write": written,
        "cache_read": read,
        "output_tokens": sum(m["outputTokens"] for m in per_model),
        "cost_usd": final["total_cost_usd"],  # Claude Code's own estimate at list prices
        "seconds": round(final["duration_ms"] / 1000),
        "requests": len(each),
        "input_per_request": [r["input"] + r["cache_write"] + r["cache_read"] for r in each],
        "per_request": each,
        "tool_calls": len(tool_calls),
        "tool_result_chars": result_chars,
        "answer": final.get("result", ""),
    }


def run(agent: str, prompt: str, model: str | None = None, effort: str | None = None,
        env: dict | None = None, **options) -> dict:
    done = subprocess.run(command(agent, model, effort, **options), input=prompt, capture_output=True, text=True,
                          cwd=common.ROOT, timeout=900, env=os.environ | (env or {}))
    try:
        return parse(done.stdout)
    except (ValueError, KeyError) as error:
        raise SystemExit(f"{agent} failed: {error}\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")


def request_table(used: dict) -> str:
    lines = [f"{'request':>7} {'new':>7} {'to cache':>9} {'from cache':>11} {'output':>7} {'cost $':>9}"]
    for number, r in enumerate(used["per_request"], 1):
        price = "?" if r["cost"] is None else f"{r['cost']:.5f}"
        lines.append(f"{number:>7} {r['input']:>7,} {r['cache_write']:>9,} {r['cache_read']:>11,} "
                     f"{r['output']:>7,} {price:>9}")
    added = sum(r["cost"] or 0 for r in used["per_request"])
    lines.append(f"{'all':>7} {'':>37} {added:>9.5f}   Claude Code's own total: {used['cost_usd']:.5f}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("agent")
    parser.add_argument("prompt")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    args = parser.parse_args()
    used = run(args.agent, args.prompt, args.model, args.effort)

    print(used["answer"])
    print("\n--- cost of each request")
    print(request_table(used))
    print(f"\n{used['input_tokens']:,} input and {used['output_tokens']:,} output tokens, "
          f"{used['requests']} requests, {used['tool_calls']} tool calls, {used['seconds']} s, {used['model']}")


if __name__ == "__main__":
    main()
