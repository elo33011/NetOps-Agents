# Extension: agent to agent, with A2A (proof of concept)

Optional learning after the six steps. It reuses the tools of step 3 and the identities of step 6.

**Objective:** let two agents that each know only part of the network solve a fault by talking to each other.

| Agent | Sees only | Listens on |
|---|---|---|
| `wan-agent` | branch-rtr1 | http://127.0.0.1:9101 |
| `dc-agent` | dc-sw1, leaf1 | http://127.0.0.1:9102 |

In step 5 a script decides who runs and passes the results on. Here there is no script in the middle:
**the agent decides** when to ask the other one, what to ask, and whether to ask again.

```
user ──A2A──> wan-agent ──A2A──> dc-agent
                 │                   │
                MCP                 MCP        (step 6: limited to the agent's own devices)
                 │                   │
             branch-rtr1        dc-sw1, leaf1
```

**MCP** connects an agent to its tools. **A2A** connects an agent to another agent, which has its own
instructions, tools and memory. The caller sees only what the other agent says, not how it works.

| File | Purpose |
|---|---|
| `agents.yml` | The two agents: port, description, instructions. Devices are in step 6's register |
| `server.py` | Serves one agent over A2A: its agent card, and tasks |
| `client.py` | Reads a card, sends a message, follows the task |
| `peers.py` | MCP tools `list_agents` and `ask_agent`, so the model can use the client |
| `brain.py` | What is behind an agent here: one Claude Code run |
| `demo.py` | Starts both agents and prints the conversation |

## The A2A pieces to look for

- **Agent card**: what an agent offers and where to reach it, at `/.well-known/agent-card.json`.
- **Message**: what one agent says to another. It travels as JSON-RPC over HTTP.
- **Task**: the work a message starts. It moves through submitted, working, then completed or failed,
  and streams progress while it works.
- **Artifact**: the result of a task.
- **contextId**: keeps messages in one conversation, so a follow-up is understood.

## Try it

From the lab folder, with the venv active, `make sim` running, and the `claude` CLI logged in.
Give the agents their keys once: `python -m step6_identity.admin setup`.
If you set the lab up before this step, run `pip install -r requirements.txt` first.

    python -m extension_a2a.demo                                  # ask wan-agent the lab's question
    python -m extension_a2a.demo --to dc-agent "The web servers cannot reach the branch. Why?"

To run the agents yourself, start each in its own terminal and talk to them from a third:

    python -m extension_a2a.server wan-agent
    python -m extension_a2a.server dc-agent
    python -m extension_a2a.client cards
    python -m extension_a2a.client ask dc-agent "What MTU is on your link to the branch?"

## What one run did

Question to `wan-agent`: "Branch users cannot reach the servers. Find the cause."

1. `wan-agent` checked the router: OSPF stuck in EXSTART, MTU 1500, no routes.
2. It asked `dc-agent` for the MTU on the other end, and to check the rest of the path to the servers.
3. `dc-agent` found MTU 9216, and also that leaf1's trunk does not carry VLAN 30.
4. `wan-agent` reported both faults, saying which facts came from `dc-agent`.

That was 2 A2A replies, about 56,000 tokens and $0.09 (Claude Code's estimate), from a single run.
Your wording and numbers will differ.

Asked the other way round (`--to dc-agent`, "The web servers cannot reach anyone in the branch office"),
`dc-agent` asked `wan-agent`, then **followed up in the same conversation** to check whether OSPF was enabled
on the branch LAN. 3 replies, about 88,000 tokens and $0.16, again from one run.

Two agents cost more than one: the token side analysis measured about $0.05 for a single agent with
access to every device. Split agents when devices really do belong to different owners, not to save tokens.

## Limits of this proof of concept

- **Authenticated, not encrypted.** A caller sends a token signed with its own key (step 6), and the receiver
  takes the sender's name from it, never from the message. The servers listen on 127.0.0.1 only. Do not expose them.
- **One level of asking.** An agent that was asked cannot ask back, so two agents cannot loop.
- **Discovery is a fixed list** of ports in `agents.yml`. The cards describe the agents; nothing finds them.
- **Tasks and conversations are kept in memory** and are lost when a server stops.
- **The other agent can be wrong.** Its answer is a claim to check, not a fact.
- Both agents here are Claude. A2A allows any framework behind a card, but this lab has not tried one.

## Exercise

1. Read `runs/a2a.jsonl` after a run. What did `wan-agent` tell `dc-agent`, and what did it ask for?
2. Stop one server and ask the other agent the question. Does its answer say what it could not check?
3. Add a third agent to `agents.yml`. What has to change so that each device still has one owner?

**Checkpoint:** `make test-a2a` (needs no model).
