"""Technique: put related questions into one request instead of asking them one at a time.

  python -m extension_token_usage.batch --runs 3

Two cases: questions that need the same data, and two big jobs that share little.
This calls the model.
"""
from extension_token_usage import meter, report

RELATED = [("What software version does each device run?", {"versions": r"4\.32\.2"}),
           ("Is Telnet disabled on every device?", {"router allows telnet": r"branch-rtr1"}),
           ("Is every device's clock synchronised with NTP?", {"leaf1 clock": r"leaf1"})]
UNRELATED = [(report.TASK, report.BOTH_FAULTS),
             ("Review CPU, memory and interface errors on every device.", {"CRC errors": r"CRC"})]
TOTALS = ("input_tokens", "cache_read", "output_tokens", "requests", "tool_calls", "seconds", "cost_usd")


def one_by_one(questions: list) -> dict:
    """One run per question, added up."""
    runs = []
    for question, must_find in questions:
        used = meter.run("network-operator", question)
        used["missed"] = report.missed(used["answer"], must_find)
        runs.append(used)
    total = {key: sum(r[key] for r in runs) for key in TOTALS}
    return total | {"model": runs[0]["model"], "input_per_request": runs[0]["input_per_request"],
                    "missed": [m for r in runs for m in r["missed"]],
                    "per_request": [q | {"question": n} for n, r in enumerate(runs, 1) for q in r["per_request"]],
                    "answer": "\n\n".join(r["answer"] for r in runs)}


def together(questions: list) -> dict:
    """The same questions in one message."""
    asked = "Answer each of these:\n" + "\n".join(f"{n}. {q}" for n, (q, _) in enumerate(questions, 1))
    used = meter.run("network-operator", asked)
    used["missed"] = report.missed(used["answer"], {k: v for _, found in questions for k, v in found.items()})
    return used


def main() -> None:
    args = report.arguments(__doc__)
    result = {}
    for label, questions in (("3 related questions", RELATED), ("2 unrelated jobs", UNRELATED)):
        done = report.compare({f"{label}: one at a time": lambda: one_by_one(questions),
                               f"{label}: one message": lambda: together(questions)}, args.runs)
        print("\n" + report.table(done["rows"]))
        result[label] = done
    report.save("batch", result)


if __name__ == "__main__":
    main()
