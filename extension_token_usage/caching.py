"""Technique: prompt caching. The same task with caching on and off.

  python -m extension_token_usage.caching --runs 3

Claude Code caches by itself. DISABLE_PROMPT_CACHING=1 turns it off, so you can see what it saves.
This calls the model. Start the simulator first (make sim) and reset it (make reset).
"""
from extension_token_usage import meter, report


def once(env: dict) -> dict:
    used = meter.run("network-operator", report.TASK, env=env)
    used["missed"] = report.missed(used["answer"], report.BOTH_FAULTS)
    return used


def main() -> None:
    args = report.arguments(__doc__)
    result = report.compare({"caching off": lambda: once({"DISABLE_PROMPT_CACHING": "1"}),
                             "caching on": lambda: once({})}, args.runs)
    print("\n" + report.table(result["rows"]))
    print("\nOne run with caching on, request by request:")
    print(meter.request_table(result["runs"]["caching on"][0]))
    report.save("caching", result)


if __name__ == "__main__":
    main()
