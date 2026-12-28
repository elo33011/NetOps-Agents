# Step 5: agents working together

**Objective:** have code decide which agent runs, in what order and when to stop.

    health-check -> network-operator -> change-validator (pre) -> YOU apply -> change-validator (post)

Agents do not call each other. `orchestrator.py` runs each one with `claude -p`, takes its answer as
structured data and passes it to the next. It collects the before and after snapshots itself.

## Try it

It uses your Claude Code sign-in. From the lab folder:

    make reset
    .venv/bin/python -m step5_orchestration.orchestrator

When it asks you to apply the change, read the commands, then in another terminal:

    .venv/bin/python simulator/apply_change.py fix-mtu      # or add-vlan30

Type `done`. Each run handles one problem; `--issue "VLAN 30 does not reach leaf1"` skips the health check.
NO_GO, or anything other than `done`, ends the run. Records are kept unencrypted in `runs/<id>/`.

## Exercise

1. Run it, but type `no` at the prompt. Which steps did not run?
2. At the prompt, apply the wrong change (`add-vlan30-wrong`) for the VLAN fault and watch the post-check.
3. Read `cycle()` in `orchestrator.py`: where is each stop point?

**Checkpoint:** `make test5` (needs no model). **Optional next:** [the A2A extension](../extension_a2a/README.md)
