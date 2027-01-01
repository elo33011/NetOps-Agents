# Extension: token usage and optimization

Optional learning after the six steps.

**Objective:** see where an agent's tokens go, and spend fewer without getting worse answers.

## Six techniques

| Technique | Script | Measured here |
|---|---|---|
| 1. Metric: cost of each request | `meter.py`, `prices.yml` | Adds up to Claude Code's own total |
| 2. Prompt caching | `caching.py` | Input cost $0.0564 → $0.0283; whole run $0.0797 → $0.0651 |
| 3. Classify and route to a model and effort | `router.py`, `routes.yml` | Five questions: $0.1350 → $0.0645, all still right |
| 4. Caveman prompts | `caveman.py`, `caveman/` | Agent text: 2,190 → 2,086 tokens per request. With `CLAUDE.md`: 3,202 → 2,690 |
| 5. Load tool definitions when needed | `lazy_tools.py`, `many_tools.py` | First request 5,870 → 3,292 tokens, but a longer job cost more: $0.0405 → $0.0556 |
| 6. Package questions into fewer calls | `batch.py` | Three related questions: $0.0913 → $0.0667 (an earlier run: $0.0969 → $0.0499) |

Also here: `sizes.py` (how much text each command returns, no model), `compare.py` with `scenarios.yml`
(an earlier five-way test), `report.py` (shared by the scripts), `measured.json` (the numbers) and the
`network-operator-lean` agent.

Medians of 3 runs, at list price, on the simulator. Its outputs are tiny, so take the figures as examples.

Read them with these limits in mind:

- **Caveman agent instructions changed little.** They are a small part of each request, and the difference in
  cost on the real task was lost in the variation between runs.
- **Delayed tool loading usually cost more here.** It saved only when nothing was cached yet
  ($0.0262 → $0.0176, one run each). Fetching a definition takes a whole extra request, and its
  output tokens cost 100 times as much as cached input. Far more tools were not tested.
- **In a fault hunt, all-tools-loaded stopped after the first fault 3 times out of 3.** The two did different
  work, so `lazy_tools.py` now uses a task that names the facts wanted.
- **Batching two unrelated jobs also cost less** ($0.1368 → $0.0815), but only 1 run in 3 was
  right either way. With large outputs, every later request would carry both jobs.
- **The answer checks are shallow.** They look for key facts, not for a wise fix.

Measured runs leave `CLAUDE.md` out (`--settings` with `claudeMdExcludes`). Your own session still loads it.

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

## Delayed tool loading, in detail

What is involved: the `netmany` MCP server (`many_tools.py`, one tool for each device and show command),
Claude Code's built-in `ToolSearch`, the `ENABLE_TOOL_SEARCH` setting (the only difference between the two
variants) and `meter.py`. "What software version does leaf1 run?", cached:

| Request | All tools loaded | Loaded when needed |
|---|---|---|
| 1 | show_version_on_leaf1, $0.0010 | ToolSearch, for 1 definition, $0.0010 |
| 2 | nothing: it wrote the answer, $0.0015 | show_version_on_leaf1, $0.0008 |
| 3 |  | nothing: it wrote the answer, $0.0012 |
| Total | $0.0025 | $0.0030 |

The page shows the same for a longer job, and the sum of tokens times price that explains it.

## An earlier test: one task, five ways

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
    python -m extension_token_usage.caching --runs 3
    python -m extension_token_usage.router "What software version does leaf1 run?"
    python -m extension_token_usage.router --compare --runs 3
    python -m extension_token_usage.caveman --runs 3
    python -m extension_token_usage.lazy_tools --runs 3
    python -m extension_token_usage.batch --runs 3
    python -m extension_token_usage.compare --runs 3       # the earlier five-way test

All but `sizes` call the model. Running every comparison with `--runs 3` is well over a hundred model requests,
a few dollars at list price. Leave out `--runs` for one run each.

## Exercise

1. Run `sizes`. The simulator's output is tiny; on a real device `show running-config` can be thousands of
   lines, and it is sent again on every later request. How would you trim it in `runner.py`?
2. Add a scenario to `scenarios.yml`, for example a question that names the suspect link.
3. In step 5, `--issue` skips the health check. How much does that save?

**Checkpoint:** `make test-tokens` (needs no model).
