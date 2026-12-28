# Extension: token usage and optimization

Optional learning after the six steps.

**Objective:** see where an agent's tokens go, and spend fewer without getting worse answers.

| File | Purpose |
|---|---|
| `meter.py` | Runs one agent and reports tokens per request, cache use, cost and time |
| `compare.py`, `scenarios.yml` | The same task done in different ways, side by side |
| `sizes.py` | How much text each command returns (no model) |
| `measured.json` | The numbers below |
| `.claude/agents/network-operator-lean.md` | network-operator with tighter instructions |

## Where tokens go

A **request** is one call to the model. The model asks for tools, the tools run, and the results go into the
next call. The model keeps no memory between calls, so **every request carries the whole conversation so far**,
and input grows with each one. One run of network-operator here:

| Request | What the model asked for | Total input | From cache | New |
|---|---|---|---|---|
| 1 | List the devices | 2,193 | 982 | 1,209 |
| 2 | Which commands each of the three devices supports | 2,279 | 2,191 | 86 |
| 3 | First sweep: 5 commands on branch-rtr1, 8 each on dc-sw1 and leaf1 | 2,933 | 2,277 | 654 |
| 4 | Closer look: 2 commands on branch-rtr1, 4 on dc-sw1, 8 on leaf1 | 5,708 | 2,931 | 2,775 |
| 5 | Nothing more. It wrote the answer | 8,286 | 5,706 | 2,578 |

The first request is about 2,200 tokens before anything is read: instructions and tool descriptions.

**Prompt caching lowers the price, not the size.** Claude Code does it for you. Per million tokens here, normal
input is $2.00, a cache read $0.10 and a cache write $4.00. For this run that is about $0.031 of input with
caching against $0.043 without, roughly 28% less. The saving is much bigger when everything is already cached:
an identical small request sent twice cost $0.0050, then $0.0003.

To slow the growth: return less from each command, take fewer rounds, and do not run the same command twice.
In this run, 7 of the 8 `leaf1` commands in request 4 had already been run in request 3.

## Measured: one task, five ways

"Branch users cannot reach the servers. Find the cause." Medians of 3 runs each.

| Scenario | Model | Input tokens | Output tokens | Requests | Cost (USD) | vs baseline | Found both faults |
|---|---|---|---|---|---|---|---|
| baseline | claude-sonnet-5-6 | 21,531 | 3,081 | 5 | 0.0540 | 100% | 3/3 |
| tighter instructions | claude-sonnet-5-6 | 27,857 | 2,158 | 6 | 0.0473 | 88% | 3/3 |
| low effort | claude-sonnet-5-6 | 20,913 | 2,906 | 5 | 0.0489 | 91% | 3/3 |
| smaller model | claude-haiku-5-5 | 22,015 | 5,054 | 5 | 0.0038 | 7% | 3/3 |
| instructions + smaller model | claude-haiku-5-5 | 22,788 | 2,796 | 5 | 0.0027 | 5% | **1/3** |

What this showed:

- **The model is the biggest lever.** The smaller one cost 7% as much and still found both faults.
- **The cheapest setup was wrong two times in three.** Both misses never reported the VLAN fault. Always check
  the answer, not only the bill.
- **Tighter instructions helped less than expected.** Shorter answers, but usually one more request, so more
  input. 12% cheaper.
- **Low effort made no clear difference.** 9% is within the spread between runs.
- **The check is shallow.** `compare.py` looks for the two faults by keyword. It does not judge whether the
  proposed fix is wise, so read the answers before switching models.

**No model at all** is cheapest. The compliance-checker agent used about 33,000 tokens ($0.06) to report what
`check_compliance` computes in code for free. Use a model to explain or investigate, not to evaluate a fixed rule.

Costs are Claude Code's own estimate at list price. On a subscription you are not billed per token, but usage
counts against your limits. Your numbers will differ: the model, its version and the agent's choices all vary.

## Try it

From the lab folder, with the venv active and the simulator running:

    python -m extension_token_usage.sizes                  # no model
    python -m extension_token_usage.meter network-operator "Branch users cannot reach the servers. Find the cause."
    python -m extension_token_usage.compare                # 5 runs; add --runs 3 for medians (about $0.50)

`meter` and `compare` call the model.

## Exercise

1. Run `sizes`. The simulator's output is tiny; on a real device `show running-config` can be thousands of
   lines, and it is sent again on every later request. How would you trim it in `runner.py`?
2. Add a scenario to `scenarios.yml`, for example a question that names the suspect link.
3. In step 5, `--issue` skips the health check. How much does that save?

**Checkpoint:** `make test-tokens` (needs no model).
