"""Eight lab tasks, one per specialist agent. Each starts from a healthy network plus its own problem.

  python simulator/tasks.py list
  python simulator/tasks.py start 3     # load the problem and print what to ask the agent
  python simulator/tasks.py answer 3    # what a good report should contain
  python simulator/tasks.py reset       # back to the original lab (two faults)
"""
import json
import sys

from render import DEFAULT_STATE, STATE_FILE

HEALTHY = {**DEFAULT_STATE, "dc_sw1_eth1_1_mtu": 1500, "leaf1_et1_allowed": [10, 20, 30],
           "branch_telnet": False, "leaf1_default_community": False, "leaf1_ntp_synced": True, "leaf1_cpu": 9}

TASKS = [
    {"agent": "health-check", "title": "Morning health check",
     "faults": {"leaf1_et20_down": True},
     "ask": "Check the whole network and tell me if anything is wrong.",
     "answer": ["leaf1 is CRITICAL: Ethernet20 (app server) is err-disabled after link flaps",
                "Its MAC address is no longer learned in VLAN 20",
                "The other devices are OK"]},
    {"agent": "incident-triage", "title": "Triage a monitoring alert",
     "faults": {"dc_sw1_eth1_1_mtu": 9216},
     "ask": "Alert 08:14: OSPF neighbor 10.255.0.2 down on branch-rtr1 GigabitEthernet0/1.",
     "answer": ["The alert is still true: the neighbor is in EXSTART",
                "Likely cause: MTU 1500 on branch-rtr1, 9216 on dc-sw1 Eth1/1",
                "Impact: the branch cannot reach the server VLANs"]},
    {"agent": "topology-mapper", "title": "Find the undocumented device",
     "faults": {"leaf1_extra_neighbor": True},
     "ask": "Map the network and compare it with our documentation.",
     "answer": ["Undocumented neighbor temp-sw9 on leaf1 Ethernet30, the db server port",
                "The two documented links are present"]},
    {"agent": "consistency-auditor", "title": "Audit both ends of every link",
     "faults": {"leaf1_et1_allowed": [10, 20]},
     "ask": "Audit every link for mismatched settings.",
     "answer": ["dc-sw1 Eth1/2 allows VLANs 10,20,30 but leaf1 Et1 allows only 10,20",
                "The routed link matches (MTU 1500 on both ends)"]},
    {"agent": "compliance-checker", "title": "Compliance audit",
     "faults": {"branch_telnet": True, "leaf1_default_community": True, "leaf1_ntp_synced": False},
     "ask": "Check every device against our standards.",
     "answer": ["branch-rtr1: telnet enabled", "leaf1: default SNMP community", "leaf1: clock not synchronised",
                "dc-sw1 passes"]},
    {"agent": "lifecycle-auditor", "title": "Software inventory",
     "faults": {"dc_sw1_version": "9.3(5)"},
     "ask": "Give me the software and hardware inventory and flag unapproved versions.",
     "answer": ["dc-sw1 runs NX-OS 9.3(5), which is not on the approved list",
                "branch-rtr1 and leaf1 run approved versions", "Serial numbers for all three devices"]},
    {"agent": "capacity-reviewer", "title": "Capacity and error review",
     "faults": {"leaf1_cpu": 91, "dc_sw1_eth1_1_errors": 4821},
     "ask": "Review capacity and interface errors across the network.",
     "answer": ["leaf1 CPU is 91%, mostly the Bfd process", "dc-sw1 Eth1/1 shows 4821 input and CRC errors",
                "Rates cannot be judged from a single counter reading"]},
    {"agent": "path-tracer", "title": "Trace a broken path",
     "faults": {"ospf_vlan30_advertised": False},
     "ask": "Branch PC 192.168.1.50 cannot reach the database server 10.10.30.10. Trace the path.",
     "answer": ["The path stops at branch-rtr1: it has no route to 10.10.30.10",
                "OSPF is FULL and 10.10.10.0/24 and 10.10.20.0/24 are learned",
                "So dc-sw1 is not advertising 10.10.30.0/24 (Vlan30); the trunk is fine"]},
]


def start(number: int) -> None:
    STATE_FILE.write_text(json.dumps({**HEALTHY, **TASKS[number - 1]["faults"]}))


def main() -> None:
    args = sys.argv[1:]
    if args == ["list"]:
        for n, task in enumerate(TASKS, 1):
            print(f"{n}  {task['agent']:20} {task['title']}")
        return
    if args == ["reset"]:
        STATE_FILE.unlink(missing_ok=True)
        print("back to the original lab")
        return
    if len(args) == 2 and args[0] in ("start", "answer") and args[1] in map(str, range(1, len(TASKS) + 1)):
        task = TASKS[int(args[1]) - 1]
        if args[0] == "start":
            start(int(args[1]))
            print(f"Task {args[1]}: {task['title']}\n\nIn Claude Code, type:\n\n"
                  f"  Use the {task['agent']} agent: {task['ask']}\n")
        else:
            print(f"Task {args[1]} should report:\n" + "".join(f"  - {line}\n" for line in task["answer"]))
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
