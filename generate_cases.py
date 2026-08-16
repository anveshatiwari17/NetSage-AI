"""
generate_cases.py
------------------
This is a ONE-TIME helper script. It is not part of the running app.
Its only job is to write cases.csv in a clean, error-free way.

You will not need to run this again unless you want to add more cases.
If you do want to add cases later, add another dictionary to the
`cases` list below and re-run: python generate_cases.py
"""

import csv

cases = [
    # ---------------- VLAN (4) ----------------
    dict(case_id="C001", symptom="PC in Sales department cannot reach PC in HR department, but can reach other PCs in Sales.",
         topology_note="Switch SW1 has VLAN 10 (Sales) and VLAN 20 (HR). Both departments connect through a Layer 3 switch acting as the gateway.",
         show_outputs="show vlan brief -> Fa0/5 is listed under VLAN 1 (default), not VLAN 10 as expected.",
         expected_fault="Port assigned to wrong/default VLAN instead of VLAN 10", osi_layer="Layer 2", concept_tag="VLAN", severity="Medium"),
    dict(case_id="C002", symptom="Two PCs that should be on the same VLAN cannot ping each other even though IP addressing looks correct.",
         topology_note="PC-A and PC-B are both supposed to be in VLAN 30. They connect to SW1 and SW2, which are linked by a trunk.",
         show_outputs="show interfaces trunk on SW1 -> VLAN 30 is NOT listed in the allowed VLAN list on the trunk port.",
         expected_fault="VLAN 30 not allowed across the trunk link", osi_layer="Layer 2", concept_tag="VLAN", severity="Medium"),
    dict(case_id="C003", symptom="A newly added PC has no connectivity at all, not even to its own default gateway.",
         topology_note="New PC connects to switch port Fa0/12, which should be an access port in VLAN 10.",
         show_outputs="show interfaces Fa0/12 switchport -> Administrative Mode: trunk (should be access).",
         expected_fault="Port incorrectly configured as trunk instead of access", osi_layer="Layer 2", concept_tag="VLAN", severity="Medium"),
    dict(case_id="C004", symptom="Devices in VLAN 40 cannot get an IP address from DHCP, while VLAN 10 and 20 work fine.",
         topology_note="VLAN 40 (Guest) was recently created. DHCP is provided by a central router using sub-interfaces (router-on-a-stick).",
         show_outputs="show vlan brief -> VLAN 40 exists on the switch but show running-config on router shows no interface Gi0/0.40 sub-interface.",
         expected_fault="Missing router sub-interface for VLAN 40 (no gateway/DHCP relay path)", osi_layer="Layer 3", concept_tag="VLAN", severity="High"),

    # ---------------- Gateway (4) ----------------
    dict(case_id="C005", symptom="PC can ping other devices in the same LAN but cannot reach any website or outside network.",
         topology_note="PC-A is on 192.168.1.0/24. Gateway router interface is 192.168.1.1.",
         show_outputs="show ip config on PC-A -> Default Gateway: 192.168.1.254 (incorrect, should be .1).",
         expected_fault="Wrong default gateway configured on PC", osi_layer="Layer 3", concept_tag="Gateway", severity="Medium"),
    dict(case_id="C006", symptom="Entire subnet of PCs lost internet access at the same time.",
         topology_note="All PCs in 10.0.0.0/24 use 10.0.0.1 as gateway, which is the router's Gi0/0 interface.",
         show_outputs="show ip interface brief on router -> GigabitEthernet0/0 status: administratively down.",
         expected_fault="Gateway interface administratively shut down", osi_layer="Layer 1/2", concept_tag="Gateway", severity="High"),
    dict(case_id="C007", symptom="One PC in the lab cannot reach the internet while all others in the same room work fine.",
         topology_note="All PCs should be using subnet mask 255.255.255.0 with gateway 172.16.0.1.",
         show_outputs="show ip config on affected PC -> Subnet Mask: 255.255.0.0 (mismatched with rest of network).",
         expected_fault="Wrong subnet mask causing incorrect routing decision for local vs remote traffic", osi_layer="Layer 3", concept_tag="Gateway", severity="Medium"),
    dict(case_id="C008", symptom="After a router reboot, no PCs can reach outside networks even though LAN communication is fine.",
         topology_note="Router Gi0/0 (LAN gateway) should have IP 192.168.5.1/24.",
         show_outputs="show running-config on router -> interface GigabitEthernet0/0 has no ip address line present.",
         expected_fault="Gateway interface has no IP address configured", osi_layer="Layer 3", concept_tag="Gateway", severity="High"),

    # ---------------- DHCP (4) ----------------
    dict(case_id="C009", symptom="PC shows an IP address starting with 169.254.x.x and has no network access.",
         topology_note="DHCP is handled by the router using the 'ip dhcp pool LAN' configuration for 192.168.10.0/24.",
         show_outputs="show run | section dhcp -> no ip dhcp pool configured; DHCP service not enabled on router.",
         expected_fault="DHCP pool/service missing on router (client received APIPA address)", osi_layer="Layer 3/7", concept_tag="DHCP", severity="High"),
    dict(case_id="C010", symptom="Some PCs in the lab get IP addresses, others in the same room do not.",
         topology_note="DHCP pool for 192.168.20.0/24 is configured with a range excluding .1 to .10.",
         show_outputs="show ip dhcp pool -> Total addresses: 254, Leased: 254, Available: 0 (pool exhausted).",
         expected_fault="DHCP pool address range exhausted", osi_layer="Layer 7", concept_tag="DHCP", severity="Medium"),
    dict(case_id="C011", symptom="PCs on a remote VLAN cannot get an IP address even though the DHCP server is on a different VLAN and pool looks correctly configured.",
         topology_note="VLAN 50 clients should receive addresses from a DHCP server located in VLAN 1 via the router.",
         show_outputs="show running-config on router interface for VLAN 50 -> missing 'ip helper-address' pointing to DHCP server.",
         expected_fault="Missing ip helper-address for DHCP relay across VLANs", osi_layer="Layer 3", concept_tag="DHCP", severity="High"),
    dict(case_id="C012", symptom="PC receives an IP address but it is from the wrong subnet, causing no connectivity.",
         topology_note="VLAN 10 devices should get addresses in 192.168.10.0/24 range.",
         show_outputs="show ip dhcp pool -> Pool 'VLAN10POOL' network is 192.168.11.0 255.255.255.0 (wrong subnet configured).",
         expected_fault="DHCP pool configured with incorrect subnet", osi_layer="Layer 7", concept_tag="DHCP", severity="Medium"),

    # ---------------- DNS (3) ----------------
    dict(case_id="C013", symptom="PC can ping an external IP address (8.8.8.8) successfully but cannot open any websites by name.",
         topology_note="DHCP should hand out DNS server 8.8.8.8 to clients along with the gateway address.",
         show_outputs="show ip config on PC -> DNS Server: 0.0.0.0 (not assigned).",
         expected_fault="DNS server not assigned to client (DHCP pool missing dns-server line)", osi_layer="Layer 7", concept_tag="DNS", severity="Medium"),
    dict(case_id="C014", symptom="Internal server name (fileserver.local) cannot be resolved by PCs, though external websites work fine.",
         topology_note="Internal DNS server is configured at 10.10.10.5, separate from the external DNS forwarder.",
         show_outputs="show ip config on PC -> DNS Server: 8.8.8.8 only, internal DNS server 10.10.10.5 not listed.",
         expected_fault="Client missing internal DNS server address", osi_layer="Layer 7", concept_tag="DNS", severity="Low"),
    dict(case_id="C015", symptom="All websites fail to load with 'DNS server not responding' error across the whole lab.",
         topology_note="DNS server device is at 192.168.1.10, reachable on the same subnet as clients.",
         show_outputs="ping 192.168.1.10 from PC -> Request timed out (DNS server unreachable).",
         expected_fault="DNS server host is down or unreachable", osi_layer="Layer 3/7", concept_tag="DNS", severity="High"),

    # ---------------- Routing (5) ----------------
    dict(case_id="C016", symptom="PCs on LAN A cannot reach PCs on LAN B, though both can reach the internet.",
         topology_note="Router R1 connects LAN A (192.168.1.0/24) and Router R2 connects LAN B (192.168.2.0/24), linked via a serial link.",
         show_outputs="show ip route on R1 -> no route listed for network 192.168.2.0/24.",
         expected_fault="Missing static/dynamic route to remote LAN", osi_layer="Layer 3", concept_tag="Routing", severity="High"),
    dict(case_id="C017", symptom="Two branch offices using OSPF cannot see each other's networks.",
         topology_note="R1 and R2 are connected via a WAN link and should both run OSPF area 0.",
         show_outputs="show ip ospf neighbor -> no neighbors listed on either router.",
         expected_fault="OSPF neighbor relationship not forming (likely mismatched network statement or area)", osi_layer="Layer 3", concept_tag="Routing", severity="High"),
    dict(case_id="C018", symptom="Traffic from LAN reaches the internet but return traffic never comes back, causing pages to hang.",
         topology_note="R1 has a default route to ISP router R2 at 203.0.113.1.",
         show_outputs="show ip route on R1 -> S* 0.0.0.0/0 [1/0] via 203.0.113.2 (typo, ISP address is .1 not .2).",
         expected_fault="Default route points to wrong next-hop IP address", osi_layer="Layer 3", concept_tag="Routing", severity="High"),
    dict(case_id="C019", symptom="A specific remote subnet is unreachable while all other remote subnets work fine.",
         topology_note="R1 should have a static route to 172.20.5.0/24 via next-hop 172.20.1.2.",
         show_outputs="show ip route on R1 -> route to 172.20.5.0/24 is completely absent from the routing table.",
         expected_fault="Missing static route for one specific subnet", osi_layer="Layer 3", concept_tag="Routing", severity="Medium"),
    dict(case_id="C020", symptom="After adding a new router to the topology, some previously working routes stopped working.",
         topology_note="R3 was newly added between R1 and R2, and should be running RIPv2 with the other routers.",
         show_outputs="show ip protocols on R3 -> Routing Protocol is 'rip', version 1 (mismatched with R1/R2 which use version 2).",
         expected_fault="Routing protocol version mismatch (RIPv1 vs RIPv2)", osi_layer="Layer 3", concept_tag="Routing", severity="Medium"),

    # ---------------- ACL (4) ----------------
    dict(case_id="C021", symptom="PCs in the Student VLAN cannot reach the Staff file server, even though the route exists and ping to the gateway works.",
         topology_note="An ACL on R1 is supposed to only block Telnet (port 23) from Student VLAN to Staff server, not all traffic.",
         show_outputs="show access-lists on R1 -> access-list 101 deny ip 192.168.30.0 0.0.0.255 any (blocks all IP traffic, not just Telnet).",
         expected_fault="ACL too broad — blocking all traffic instead of only the intended port", osi_layer="Layer 3/4", concept_tag="ACL", severity="High"),
    dict(case_id="C022", symptom="Web traffic (HTTP) from a specific subnet is blocked even though the ACL is meant to allow it.",
         topology_note="ACL 110 on R1 should permit TCP port 80 from 192.168.40.0/24 to any destination.",
         show_outputs="show access-lists on R1 -> access-list 110 has an implicit 'deny any any' at the end and no explicit permit for port 80 is listed above it.",
         expected_fault="Missing explicit permit statement; traffic caught by implicit deny", osi_layer="Layer 3/4", concept_tag="ACL", severity="Medium"),
    dict(case_id="C023", symptom="ACL that should restrict traffic on one interface seems to have no effect at all.",
         topology_note="ACL 120 is configured on R1 to filter traffic entering interface Gi0/1.",
         show_outputs="show running-config interface Gi0/1 -> no 'ip access-group 120 in' line present under the interface.",
         expected_fault="ACL created but never applied to the interface", osi_layer="Layer 3", concept_tag="ACL", severity="Medium"),
    dict(case_id="C024", symptom="Remote management (SSH) to a router works from one admin PC but is blocked from another admin PC on the same VLAN.",
         topology_note="ACL 15 on the router VTY lines should permit only 192.168.1.0/24 (the admin subnet).",
         show_outputs="show access-lists 15 -> permit host 192.168.1.5 only; no entry for 192.168.1.6 (second admin PC).",
         expected_fault="ACL missing entry for second admin host / not using subnet-wide permit", osi_layer="Layer 3/4", concept_tag="ACL", severity="Low"),

    # ---------------- NAT (4) ----------------
    dict(case_id="C025", symptom="Internal PCs can ping each other but none of them can reach the internet.",
         topology_note="R1 should be performing PAT (NAT overload) using its outside interface Gi0/1 for all inside hosts.",
         show_outputs="show ip nat translations -> empty (no translations present); show run -> no 'ip nat inside source list' command found.",
         expected_fault="NAT/PAT not configured on router", osi_layer="Layer 3", concept_tag="NAT", severity="High"),
    dict(case_id="C026", symptom="Internet access works from some inside PCs but not others, though all are on the same subnet.",
         topology_note="Inside interfaces are Gi0/0 (LAN) and Gi0/1 (WAN, marked NAT outside).",
         show_outputs="show ip nat statistics -> Gi0/0 is NOT listed as a NAT inside interface (only Gi0/1 outside is configured).",
         expected_fault="Missing 'ip nat inside' command on the LAN interface", osi_layer="Layer 3", concept_tag="NAT", severity="Medium"),
    dict(case_id="C027", symptom="An internal web server should be reachable from the internet on port 80 but external users get connection refused.",
         topology_note="Static NAT/port-forward should map outside 203.0.113.5:80 to inside server 192.168.1.100:80.",
         show_outputs="show run | include nat -> no static NAT or 'ip nat inside source static tcp' line found for the web server.",
         expected_fault="Missing static NAT (port forward) rule for the internal server", osi_layer="Layer 3/4", concept_tag="NAT", severity="High"),
    dict(case_id="C028", symptom="Internet worked previously but suddenly all inside hosts lost access after a small config change.",
         topology_note="NAT pool 'PUBLICPOOL' should use the public range 203.0.113.10 to 203.0.113.20.",
         show_outputs="show ip nat translations -> multiple 'address already in use' style failures; access-list used by NAT (list 1) shows source network typo 192.168.100.0 instead of 192.168.1.0.",
         expected_fault="NAT access-list matches the wrong internal subnet", osi_layer="Layer 3", concept_tag="NAT", severity="High"),

    # ---------------- Wireless (4) ----------------
    dict(case_id="C029", symptom="Laptop cannot see the lab Wi-Fi network in the list of available networks at all.",
         topology_note="Wireless router/AP should be broadcasting SSID 'CollegeLab' on channel 6.",
         show_outputs="Wireless router config page -> SSID Broadcast: Disabled.",
         expected_fault="SSID broadcast disabled, making the network hidden", osi_layer="Layer 1/2", concept_tag="Wireless", severity="Low"),
    dict(case_id="C030", symptom="Laptop connects to the Wi-Fi network but cannot get an IP address and shows limited connectivity.",
         topology_note="AP is configured in bridge mode and relies on the same DHCP server as the wired LAN.",
         show_outputs="show ip dhcp pool -> pool for wireless VLAN shows 0 available addresses (exhausted), similar to wired DHCP issues.",
         expected_fault="DHCP pool for wireless clients exhausted", osi_layer="Layer 7", concept_tag="Wireless", severity="Medium"),
    dict(case_id="C031", symptom="Laptop can see the Wi-Fi network but repeatedly fails to connect with an 'incorrect password' style error.",
         topology_note="AP security is set to WPA2-PSK with a shared passphrase distributed to students.",
         show_outputs="AP config page -> Security Key field shows a passphrase that does not match the one given to students (mismatched key).",
         expected_fault="Wrong/mismatched WPA2 pre-shared key configured on AP", osi_layer="Layer 2", concept_tag="Wireless", severity="Medium"),
    dict(case_id="C032", symptom="Wireless clients connect fine near the AP but constantly disconnect and reconnect when further away in the room.",
         topology_note="AP transmit power and channel settings were changed during a recent 'optimization' by another student.",
         show_outputs="AP config page -> Transmit Power set to Low; Channel set to a channel overlapping with a neighboring classroom AP.",
         expected_fault="Low AP transmit power combined with channel interference causing weak/unstable signal", osi_layer="Layer 1", concept_tag="Wireless", severity="Low"),
]

fieldnames = ["case_id", "symptom", "topology_note", "show_outputs",
              "expected_fault", "osi_layer", "concept_tag", "severity"]

with open("cases.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    for c in cases:
        writer.writerow(c)

print(f"Wrote {len(cases)} cases to cases.csv")
