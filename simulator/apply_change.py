"""Stands in for the engineer (or pipeline) that executes a change on the devices.

  python simulator/apply_change.py fix-mtu | add-vlan30 | add-vlan30-wrong | reset
"""
import json
import sys

from render import STATE_FILE, load_state

CHANGES = {
    "fix-mtu": {"dc_sw1_eth1_1_mtu": 1500},                 # interface Ethernet1/1 / mtu 1500
    "add-vlan30": {"leaf1_et1_allowed": [10, 20, 30]},      # switchport trunk allowed vlan add 30
    "add-vlan30-wrong": {"leaf1_et1_allowed": [30]},        # forgot "add": replaces the whole list
}

name = sys.argv[1] if len(sys.argv) == 2 else None
if name == "reset":
    STATE_FILE.unlink(missing_ok=True)
elif name in CHANGES:
    STATE_FILE.write_text(json.dumps({**load_state(), **CHANGES[name]}))
else:
    sys.exit(__doc__)
print(f"applied: {name}")
