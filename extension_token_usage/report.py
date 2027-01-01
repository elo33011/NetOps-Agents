"""Shared by the technique scripts: run each variant, check the answer, print one table."""
import argparse
import json
import re
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = "Branch users cannot reach the servers. Find the cause."
BOTH_FAULTS = {"MTU mismatch": r"MTU", "VLAN 30 missing": r"VLAN ?30|allowed vlan add 30"}
NUMBERS = ("input_tokens", "cache_read", "output_tokens", "requests", "tool_calls", "seconds", "cost_usd")


def missed(answer: str, must_find: dict) -> list[str]:
    return [name for name, pattern in must_find.items() if not re.search(pattern, answer, re.I)]


def per_correct(runs: list[dict]) -> float | None:
    """Everything spent, divided by the answers that were right. A cheap wrong answer is not free."""
    right = sum(not r["missed"] for r in runs)
    return sum(r["cost_usd"] for r in runs) / right if right else None


def summarise(name: str, runs: list[dict]) -> dict:
    row = {"name": name, "model": runs[0]["model"]}
    row.update({key: statistics.median(r[key] for r in runs) for key in NUMBERS})
    row["first_request"] = runs[0]["input_per_request"][0]
    row["correct"] = sum(not r["missed"] for r in runs)
    row["runs"] = len(runs)
    row["per_correct"] = per_correct(runs)
    return row


def compare(variants: dict, count: int) -> dict:
    """variants maps a name to a function that makes one run. Runs take turns, so no variant
    is always the one that finds the cache empty."""
    runs = {name: [] for name in variants}
    for number in range(1, count + 1):
        for name, once in variants.items():
            print(f"{name}: run {number} of {count} ...", flush=True)
            runs[name].append(once())
    return {"rows": [summarise(name, done) for name, done in runs.items()], "runs": runs}


def table(rows: list[dict]) -> str:
    lines = ["| Variant | Model | Input tokens | From cache | Output tokens | Requests | Cost (USD) | Right | Cost per right answer |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        each = "none right" if r["per_correct"] is None else f"{r['per_correct']:.4f}"
        lines.append(f"| {r['name']} | {r['model']} | {r['input_tokens']:,.0f} | {r['cache_read']:,.0f} "
                     f"| {r['output_tokens']:,.0f} | {r['requests']:g} | {r['cost_usd']:.4f} "
                     f"| {r['correct']}/{r['runs']} | {each} |")
    return "\n".join(lines)


def save(name: str, result: dict) -> Path:
    out = HERE.parent / "runs"
    out.mkdir(exist_ok=True)
    path = out / f"{name}.json"
    path.write_text(json.dumps(result, indent=2))
    print(f"\nFull answers and per-request numbers: {path}")
    return path


def arguments(doc: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1, help="runs per variant; medians are shown")
    return parser.parse_args()
