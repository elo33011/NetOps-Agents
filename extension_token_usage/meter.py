"""Run one agent and count what it used.

  python -m extension_token_usage.meter network-operator "Branch users cannot reach the servers. Find the cause."
  python -m extension_token_usage.meter network-operator "..." --model haiku
  python -m extension_token_usage.meter network-operator "..." --effort low

This calls the model, so it costs tokens. It uses your Claude Code sign-in.
"""
import argparse
import json
import subprocess

from step4_agents import common, prompts


def command(agent: str, model: str | None = None, effort: str | None = None) -> list[str]:
    allowed = ",".join(f"mcp__netops__{t}" for t in sorted(prompts.tool_names(agent)))
    args = ["claude", "-p", "--agent", agent, "--mcp-config", ".mcp.json", "--strict-mcp-config",
            "--allowedTools", allowed, "--output-format", "stream-json", "--verbose"]
    if model:
        args += ["--model", model]
    if effort:
        args += ["--effort", effort]
    return args


def parse(stream: str) -> dict:
    """Turn Claude Code's stream-json output into one record of what the run used."""
    turns, tool_calls, result_chars, final, model = {}, [], 0, None, ""
    for line in stream.splitlines():
        event = json.loads(line)
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            model = event["model"]
        elif kind == "assistant":
            message = event["message"]
            usage = message["usage"]
            # One model request appears as several events (one per block) with the same id.
            turns[message["id"]] = (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                                    + usage.get("cache_read_input_tokens", 0))
            tool_calls += [block["name"].removeprefix("mcp__netops__")
                           for block in message["content"] if block["type"] == "tool_use"]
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
    return {
        "model": model,
        "input_tokens": fresh + written + read,
        "uncached": fresh,
        "cache_write": written,
        "cache_read": read,
        "output_tokens": sum(m["outputTokens"] for m in per_model),
        "cost_usd": final["total_cost_usd"],  # Claude Code's own estimate at list prices
        "seconds": round(final["duration_ms"] / 1000),
        "requests": len(turns),
        "input_per_request": list(turns.values()),
        "tool_calls": len(tool_calls),
        "tool_result_chars": result_chars,
        "answer": final.get("result", ""),
    }


def run(agent: str, prompt: str, model: str | None = None, effort: str | None = None) -> dict:
    done = subprocess.run(command(agent, model, effort), input=prompt, capture_output=True, text=True,
                          cwd=common.ROOT, timeout=600)
    try:
        return parse(done.stdout)
    except (ValueError, KeyError) as error:
        raise SystemExit(f"{agent} failed: {error}\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("agent")
    parser.add_argument("prompt")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    args = parser.parse_args()
    used = run(args.agent, args.prompt, args.model, args.effort)

    print(used.pop("answer"))
    print("\n--- usage")
    for number, size in enumerate(used.pop("input_per_request"), 1):
        print(f"request {number}: {size:>7,} input tokens")
    for name, value in used.items():
        print(f"{name:18} {value:,}" if isinstance(value, int) else f"{name:18} {value}")


if __name__ == "__main__":
    main()
