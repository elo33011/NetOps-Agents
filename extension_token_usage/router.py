"""Technique: classify each request, then send it to a model and effort that match.

  python -m extension_token_usage.router "What software version does leaf1 run?"   # classify and answer
  python -m extension_token_usage.router --compare                                # routed against one model for all

A small model reads only the question and picks a level. routes.yml says which model and effort
each level gets. This calls the model.
"""
import argparse
import json
import subprocess
from pathlib import Path

import yaml

from extension_token_usage import meter, report
from step4_agents import common

PLAN = yaml.safe_load((Path(__file__).resolve().parent / "routes.yml").read_text())
LEVELS = PLAN["levels"]


def classify(question: str) -> dict:
    """One small request: no tools, a short system prompt, an answer that must be one of the levels."""
    rules = "Classify a network operations request.\n" + "\n".join(
        f"{name}: {level['meaning']}" for name, level in LEVELS.items())
    shape = {"type": "object", "properties": {"level": {"enum": list(LEVELS)}}, "required": ["level"],
             "additionalProperties": False}
    done = subprocess.run(
        ["claude", "-p", "--model", "haiku", "--system-prompt", rules, "--tools", "", "--strict-mcp-config",
         "--settings", meter.WITHOUT_CLAUDE_MD, "--output-format", "json", "--json-schema", json.dumps(shape)],
        input=question, capture_output=True, text=True, cwd=common.ROOT, timeout=300)
    reply = json.loads(done.stdout)
    return {"level": reply["structured_output"]["level"], "cost_usd": reply["total_cost_usd"]}


def answer(question: str, must_find: dict, route: dict | None) -> dict:
    options = {"model": route["model"], "effort": route["effort"]} if route else {}
    used = meter.run("network-operator", question, **options)
    used["missed"] = report.missed(used["answer"], must_find)
    return used


def routed(question: str, must_find: dict) -> dict:
    picked = classify(question)
    used = answer(question, must_find, LEVELS[picked["level"]])
    used["cost_usd"] += picked["cost_usd"]  # the classifier is part of the price
    return used | {"level": picked["level"], "classify_cost_usd": picked["cost_usd"]}


def compare(count: int) -> None:
    rows = []
    for item in PLAN["questions"]:
        fixed, chosen = [], []
        for number in range(1, count + 1):
            print(f"{item['ask']}  run {number} of {count} ...", flush=True)
            fixed.append(answer(item["ask"], item["must_find"], None))
            chosen.append(routed(item["ask"], item["must_find"]))
        rows.append({"ask": item["ask"], "expected": item["level"], "picked": [r["level"] for r in chosen],
                     "one_model": report.summarise("one model for all", fixed),
                     "routed": report.summarise("routed", chosen),
                     "classify_cost_usd": sum(r["classify_cost_usd"] for r in chosen) / count})
    print("\n| Question | Level picked | One model for all | Routed | Right (one / routed) |\n|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['ask']} | {r['picked'][0]} | {r['one_model']['cost_usd']:.4f} | {r['routed']['cost_usd']:.4f} "
              f"| {r['one_model']['correct']}/{count}, {r['routed']['correct']}/{count} |")
    total = {key: sum(r[key]["cost_usd"] for r in rows) for key in ("one_model", "routed")}
    print(f"\nAll questions: {total['one_model']:.4f} with one model, {total['routed']:.4f} routed")
    report.save("router", {"rows": rows, "total": total})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    if args.compare:
        return compare(args.runs)
    if not args.question:
        parser.error("give a question, or --compare")
    picked = classify(args.question)
    route = LEVELS[picked["level"]]
    print(f"level: {picked['level']}  ->  model {route['model']}, effort {route['effort']}\n")
    used = answer(args.question, {}, route)
    print(used["answer"])
    print(f"\ncost: {used['cost_usd']:.5f} to answer, {picked['cost_usd']:.5f} to classify")


if __name__ == "__main__":
    main()
