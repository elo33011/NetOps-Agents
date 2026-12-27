"""Run one incident cycle: detect, diagnose, pre-check, (you make the change), post-check.

  python -m step5_orchestration.orchestrator                          # start from a health check
  python -m step5_orchestration.orchestrator --issue "OSPF is down"   # start from a known problem

Uses the Claude Code CLI you are already signed in to. No agent can change a device.
Exit code: 0 if the network is healthy or the change passes, 1 otherwise.
"""
import argparse
import asyncio
import datetime
import json
import subprocess
import sys

import yaml

from step2_runner import runner
from step4_agents import common, prompts
from step4_agents.validator import diff, snapshot

# Always captured before and after, whatever the model asks for, so side effects show up
BASELINE = {
    "cisco_ios": ["show ip interface brief", "show ip ospf neighbor", "show ip route"],
    "cisco_nxos": ["show ip interface brief", "show ip ospf neighbors", "show ip route",
                   "show interface trunk", "show vlan brief"],
    "arista_eos": ["show ip interface brief", "show interfaces trunk", "show vlan"],
}
TEXT = {"type": "string"}
LIST = {"type": "array", "items": TEXT}


def schema(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties)}


HEALTH = schema(healthy={"type": "boolean"}, summary=TEXT,
                issues={"type": "array", "items": schema(severity={"enum": ["CRITICAL", "WARNING"]},
                                                         description=TEXT)})
PROPOSAL = schema(fixable={"type": "boolean"}, root_cause=TEXT, title=TEXT,
                  steps={**TEXT, "description": "Configuration commands, per device, for an engineer to type"},
                  success_criteria=LIST, rollback=TEXT,
                  checks={"type": "array", "items": schema(device=TEXT, commands=LIST)})


def verdict_schema(*values) -> dict:
    return schema(verdict={"enum": list(values)}, summary=TEXT, rollback=TEXT,
                  checks={"type": "array", "items": schema(name=TEXT, ok={"type": "boolean"}, evidence=TEXT)})


def ask(agent: str, prompt: str, output: dict) -> dict:
    """Run one subagent headless and return its answer as data."""
    print(f"\n... {agent} is working", flush=True)
    allowed = ",".join(f"mcp__netops__{t}" for t in sorted(prompts.tool_names(agent)))
    done = subprocess.run(
        ["claude", "-p", "--agent", agent, "--mcp-config", ".mcp.json", "--strict-mcp-config",
         "--allowedTools", allowed, "--output-format", "json", "--json-schema", json.dumps(output)],
        input=prompt, capture_output=True, text=True, cwd=common.ROOT, timeout=600)
    try:
        reply = json.loads(done.stdout)
        return reply["structured_output"]
    except (json.JSONDecodeError, KeyError):
        raise SystemExit(f"{agent} failed:\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")


def build_checks(proposed: list[dict]) -> list[dict]:
    """Baseline checks for every device, plus the proposed ones that pass the allowlist."""
    wanted = {device: list(BASELINE[platform]) for device, platform in runner.devices().items()}
    for check in proposed:
        for command in check["commands"]:
            try:
                runner.validate(check["device"], [command])
            except runner.RequestError as error:
                print(f"  ignoring a proposed check: {error}")
                continue
            if command not in wanted[check["device"]]:
                wanted[check["device"]].append(command)
    size = runner.MAX_COMMANDS
    return [{"device": d, "commands": c[i:i + size]} for d, c in wanted.items() for i in range(0, len(c), size)]


def show(title: str, result: dict) -> None:
    print(f"\n=== {title}: {result['verdict']}\n{result['summary']}")
    for check in result["checks"]:
        print(f"  [{'ok' if check['ok'] else 'XX'}] {check['name']}: {check['evidence']}")


async def take(change: dict) -> dict:
    async with common.mcp_session() as mcp:
        return await snapshot(mcp, change)


async def cycle(issue: str | None, ask=ask, confirm=input) -> int:
    run_id = datetime.datetime.now().strftime("RUN-%Y%m%d-%H%M%S")
    run_dir = common.ROOT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    def save(name, data):
        (run_dir / name).write_text(data if isinstance(data, str) else json.dumps(data, indent=2))

    # 1. Detect
    if not issue:
        health = ask("health-check", "Check the whole network.", HEALTH)
        save("1-health.json", health)
        print(f"\n=== Health\n{health['summary']}")
        for found in health["issues"]:
            print(f"  {found['severity']}: {found['description']}")
        if health["healthy"] or not health["issues"]:
            return 0
        issue = sorted(health["issues"], key=lambda i: i["severity"] != "CRITICAL")[0]["description"]

    # 2. Diagnose
    proposal = ask("network-operator",
                   f"Find the root cause of this one problem and propose the smallest change that fixes it:\n{issue}\n"
                   "Set fixable to false if the evidence does not support a configuration change.", PROPOSAL)
    save("2-proposal.json", proposal)
    print(f"\n=== Diagnosis\n{proposal['root_cause']}")
    if not proposal["fixable"]:
        print("No configuration change proposed. This needs a person.")
        return 1
    change = {"id": run_id, **{k: proposal[k] for k in ("title", "steps", "success_criteria", "rollback")},
              "checks": build_checks(proposal["checks"])}
    change_text = yaml.safe_dump(change, sort_keys=False)
    save("change.yml", change_text)

    # 3. Pre-check
    before = await take(change)
    save("pre.json", before)
    pre = ask("change-validator",
              f"PRE-CHECK\n\nChange request:\n{change_text}\nCurrent state:\n{json.dumps(before, indent=2)}",
              verdict_schema("GO", "NO_GO"))
    save("3-pre-verdict.json", pre)
    show("Pre-check", pre)
    if pre["verdict"] != "GO":
        return 1

    # 4. A person makes the change
    print(f"\n=== Your turn: {change['title']}\n{change['steps']}\n\nRollback:\n{change['rollback']}"
          f"\n\nSaved in {run_dir / 'change.yml'}")
    try:
        answer = confirm("\nReview the commands, apply them, then type 'done' (anything else stops): ")
    except EOFError:
        answer = ""
    if answer.strip().lower() != "done":
        print("Stopped. Nothing was validated after the pre-check.")
        return 1

    # 5. Post-check
    after = await take(change)
    save("post.json", after)
    post = ask("change-validator",
               f"POST-CHECK\n\nChange request:\n{change_text}\nPre-change snapshot:\n{json.dumps(before, indent=2)}\n"
               f"\nPost-change snapshot:\n{json.dumps(after, indent=2)}\n\nDiff:\n{diff(before, after)}",
               verdict_schema("PASS", "FAIL", "INCONCLUSIVE"))
    save("5-post-verdict.json", post)
    show("Post-check", post)
    if post["verdict"] != "PASS":
        print(f"\nRollback (review before applying):\n{post['rollback'] or change['rollback']}")
        return 1
    print("\nChange validated. Run again to look for the next problem.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--issue", help="skip the health check and start from this problem")
    sys.exit(asyncio.run(cycle(parser.parse_args().issue)))
