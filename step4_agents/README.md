# Step 4: agents that use the tools

**Objective:** give a model a role, instructions and a limited set of tools.

An agent is a text file in `.claude/agents/` (at the lab root, where Claude Code looks):
a name, a description, the `tools:` it may use, and its instructions.

| Agent | Purpose |
|---|---|
| network-operator | Finds the root cause of a fault |
| change-validator | GO / NO_GO before a change, PASS / FAIL after it |
| health-check | Rates every device |
| incident-triage | Alert to ticket notes |
| topology-mapper | Compares neighbors with the documented design |
| consistency-auditor | Compares both ends of each link |
| compliance-checker | Explains the code-computed compliance result |
| lifecycle-auditor | Models, serials and versions |
| capacity-reviewer | CPU, memory and interface errors |
| path-tracer | Follows a path hop by hop |

## Try it

From the lab folder, run `claude`, then type:

    Use the network-operator agent: branch users cannot reach the servers.

## Eight tasks

Each starts from a healthy network with one planted problem.

    python simulator/tasks.py list
    python simulator/tasks.py start 1     # prints what to ask
    python simulator/tasks.py answer 1    # compare with the report
    python simulator/tasks.py reset

Type `/clear` in Claude Code between tasks, so earlier findings give no hints.

## Exercise

1. Do tasks 1 to 8.
2. Copy `health-check.md` to a new agent, change its name and instructions, restart `claude` and try it.

## Optional: Python agents (Claude Managed Agents)

These need Claude API access and have not been run against the live API.

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    python -m step4_agents.run list
    python -m step4_agents.run health-check "Check the whole network"
    python -m step4_agents.troubleshoot "Branch users cannot reach the servers in VLAN 10"
    python -m step4_agents.validator pre  step4_agents/changes/CHG002.yml
    python simulator/apply_change.py add-vlan30            # or add-vlan30-wrong
    python -m step4_agents.validator post step4_agents/changes/CHG002.yml

Anthropic hosts the agent loop (beta). Prompts and device output are kept in session history until you
delete it, and sessions are billed for runtime as well as tokens.

**Checkpoint:** `make test4` (needs no model). **Next:** [step 5](../step5_orchestration/README.md)
