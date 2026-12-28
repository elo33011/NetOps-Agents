"""Start a lab agent in Claude Code with its own identity, then show what it did.

python -m step6_identity.run network-operator "Why can the branch not reach the servers?"
"""
import json
import subprocess
import sys

from step4_agents import prompts
from step6_identity import identity


def command(name: str, question: str, token: str) -> list[str]:
    config = {"mcpServers": {"netops": {"command": sys.executable, "args": ["-m", "step6_identity.server"],
                                        "env": {"NETOPS_TOKEN": token}}}}
    allowed = ",".join(f"mcp__netops__{tool}" for tool in identity.REGISTER[name]["tools"])
    return ["claude", "-p", question, "--agent", name, "--mcp-config", json.dumps(config),
            "--strict-mcp-config", "--allowedTools", allowed]


def main() -> int:
    if len(sys.argv) != 3 or not (prompts.AGENTS / f"{sys.argv[1]}.md").exists():
        print(__doc__)
        return 2
    name, question = sys.argv[1:]
    try:
        token = identity.issue(name)
    except identity.Refused as refusal:
        identity.record(name, "start", "deny", reason=str(refusal))
        print(f"Refused: {refusal}")
        return 1
    before = len(identity.entries())
    done = subprocess.run(command(name, question, token), cwd=identity.HERE.parent, stdin=subprocess.DEVNULL)
    print("\n--- audit of this run")
    print("\n".join(identity.line(e) for e in identity.entries()[before:]))
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
