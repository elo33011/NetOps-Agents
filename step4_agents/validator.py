"""Change validation agent.

  python -m step4_agents.validator pre  step4_agents/changes/CHG001.yml    # snapshot + GO / NO_GO
  (the change is executed by someone else)
  python -m step4_agents.validator post step4_agents/changes/CHG001.yml    # snapshot + PASS / FAIL / INCONCLUSIVE

--snapshot-only collects the evidence without calling Claude.
Exit code: 0 for GO or PASS, 1 otherwise.
"""
import asyncio
import difflib
import json
import sys
from pathlib import Path

import yaml
from anthropic import beta_async_tool

from step4_agents import common, prompts

VERDICTS = {"pre": ["GO", "NO_GO"], "post": ["PASS", "FAIL", "INCONCLUSIVE"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": [v for vs in VERDICTS.values() for v in vs]},
        "summary": {"type": "string"},
        "checks": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "ok": {"type": "boolean"}, "evidence": {"type": "string"}},
            "required": ["name", "ok", "evidence"]}},
        "rollback": {"type": "string"},
    },
    "required": ["verdict", "summary", "checks"],
}


async def snapshot(mcp, change: dict) -> dict[str, str]:
    """Run the change's checks directly, so the evidence never depends on what the model chose to run."""
    taken = {}
    for check in change["checks"]:
        result = await mcp.call_tool("run_show_commands", check)
        if result.isError:
            raise SystemExit(f"snapshot failed: {result.content[0].text}")
        data = json.loads(result.content[0].text)
        if not data["ok"]:
            raise SystemExit(f"snapshot failed on {data['device']}: {data['error']}")
        for item in data["results"]:
            taken[f"{data['device']}: {item['command']}"] = item["output"]
    return taken


def diff(before: dict, after: dict) -> str:
    lines = []
    for key in before:
        lines += difflib.unified_diff(before[key].splitlines(), after.get(key, "").splitlines(),
                                      f"before {key}", f"after {key}", lineterm="", n=1)
    return "\n".join(lines) or "no differences"


async def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--snapshot-only"]
    if len(args) != 2 or args[0] not in VERDICTS:
        raise SystemExit(__doc__)
    phase, change_file = args[0], Path(args[1])
    change = yaml.safe_load(change_file.read_text())
    run_dir = common.ROOT / "runs" / change["id"]
    run_dir.mkdir(parents=True, exist_ok=True)

    async with common.mcp_session() as mcp:
        current = await snapshot(mcp, change)
        (run_dir / f"{phase}.json").write_text(json.dumps(current, indent=2))
        prompt = f"{phase.upper()}-CHECK\n\nChange request:\n{change_file.read_text()}\n"
        if phase == "pre":
            prompt += f"\nCurrent state:\n{json.dumps(current, indent=2)}"
        else:
            baseline_file = run_dir / "pre.json"
            if not baseline_file.exists():
                raise SystemExit(f"No baseline. Run the pre-check first: {baseline_file} is missing.")
            before = json.loads(baseline_file.read_text())
            changes = diff(before, current)
            print(changes)
            prompt += (f"\nPre-change snapshot:\n{json.dumps(before, indent=2)}\n"
                       f"\nPost-change snapshot:\n{json.dumps(current, indent=2)}\n\nDiff:\n{changes}")
        if "--snapshot-only" in sys.argv:
            print(f"saved {run_dir / f'{phase}.json'}")
            return 0

        verdict = {}

        async def submit_verdict(**report) -> str:
            if report.get("verdict") not in VERDICTS[phase]:
                return f"Rejected: a {phase}-check verdict is one of {VERDICTS[phase]}."
            verdict.update(report)
            return "Recorded."

        submit = beta_async_tool(submit_verdict, name="submit_verdict", input_schema=SCHEMA,
                                 description="Record the final verdict. Call exactly once, at the end.")
        tools = await common.mcp_tools(mcp, prompts.tool_names("change-validator")) + [submit]
        system = prompts.load("change-validator") + "\n\nRecord your result with submit_verdict."
        async with common.conversation("validator", system, tools) as chat:
            await chat.ask(prompt)

    if not verdict:
        print("No verdict was recorded; treat the change as unvalidated.")
        return 1
    (run_dir / f"{phase}-verdict.json").write_text(json.dumps(verdict, indent=2))
    print(f"\n{change['id']} {phase}-check: {verdict['verdict']}\n{verdict['summary']}")
    for check in verdict["checks"]:
        print(f"  [{'ok' if check['ok'] else 'XX'}] {check['name']}: {check['evidence']}")
    if verdict.get("rollback"):
        print(f"Rollback:\n{verdict['rollback']}")
    return 0 if verdict["verdict"] in ("GO", "PASS") else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
