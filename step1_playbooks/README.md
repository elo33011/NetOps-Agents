# Step 1: Ansible playbooks that run show commands

**Objective:** read information from network devices with Ansible, one playbook per platform.

| File | Purpose |
|---|---|
| `inventory/hosts.yml` | The devices. The group a device is in is its platform |
| `show_cisco_ios.yml`, `show_cisco_nxos.yml`, `show_arista_eos.yml` | One playbook per platform |
| `ansible.cfg` | Connection settings |

Each playbook does three things: refuses the wrong platform or a non-`show` command, runs each command
with `ansible.netcommon.cli_command`, and returns the output.

## Try it

With `make sim` running, in another terminal:

    . .venv/bin/activate
    cd step1_playbooks
    ansible-inventory --graph
    ansible-playbook show_cisco_ios.yml -e '{"target": "branch-rtr1", "show_commands": ["show ip ospf neighbor"]}'

The neighbor shows as `EXSTART`: that is the first planted fault.
A `CryptographyDeprecationWarning` about DSA is harmless.

## Exercise

1. Ask for `reload` instead. Which task refuses it, and did anything reach the device?
2. Run the IOS playbook with `"target": "leaf1"`. Why is it refused?
3. Ask for `show running-config`. It works and prints passwords. A prefix check is not enough
   protection for an automated caller: step 2 fixes that.

**Checkpoint:** `make test1` (from the lab folder). **Next:** [step 2](../step2_runner/README.md)
