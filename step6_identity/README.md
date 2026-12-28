# Step 6: give every agent an identity

**Objective:** know which agent is asking, allow each only what it needs, and be able to switch one off.

A name is only a claim. An **identity** is a name the agent can **prove**.

| Part | Question | Here |
|---|---|---|
| Register | Which identities exist, and who answers for each? | `register.yml`: 13 agents and you (`operator`) |
| Credential | How is it proved? | Each has its own key pair and signs a token that lasts 15 minutes |
| Permission | What may it do? | Devices, tools, reading configuration, which agents it may ask |
| Audit | What did it do? | `runs/audit.jsonl`: every allow and refusal |
| Lifecycle | Can I change or stop it? | `disable`, `enable`, `rotate` |

```
you or a script          starts the agent and signs a token with that agent's key
   agent (model)         never sees the key
      step 6 server      checks signature, expiry, status, permission: on every call
         step 3 tools    unchanged
```

**Authentication** is "who are you?" (the signature). **Authorization** is "may you do this?" (the register).
An agent can be genuine and still be refused.

| File | Purpose |
|---|---|
| `register.yml` | Identities, owners and permissions |
| `identity.py` | Keys, tokens, checks and the audit log |
| `server.py` | The step 3 tools behind an identity check, under the same names |
| `admin.py` | Set up, list, disable, rotate, try a call, read the audit |
| `run.py` | Starts a lab agent in Claude Code with its identity |

## Try it (no model)

From the lab folder, with the venv active and `make sim` running. If you set the lab up before this step,
run `pip install -r requirements.txt` first.

    python -m step6_identity.admin setup
    python -m step6_identity.admin list
    python -m step6_identity.admin try wan-agent list_devices
    python -m step6_identity.admin try wan-agent run_show_commands '{"device":"leaf1","commands":["show vlan"]}'
    python -m step6_identity.admin disable health-check
    python -m step6_identity.admin try health-check list_devices
    python -m step6_identity.admin enable health-check
    python -m step6_identity.admin audit

## Run an agent as itself

    python -m step6_identity.run topology-mapper "Map the links and compare them with the design."

The audit of that run is printed at the end. The [A2A extension](../extension_a2a/README.md) uses the same
identities: each agent proves who it is to the other.

## What this does not protect

- **It applies when an agent is started through this step** (or the A2A extension). Steps 3 to 5, and agents
  you use directly in Claude Code, still use the unchecked step 3 server.
- **On one computer the keys are files you can read**, and so can any program running as you, including a
  Claude Code session with a shell. This shows how identity works. It is not isolation.
- A token can be replayed until it expires. Nothing remembers token ids.
- The register is a file. Whoever can edit it can grant anything.
- A2A traffic is not encrypted.

In a company, an identity provider issues the credentials, keys are kept in a vault or tied to the machine,
and the register is managed with review. The questions in the first table stay the same.

## Exercise

1. Take `read_config` away from `health-check`. Run it. What does it report that it could not check?
2. `rotate` an agent's key while a token from before is still unexpired. What happens to it?
3. Add a new agent. Which three things does it need before it can call a tool?

**Checkpoint:** `make test6` (needs no model).
