"""Run every scenario in scenarios.yml and compare tokens, cost and whether the answer is still right.

  python -m extension_token_usage.compare             # one run each
  python -m extension_token_usage.compare --runs 3    # medians of three runs, which vary a lot less

This calls the model many times, so it costs tokens. It uses your Claude Code sign-in.
Start the simulator first (make sim) and reset it (make reset).
"""
import argparse
import json
import re
import statistics
from pathlib import Path

import yaml

from extension_token_usage import meter

HERE = Path(__file__).resolve().parent
NUMBERS = ("input_tokens", "cache_read", "output_tokens", "requests", "tool_calls", "seconds", "cost_usd")


def missed(answer: str, must_find: dict) -> list[str]:
    return [name for name, pattern in must_find.items() if not re.search(pattern, answer, re.I)]


def summarise(scenario: dict, runs: list[dict]) -> dict:
    row = {"name": scenario["name"], "change": scenario["change"], "model": runs[0]["model"]}
    row.update({key: statistics.median(r[key] for r in runs) for key in NUMBERS})
    row["correct"] = sum(not r["missed"] for r in runs)
    row["runs"] = len(runs)
    return row


def table(rows: list[dict]) -> str:
    base = rows[0]["cost_usd"]
    lines = ["| Scenario | Model | Input tokens | From cache | Output tokens | Requests | Seconds | Cost (USD) | vs baseline | Found both faults |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['name']} | {r['model']} | {r['input_tokens']:,.0f} | {r['cache_read']:,.0f} "
                     f"| {r['output_tokens']:,.0f} | {r['requests']:g} | {r['seconds']:g} | {r['cost_usd']:.4f} "
                     f"| {r['cost_usd'] / base:.0%} | {r['correct']}/{r['runs']} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    plan = yaml.safe_load((HERE / "scenarios.yml").read_text())

    rows, details = [], []
    for scenario in plan["scenarios"]:
        runs = []
        for number in range(args.runs):
            print(f"{scenario['name']}: run {number + 1} of {args.runs} ...", flush=True)
            used = meter.run(scenario["agent"], plan["prompt"], scenario.get("model"), scenario.get("effort"))
            used["missed"] = missed(used["answer"], plan["must_find"])
            runs.append(used)
            details.append({"scenario": scenario["name"], **used})
        rows.append(summarise(scenario, runs))

    print("\n" + table(rows))
    out = HERE.parent / "runs"
    out.mkdir(exist_ok=True)
    (out / "tokens.json").write_text(json.dumps({"rows": rows, "runs": details}, indent=2))
    print(f"\nFull answers and per-request numbers: {out / 'tokens.json'}")


if __name__ == "__main__":
    main()
