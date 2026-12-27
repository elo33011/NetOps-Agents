# Step 3: the wrapper as MCP tools

**Objective:** let an AI model call the wrapper through the Model Context Protocol.

| File | Purpose |
|---|---|
| `server.py` | The MCP server (stdio). Turns Python functions into tools |
| `client.py` | Calls the server by hand, with no model |
| `compliance.py`, `standards.yml` | A pass/fail check computed in code |
| `topology.yml` | The documented design, served as a tool |

The tool name, description and parameters come from each function's name, docstring and type hints.
That description is all a model knows about the tool.

## Try it

From the lab folder:

    python -m step3_mcp.client
    python -m step3_mcp.client run_show_commands '{"device": "leaf1", "commands": ["show interfaces trunk"]}'
    python -m step3_mcp.client check_compliance '{"device": "leaf1"}'

To load it into Claude Code, run `claude` in the lab folder, approve `netops` and type `/mcp`.
The file that registers it is `.mcp.json`.

## Exercise

1. Change a tool's docstring in `server.py`, list the tools again, then undo it.
2. Call `run_show_commands` with `reload`. The refusal from step 2 comes back as a tool error.

**Checkpoint:** `make test3`. **Next:** [step 4](../step4_agents/README.md)
