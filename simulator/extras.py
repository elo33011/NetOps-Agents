"""Output for inventory, health, configuration and route-lookup commands."""
import ipaddress
import re

# Every secret here is fake. They exist so the redaction tests have something to remove.
RUNNING = {
    "branch-rtr1": """hostname branch-rtr1
enable secret 9 $9$FAKEHASHrtr1
username admin privilege 15 secret 9 $9$FAKEUSERrtr1
snmp-server community N3tM0n-FAKE RO
logging host 10.10.10.50
ntp server 10.10.10.5
tacacs-server key 7 FAKETACACSKEY
interface GigabitEthernet0/1
 description Link to dc-sw1 Eth1/1
 ip address 10.0.12.1 255.255.255.252
router ospf 1
 router-id 10.255.0.1
line vty 0 4
 password 7 FAKEVTYPASS
 transport input {vty}""",
    "dc-sw1": """hostname dc-sw1
feature ospf
username admin password 5 $5$FAKEUSERsw1 role network-admin
snmp-server community N3tM0n-FAKE group network-operator
snmp-server host 10.10.10.50 traps version 2c TRAPFAKE
logging server 10.10.10.50
ntp server 10.10.10.5
interface Ethernet1/1
  description Link to branch-rtr1 Gi0/1
  mtu {mtu}
  ip address 10.0.12.2/30
interface Ethernet1/2
  switchport mode trunk
  switchport trunk allowed vlan 10,20,30""",
    "leaf1": """hostname leaf1
username admin secret sha512 $6$FAKEUSERleaf1
snmp-server community {community} ro
logging host 10.10.10.50
ntp server 10.10.10.5
management telnet
   shutdown
interface Ethernet1
   description Trunk to dc-sw1 Eth1/2
   switchport mode trunk
   switchport trunk allowed vlan {allowed}""",
}
SERIALS = {"branch-rtr1": ("IOSv", "9SIMRTR1"), "dc-sw1": ("N9K-C9300v", "9SIMSW1"), "leaf1": ("cEOSLab", "SIMLEAF1")}
CPU = {"branch-rtr1": 7, "dc-sw1": 12}


def routes(device: str, full: bool, vlan30: bool = True) -> dict[str, str]:
    remote = ["10.10.10.0/24", "10.10.20.0/24", "10.10.30.0/24"]
    if device == "branch-rtr1":
        table = {"10.0.12.0/30": "directly connected, GigabitEthernet0/1",
                 "192.168.1.0/24": "directly connected, GigabitEthernet0/2"}
        if full:
            table.update({p: "via 10.0.12.2, GigabitEthernet0/1, ospf" for p in remote if vlan30 or p != "10.10.30.0/24"})
        return table
    if device == "dc-sw1":
        table = {"10.0.12.0/30": "attached, Eth1/1", **{p: f"attached, Vlan{p.split('.')[2]}" for p in remote}}
        if full:
            table["192.168.1.0/24"] = "via 10.0.12.1, Eth1/1, ospf-1"
        return table
    return {"172.20.20.0/24": "directly connected, Management0"}


def extra(device: str, cmd: str, s: dict) -> str | None:
    model, serial = SERIALS[device]
    cpu = CPU.get(device, s["leaf1_cpu"])
    used = 6400 if cpu >= 75 else 3200  # leaf1 memory climbs with its CPU
    if cmd == "show running-config":
        return RUNNING[device].replace("{mtu}", str(s["dc_sw1_eth1_1_mtu"])).replace(
            "{allowed}", ",".join(map(str, s["leaf1_et1_allowed"]))).replace(
            "{vty}", "telnet ssh" if s["branch_telnet"] else "ssh").replace(
            "{community}", "public" if s["leaf1_default_community"] else "N3tM0n-FAKE")
    if cmd == "show inventory":
        return f'NAME: "Chassis", DESCR: "{model} Chassis"\nPID: {model}   , VID: V01, SN: {serial}'
    if device == "branch-rtr1" and cmd == "show ntp status":
        return "Clock is synchronized, stratum 3, reference is 10.10.10.5"
    if device == "dc-sw1" and cmd == "show ntp peer-status":
        return ("     remote          local       st   poll   reach delay\n"
                "*10.10.10.5       10.0.12.2       2    64     377   0.001")
    if device == "leaf1" and cmd == "show ntp status":
        return ("synchronised to NTP server (10.10.10.5) at stratum 3" if s["leaf1_ntp_synced"]
                else "unsynchronised\n   polling server every 64 s")
    if device == "branch-rtr1" and cmd == "show processes cpu":
        return f"CPU utilization for five seconds: {cpu}%/0%; one minute: {cpu}%; five minutes: {cpu}%"
    if device == "branch-rtr1" and cmd == "show memory statistics":
        return "Head    Total(b)     Used(b)     Free(b)\nProcessor  812345678  301234567  511111111"
    if device == "dc-sw1" and cmd == "show system resources":
        return f"CPU states  :   {cpu}.00% user\nMemory usage:  16400000K total,  7200000K used,  9200000K free"
    if device == "leaf1" and cmd == "show processes top once":
        return (f"%Cpu(s): {cpu}.0 us\nMiB Mem :  8000.0 total,   {8000 - used:.1f} free,  {used:.1f} used\n"
                f"  PID USER   %CPU %MEM COMMAND\n 2211 root   {max(cpu - 9, 1)}.0 11.2 Bfd")
    if device == "branch-rtr1" and cmd == "show interfaces summary":
        return ("Interface               IHQ IQD OHQ OQD  RXBS   TXBS\n"
                "* GigabitEthernet0/1      0   0   0   0  12000  11000\n"
                "* GigabitEthernet0/2      0   0   0   0  98000 120000")
    if device == "dc-sw1" and cmd == "show interface counters":
        return "Port         InOctets    OutOctets\nEth1/1        9912345      8812345\nEth1/2      712345678    698765432"
    if device == "leaf1" and cmd == "show interfaces counters":
        return "Port         InOctets    OutOctets\nEt1         698765432    712345678\nEt10         12345678     23456789"
    match = re.fullmatch(r"show ip route (\d+\.\d+\.\d+\.\d+)", cmd)
    if match:
        address = ipaddress.ip_address(match[1])
        for prefix, via in routes(device, s["dc_sw1_eth1_1_mtu"] == 1500, s["ospf_vlan30_advertised"]).items():
            if address in ipaddress.ip_network(prefix):
                return f"Routing entry for {prefix}\n  {via}"
        return "Network not in table"
    return None
