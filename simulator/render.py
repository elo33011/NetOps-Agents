"""CLI output for the three simulated devices, driven by a small state file.

Topology:  branch-rtr1 Gi0/1 <-OSPF-> Eth1/1 dc-sw1 Eth1/2 <-trunk-> Et1 leaf1
"""
import json
from pathlib import Path

STATE_FILE = Path(__file__).with_name("state.json")
# Initial state holds two deliberate faults: an MTU mismatch and a VLAN missing from a trunk.
DEFAULT_STATE = {
    "dc_sw1_eth1_1_mtu": 9216, "leaf1_et1_allowed": [10, 20],
    "branch_telnet": True, "leaf1_default_community": True, "leaf1_ntp_synced": False, "leaf1_cpu": 83,
    "dc_sw1_version": "10.3(4a)", "dc_sw1_eth1_1_errors": 0, "leaf1_et20_down": False,
    "leaf1_extra_neighbor": False, "ospf_vlan30_advertised": True,
}


def load_state() -> dict:
    return {**DEFAULT_STATE, **(json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {})}


def vlans(ids) -> str:
    return ",".join(str(v) for v in ids) or "none"


def ios(cmd: str, s: dict) -> str | None:
    full = s["dc_sw1_eth1_1_mtu"] == 1500
    if cmd == "show version":
        return ("Cisco IOS Software, IOSv Software (VIOS-ADVENTERPRISEK9-M), Version 15.9(3)M, RELEASE SOFTWARE\n"
                "branch-rtr1 uptime is 6 weeks, 2 days\n"
                "Cisco IOSv (revision 1.0) with 984321K bytes of memory.\nProcessor board ID 9SIMRTR1")
    if cmd == "show ip interface brief":
        return ("Interface              IP-Address      OK? Method Status                Protocol\n"
                "GigabitEthernet0/1     10.0.12.1       YES NVRAM  up                    up\n"
                "GigabitEthernet0/2     192.168.1.1     YES NVRAM  up                    up\n"
                "Loopback0              10.255.0.1      YES NVRAM  up                    up")
    ifaces = {
        "GigabitEthernet0/1": ("10.0.12.1/30", "Link to dc-sw1 Eth1/1"),
        "GigabitEthernet0/2": ("192.168.1.1/24", "Branch LAN"),
    }

    def iface(name):
        ip, desc = ifaces[name]
        return (f"{name} is up, line protocol is up\n  Description: {desc}\n  Internet address is {ip}\n"
                "  MTU 1500 bytes, BW 1000000 Kbit/sec, DLY 10 usec,\n  Full Duplex, 1Gbps\n"
                "     0 input errors, 0 CRC, 0 frame\n     0 output errors, 0 collisions, 0 interface resets")

    if cmd == "show interfaces":
        return "\n".join(iface(n) for n in ifaces)
    for name in ifaces:
        if cmd in (f"show interfaces {name}", f"show interfaces {name.replace('GigabitEthernet', 'Gi')}"):
            return iface(name)
        if cmd == f"show ip ospf interface {name}" and name.endswith("0/1"):
            return (f"{name} is up, line protocol is up\n  Internet Address 10.0.12.1/30, Area 0\n"
                    "  Process ID 1, Router ID 10.255.0.1, Network Type POINT_TO_POINT, Cost: 1\n"
                    "  Timer intervals configured, Hello 10, Dead 40, Wait 40, Retransmit 5\n"
                    f"  Neighbor Count is 1, Adjacent neighbor count is {int(full)}")
    if cmd == "show ip route":
        routes = ["Codes: C - connected, L - local, O - OSPF", "",
                  "C        10.0.12.0/30 is directly connected, GigabitEthernet0/1",
                  "C        10.255.0.1/32 is directly connected, Loopback0",
                  "C        192.168.1.0/24 is directly connected, GigabitEthernet0/2"]
        if full:
            routes += [f"O        {p} [110/2] via 10.0.12.2, 00:01:12, GigabitEthernet0/1"
                       for p in ("10.10.10.0/24", "10.10.20.0/24", "10.10.30.0/24", "10.255.0.2/32")
                       if p != "10.10.30.0/24" or s["ospf_vlan30_advertised"]]
        return "\n".join(routes)
    if cmd == "show ip arp":
        return ("Protocol  Address          Age (min)  Hardware Addr   Type   Interface\n"
                "Internet  10.0.12.2              3   5254.0012.0002  ARPA   GigabitEthernet0/1")
    if cmd == "show ip ospf neighbor":
        state = "FULL/  -" if full else "EXSTART/  -"
        return ("Neighbor ID     Pri   State           Dead Time   Address         Interface\n"
                f"10.255.0.2        0   {state:15} 00:00:35    10.0.12.2       GigabitEthernet0/1")
    if cmd == "show cdp neighbors":
        return ("Device ID        Local Intrfce     Holdtme    Capability  Platform  Port ID\n"
                "dc-sw1           Gig 0/1           148             R S    N9K-C9300 Eth 1/1")
    if cmd == "show logging":
        last = ("Dec 23 09:41:10: %OSPF-5-ADJCHG: Process 1, Nbr 10.255.0.2 on GigabitEthernet0/1 from LOADING to FULL"
                if full else
                "Dec 23 08:12:44: %OSPF-5-ADJCHG: Process 1, Nbr 10.255.0.2 on GigabitEthernet0/1 from EXSTART to DOWN, Neighbor Down: Too many retransmissions\n"
                "Dec 23 08:13:44: %OSPF-5-ADJCHG: Process 1, Nbr 10.255.0.2 on GigabitEthernet0/1 from DOWN to EXSTART")
        return "Syslog logging: enabled\n" + last
    return None


