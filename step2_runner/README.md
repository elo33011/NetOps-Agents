# Step 2: an ansible-runner wrapper

**Objective:** call the playbooks from Python through one safe entry point.

| File | Purpose |
|---|---|
| `runner.py` | Validates the request, picks the playbook, runs it, returns JSON |
| `commands.yml` | The allowlist, per platform |
| `redact.py` | Removes secrets from configs and logs |

The caller gives two things: a **device name** and **1 to 8 commands**. The inventory gives the platform,
and the platform picks both the command list and the playbook (`show_<platform>.yml`).

## Try it

From the lab folder, with the venv active and the simulator running:

    python -m step2_runner.runner list
    python -m step2_runner.runner run branch-rtr1 "show ip ospf neighbor"
    python -m step2_runner.runner run branch-rtr1 "show running-config"    # secrets are <redacted>
    python -m step2_runner.runner run branch-rtr1 "reload"                 # refused before Ansible starts

## Exercise

1. Remove `show logging` from the `cisco_nxos` list in `commands.yml`, request it from `dc-sw1`, then restore it.
2. Try `"show version | redirect tftp://x/y"`. Step 1 would accept it. Read `validate()` to see why this does not.

**Checkpoint:** `make test2`. **Next:** [step 3](../step3_mcp/README.md)
