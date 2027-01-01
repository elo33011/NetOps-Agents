"""Technique: load a tool's definition only when it is needed.

  python -m extension_token_usage.lazy_tools --runs 3

Every tool's name, description and arguments are sent with every request. With ENABLE_TOOL_SEARCH
the model gets only the names, and fetches a definition with ToolSearch when it wants the tool.
many_tools.py offers dozens of tools, to show where this matters. This calls the model.
"""
import json
import sys

from extension_token_usage import many_tools, meter, report

NAMES = [f"mcp__netmany__{t}" for t in many_tools.tools()]
AGENT = {"measured": {"description": "network operator", "tools": NAMES + ["ToolSearch"],
                      "prompt": (report.HERE / "caveman" / "network-operator.md").read_text()
                      .replace("List devices first. Check supported commands before use. ", "")}}
SERVERS = json.dumps({"mcpServers": {"netmany": {"command": sys.executable,
                                                 "args": ["-m", "extension_token_usage.many_tools"]}}})
SHORT_TASK = "What software version does leaf1 run?"
# A longer job that names the facts wanted, so both variants have to do the same work
LONG_TASK = ("Report: the software version of all three devices; the MTU on both ends of the branch-rtr1 to dc-sw1 "
             "link; the OSPF neighbor state on both ends; and the VLANs allowed on both ends of the dc-sw1 to leaf1 trunk.")
LONG_FACTS = {"version": r"4\.32\.2", "MTU": r"9216", "OSPF state": r"EXSTART", "leaf1 VLANs": r"10, ?20(?!, ?30)"}


def once(question: str, must_find: dict, search: bool) -> dict:
    used = meter.run("measured", question, agents=AGENT, servers=SERVERS, tools=NAMES + ["ToolSearch"],
                     env={"ENABLE_TOOL_SEARCH": "true" if search else "false"})
    used["missed"] = report.missed(used["answer"], must_find)
    return used


def main() -> None:
    args = report.arguments(__doc__)
    result = {}
    for label, question, must_find in (("one question", SHORT_TASK, {"version": r"4\.32\.2"}),
                                       ("several facts", LONG_TASK, LONG_FACTS)):
        done = report.compare({f"{label}: all {len(NAMES)} tools loaded": lambda: once(question, must_find, False),
                               f"{label}: loaded when needed": lambda: once(question, must_find, True)}, args.runs)
        print("\n" + report.table(done["rows"]))
        for row in done["rows"]:
            print(f"  first request, {row['name']}: {row['first_request']:,} input tokens")
        result[label] = done
    report.save("lazy_tools", result)


if __name__ == "__main__":
    main()