def nxos(cmd: str, s: dict) -> str | None:
    mtu, full = s["dc_sw1_eth1_1_mtu"], s["dc_sw1_eth1_1_mtu"] == 1500
    server_vlan30 = 30 in s["leaf1_et1_allowed"]
    if cmd == "show version":
        return (f"Cisco Nexus Operating System (NX-OS) Software\n  NXOS: version {s['dc_sw1_version']}\n"
                "  cisco Nexus9000 C9300v Chassis\n  Device name: dc-sw1\n  Kernel uptime is 41 day(s)")
    if cmd == "show ip interface brief":
        return ('IP Interface Status for VRF "default"(1)\nInterface            IP Address      Interface Status\n'
                "Vlan10               10.10.10.1      protocol-up/link-up/admin-up\n"
                "Vlan20               10.10.20.1      protocol-up/link-up/admin-up\n"
                "Vlan30               10.10.30.1      protocol-up/link-up/admin-up\n"
                "Lo0                  10.255.0.2      protocol-up/link-up/admin-up\n"
                "Eth1/1               10.0.12.2       protocol-up/link-up/admin-up")
    ifaces = {
        "Ethernet1/1": (mtu, "Link to branch-rtr1 Gi0/1", "Internet Address is 10.0.12.2/30"),
        "Ethernet1/2": (9216, "Trunk to leaf1 Et1", "Port mode is trunk"),
    }

    def iface(name):
        m, desc, extra = ifaces[name]
        errors = s["dc_sw1_eth1_1_errors"] if name == "Ethernet1/1" else 0
        return (f"{name} is up\nadmin state is up\n  Description: {desc}\n  {extra}\n"
                f"  MTU {m} bytes, BW 10000000 Kbit, DLY 10 usec\n  full-duplex, 10 Gb/s\n"
                f"  {errors} input error  {errors} CRC  0 output error  0 collision")

    if cmd == "show interface":
        return "\n".join(iface(n) for n in ifaces)
    for name in ifaces:
        if cmd in (f"show interface {name}", f"show interface {name.replace('Ethernet', 'Eth')}"):
            return iface(name)
    if cmd in ("show ip ospf interface Ethernet1/1", "show ip ospf interface Eth1/1"):
        return ("Ethernet1/1 is up, line protocol is up\n  IP address 10.0.12.2/30\n  Process ID 1 VRF default, area 0.0.0.0\n"
                "  State P2P, Network type P2P, cost 1\n  Hello 10, Dead 40, Wait 40, Retransmit 5\n"
                f"  1 Neighbors, flooding to {int(full)}, adjacent with {int(full)}")
    if cmd == "show interface trunk":
        return ("Port          Native  Status        Port\n              Vlan                  Channel\n"
                "Eth1/2        1       trunking      --\n\nPort          Vlans Allowed on Trunk\nEth1/2        10,20,30\n\n"
                "Port          STP Forwarding\nEth1/2        10,20,30")
    if cmd == "show vlan brief":
        return ("VLAN Name                             Status    Ports\n"
                "1    default                          active    \n10   web                              active    Eth1/2\n"
                "20   app                              active    Eth1/2\n30   db                               active    Eth1/2")
    if cmd == "show ip route":
        out = ['IP Route Table for VRF "default"', "10.0.12.0/30, attached, Eth1/1", "10.10.10.0/24, attached, Vlan10",
               "10.10.20.0/24, attached, Vlan20", "10.10.30.0/24, attached, Vlan30", "10.255.0.2/32, attached, Lo0"]
        if full:
            out += [f"{p}\n    *via 10.0.12.1, Eth1/1, [110/2], ospf-1, intra" for p in ("10.255.0.1/32", "192.168.1.0/24")]
        return "\n".join(out)
    if cmd == "show ip ospf neighbors":
        return ("OSPF Process ID 1 VRF default\nTotal number of neighbors: 1\n"
                "Neighbor ID     Pri State            Up Time  Address         Interface\n"
                f"10.255.0.1        1 {'FULL/ -' if full else 'EXSTART/ -':16} 00:01:12 10.0.12.1       Eth1/1")
    if cmd == "show cdp neighbors":
        return ("Device-ID          Local Intrfce  Hldtme Capability  Platform      Port ID\n"
                "branch-rtr1        Eth1/1         154    R           IOSv          Gig0/1\n"
                "leaf1              Eth1/2         120    S           cEOS          Ethernet1")
    if cmd == "show logging":
        lines = ["2026 Dec 23 07:55:02 dc-sw1 %ETHPORT-5-IF_UP: Interface Ethernet1/2 is up in mode trunk"]
        if not full:
            lines.append("2026 Dec 23 08:13:40 dc-sw1 %OSPF-4-NEIGH_ERR: ospf-1 Neighbor 10.255.0.1 on Ethernet1/1: "
                         "DBD exchange not completing, retransmitting")
        if server_vlan30:
            lines.append("2026 Dec 23 09:40:00 dc-sw1 %L2FM-6-MAC_LEARN: MAC 5254.0030.0030 learnt in vlan 30 on Eth1/2")
        return "\n".join(lines)
    return None


