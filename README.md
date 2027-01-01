# NetOps-Agents: AI agents for network operations, in six steps

A proof of concept that builds up from plain Ansible playbooks to agents working together.
Each step is a folder with its own README, an exercise and a checkpoint test.

| Step | Learning objective | Folder | Checkpoint |
|---|---|---|---|
| 1 | Use Ansible playbooks to run show commands on devices | `step1_playbooks/` | `make test1` |
| 2 | Wrap the playbooks with ansible-runner, and restrict which commands run | `step2_runner/` | `make test2` |
| 3 | Offer the wrapper as MCP tools | `step3_mcp/` | `make test3` |
| 4 | Create agents that use the tools | `step4_agents/` | `make test4` |
| 5 | Orchestrate agents so they work together | `step5_orchestration/` | `make test5` |
| 6 | Give every agent an identity, and manage it | `step6_identity/` | `make test6` |

**Extensions**, optional after step 6:

- [Let two agents talk to each other with A2A](extension_a2a/README.md) (`make test-a2a`)
- [Measure token usage and reduce it](extension_token_usage/README.md) (`make test-tokens`)

```
step 6   identity: who is asking       step6_identity/
step 5   orchestrator: fixed order, stops for a person
step 4   agents                        .claude/agents/
step 3   MCP server: tools             step3_mcp/server.py
step 2   wrapper: allowlist, redaction step2_runner/runner.py
step 1   one playbook per platform     step1_playbooks/
lab      three simulated devices       simulator/
```

Each step uses only the steps below it.

## Setup (once)

Linux, macOS or Windows with WSL, Python 3.13 or newer.

    make setup

If `python3` is older: `uv venv --python 3.13 --seed .venv && .venv/bin/pip install -r requirements.txt`

## Start the lab

    make sim                  # terminal 1: leave it running
    . .venv/bin/activate      # terminal 2: then follow step1_playbooks/README.md

Run `make reset` at any time to restore the starting state, and `make test` to run every checkpoint.

## The simulated network

![Simulated network topology](simulator/topology.jpg)

| Device | Platform | SSH on your computer |
|---|---|---|
| branch-rtr1 | Cisco IOS router | 127.0.0.1:2201 |
| dc-sw1 | Cisco NX-OS switch | 127.0.0.1:2202 |
| leaf1 | Arista EOS switch | 127.0.0.1:2203 |

Two faults are planted: an OSPF MTU mismatch (branch-rtr1 to dc-sw1) and VLAN 30 missing from leaf1's trunk.
The simulator answers only the commands the lab uses. It is not a network emulator.

## What is restricted, and where

- The **allowlist is in step 2** (`step2_runner/commands.yml`). Everything above step 2 goes through it.
- The **playbooks check less**: platform, and that each command starts with `show `. Run by hand they accept
  any such command, including `show running-config` with secrets, or one with a `| redirect` pipe.
- The subagents in `.claude/agents/` can use only the MCP tools. Your main Claude Code session also has a
  shell, so it is not limited by this allowlist.
  `CLAUDE.md` tells it to stay inside this project and hand requests to a subagent. That is an instruction,
  not a lock.
- **Step 6 gives each agent an identity** that limits its devices, tools and use of configuration. It applies to
  agents started through step 6, not to steps 3 to 5, the extensions or your interactive session.
- In the A2A extension each agent's wrapper is limited to its own devices. The A2A servers listen on this computer
  only and have **no authentication**.
- No tool changes device configuration.

## Using real devices

1. Edit `step1_playbooks/inventory/hosts.yml`; export `NETOPS_USER` and `NETOPS_PASSWORD`.
2. Use a read-only device account. In `step1_playbooks/ansible.cfg`, turn host key checking back on and
   remove `host_key_auto_add`.
3. Redaction is pattern matching and was tested only on fake configs. Run `show running-config` and
   `show logging` through the step 2 CLI and read the output before an agent sees it.
4. The commands and compliance rules have not been run against real equipment.
5. Device output is sent to the model. Decide first what may leave your network.

## If the lab "isn't running"

Start `make sim` in its own terminal. `address already in use` means a simulator is already running.
