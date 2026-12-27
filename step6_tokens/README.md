# Step 6 (extension): token usage and optimization

**Objective:** see where an agent's tokens go, and spend fewer without getting worse answers.

| File | Purpose |
|---|---|
| `meter.py` | Runs one agent and reports tokens per request, cache use, cost and time |
| `compare.py`, `scenarios.yml` | The same task done in different ways, side by side |
| `sizes.py` | How much text each command returns (no model) |
| `measured.json` | The numbers below |
| `.claude/agents/network-operator-lean.md` | network-operator with tighter instructions |

## Where tokens go

An agent works in rounds: the model asks for tools, the tools run, the model reads the results.
**Every round sends the whole conversation again**, so input grows with each one. One run of
network-operator here:

| Request | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Input tokens | 2,193 | 2,279 | 2,933 | 5,814 | 8,312 |

The first request is about 2,200 tokens before anything is read: instructions and tool descriptions.

**Prompt caching** makes the repeated part much cheaper, and Claude Code does it for you. The same request
sent twice cost $0.0050 and then $0.0003, because the second read all 2,190 tokens from cache.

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

    python -m step6_tokens.sizes                  # no model
    python -m step6_tokens.meter network-operator "Branch users cannot reach the servers. Find the cause."
    python -m step6_tokens.compare                # 5 runs; add --runs 3 for medians (about $0.50)

`meter` and `compare` call the model.

## Exercise

1. Run `sizes`. The simulator's output is tiny; on a real device `show running-config` can be thousands of
   lines, and it is sent again on every later request. How would you trim it in `runner.py`?
2. Add a scenario to `scenarios.yml`, for example a question that names the suspect link.
3. In step 5, `--issue` skips the health check. How much does that save?

**Checkpoint:** `make test6` (needs no model).