def eos(cmd: str, s: dict) -> str | None:
    allowed = s["leaf1_et1_allowed"]
    servers = {10: "Ethernet10", 20: "Ethernet20", 30: "Ethernet30"}
    if cmd == "show version":
        return ("Arista cEOSLab\nHardware version: \nSerial number: SIMLEAF1\nSystem MAC address: 5254.0000.0003\n\n"
                "Software image version: 4.32.2F\nArchitecture: x86_64\nUptime: 3 weeks, 4 days")
    if cmd == "show ip interface brief":
        return ("Interface       IP Address           Status     Protocol         MTU\n"
                "Management0     172.20.20.3/24       up         up              1500")
    ifaces = {"Ethernet1": "Trunk to dc-sw1 Eth1/2", "Ethernet10": "web server",
              "Ethernet20": "app server", "Ethernet30": "db server"}

    down = s["leaf1_et20_down"]

    def iface(name):
        status = "down, line protocol is down (errdisabled)" if down and name == "Ethernet20" else "up, line protocol is up (connected)"
        return (f"{name} is {status}\n  Description: {ifaces[name]}\n"
                "  Ethernet MTU 9214 bytes, BW 10000000 kbit\n  Full-duplex, 10Gb/s\n"
                "     0 input errors, 0 CRC\n     0 output errors, 0 collisions")

    if cmd == "show interfaces":
        return "\n".join(iface(n) for n in ifaces)
    for name in ifaces:
        if cmd in (f"show interfaces {name}", f"show interfaces {name.replace('Ethernet', 'Et')}"):
            return iface(name)
    if cmd == "show interfaces trunk":
        return ("Port            Mode            Status          Native vlan\nEt1             trunk           trunking        1\n\n"
                f"Port            Vlans allowed\nEt1             {vlans(allowed)}\n\n"
                f"Port            Vlans in spanning tree forwarding state\nEt1             {vlans(allowed)}")
    if cmd == "show vlan":
        names = {10: "web", 20: "app", 30: "db"}
        rows = ["VLAN  Name                             Status    Ports", "1     default                          active"]
        for v, port in servers.items():
            members = [port.replace("Ethernet", "Et")] + (["Et1"] if v in allowed else [])
            rows.append(f"{v:<5} {names[v]:32} active    {', '.join(members)}")
        return "\n".join(rows)
    if cmd == "show mac address-table":
        rows = ["Vlan    Mac Address       Type        Ports"]
        for v, port in servers.items():
            if not (down and v == 20):
                rows.append(f"{v:>4}    5254.00{v}.00{v}    DYNAMIC     {port.replace('Ethernet', 'Et')}")
            if v in allowed:
                rows.append(f"{v:>4}    5254.0012.0002    DYNAMIC     Et1")
        return "\n".join(rows)
    if cmd == "show lldp neighbors":
        return ("Port       Neighbor Device ID       Neighbor Port ID    TTL\n"
                "Et1        dc-sw1                   Ethernet1/2         120"
                + ("\nEt30       temp-sw9                 Ethernet1           120" if s["leaf1_extra_neighbor"] else ""))
    if cmd == "show logging":
        lines = ["Dec 23 07:55:01 leaf1 Ebra: %LINEPROTO-5-UPDOWN: Line protocol on Interface Ethernet1, changed state to up"]
        if down:
            lines.append("Dec 23 08:47:10 leaf1 Ebra: %ETH-4-ERRDISABLE: link-flap error detected on Ethernet20, putting Ethernet20 in err-disable state")
        return "\n".join(lines)
    return None


DEVICES = {"branch-rtr1": (2201, ios), "dc-sw1": (2202, nxos), "leaf1": (2203, eos)}
