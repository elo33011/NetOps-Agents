from pathlib import Path

AGENTS = Path(__file__).resolve().parent.parent / ".claude" / "agents"


def load(name: str) -> str:
    """Body of a subagent file, without its front matter."""
    return (AGENTS / f"{name}.md").read_text().split("---", 2)[2].strip()


def tool_names(name: str) -> set[str]:
    """MCP tools the subagent file allows, without the Claude Code prefix."""
    front = (AGENTS / f"{name}.md").read_text().split("---", 2)[1]
    line = next(l for l in front.splitlines() if l.startswith("tools:"))
    return {t.strip().removeprefix("mcp__netops__") for t in line.split(":", 1)[1].split(",")}
