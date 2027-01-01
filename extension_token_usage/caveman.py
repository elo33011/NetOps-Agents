"""Technique: caveman prompts. Say the same instructions in fewer words, or do not load them at all.

  python -m extension_token_usage.caveman --runs 3

Part 1 counts the input tokens of one request that does nothing, with each version of the text.
Part 2 runs the real task with the full and the caveman agent instructions. This calls the model.
"""
from pathlib import Path

from extension_token_usage import meter, report
from step4_agents import common, prompts

HERE = Path(__file__).resolve().parent
NOTHING = "Reply with the single word OK. Call no tools."


def agent(text: str) -> dict:
    """The same agent and tools; only the instructions differ."""
    tools = [f"mcp__netops__{t}" for t in sorted(prompts.tool_names("network-operator"))]
    return {"measured": {"description": "network operator", "prompt": text, "tools": tools}}


FULL = prompts.load("network-operator")
SHORT = (HERE / "caveman" / "network-operator.md").read_text()


def request_tokens(text: str, claude_md: str | None = None) -> int:
    extra = ("--append-system-prompt", claude_md) if claude_md else ()
    used = meter.run("measured", NOTHING, agents=agent(text), extra=extra,
                     tools=[f"mcp__netops__{t}" for t in sorted(prompts.tool_names("network-operator"))])
    return used["input_per_request"][0]


def sizes() -> list[dict]:
    project, terse = (common.ROOT / "CLAUDE.md").read_text(), (HERE / "caveman" / "project-instructions.md").read_text()
    rows = [("full instructions", FULL, None), ("caveman instructions", SHORT, None),
            ("full instructions + CLAUDE.md", FULL, project), ("full instructions + caveman CLAUDE.md", FULL, terse)]
    return [{"name": name, "characters": len(text) + len(md or ""), "input_tokens": request_tokens(text, md)}
            for name, text, md in rows]


def once(text: str) -> dict:
    used = meter.run("measured", report.TASK, agents=agent(text),
                     tools=[f"mcp__netops__{t}" for t in sorted(prompts.tool_names("network-operator"))])
    used["missed"] = report.missed(used["answer"], report.BOTH_FAULTS)
    return used


def main() -> None:
    args = report.arguments(__doc__)
    measured = sizes()
    print(f"\n{'instructions':40} {'characters':>10} {'input tokens per request':>25}")
    for row in measured:
        print(f"{row['name']:40} {row['characters']:>10,} {row['input_tokens']:>25,}")
    result = report.compare({"full instructions": lambda: once(FULL),
                             "caveman instructions": lambda: once(SHORT)}, args.runs)
    print("\n" + report.table(result["rows"]))
    report.save("caveman", result | {"sizes": measured})


if __name__ == "__main__":
    main()
