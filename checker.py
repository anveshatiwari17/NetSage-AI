"""
checker.py
----------
WHAT THIS FILE DOES (in plain language):

This file looks at the "show command output" text that the user pastes in,
and searches for obvious keyword patterns that match common Cisco mistakes
(e.g. "administratively down", "VLAN 1" instead of the expected VLAN, etc.).

This is NOT a real Cisco config parser. It is intentionally simple:
it just searches for known phrases/patterns using Python string matching.

It returns a list of dictionaries. Each dictionary is one "finding",
for example:
    {"rule": "Administratively Down Interface",
     "detail": "Found 'administratively down' in the show output.",
     "severity": "High"}

app.py calls check_rules(show_text) and displays the findings as
deterministic evidence next to the AI diagnosis.
"""

import re

# Each rule is: (rule_name, list of regex patterns to search for, severity)
# If ANY pattern in the list is found (case-insensitive), the rule fires.
RULES = [
    (
        "Administratively Down Interface",
        [r"administratively down"],
        "High",
    ),
    (
        "Interface Down / Line Protocol Down",
        [r"line protocol is down", r"\bdown\b.*\bdown\b"],
        "High",
    ),
    (
        "Port in Wrong VLAN (default VLAN 1)",
        [r"vlan 1\b.*(default|not vlan)", r"under vlan 1"],
        "Medium",
    ),
    (
        "Trunk Port Missing Expected VLAN",
        [r"not listed in the allowed vlan", r"vlan \d+ not allowed"],
        "Medium",
    ),
    (
        "Port Mode Mismatch (trunk vs access)",
        [r"administrative mode: trunk", r"mode: trunk.*should be access"],
        "Medium",
    ),
    (
        "Missing or Wrong Route",
        [r"no route (is )?(listed|present)", r"route.*absent", r"no route for"],
        "High",
    ),
    (
        "Wrong Default Gateway",
        [r"default gateway.*incorrect", r"gateway:.*\(incorrect"],
        "Medium",
    ),
    (
        "Missing IP Address on Interface",
        [r"no ip address", r"no ip address line"],
        "High",
    ),
    (
        "Wrong Subnet Mask",
        [r"subnet mask.*mismatch", r"mask.*mismatched"],
        "Medium",
    ),
    (
        "DHCP Pool Exhausted",
        [r"available:\s*0", r"pool exhausted", r"0 available"],
        "Medium",
    ),
    (
        "DHCP Not Configured",
        [r"no ip dhcp pool", r"dhcp service not enabled"],
        "High",
    ),
    (
        "APIPA Address (169.254.x.x)",
        [r"169\.254\."],
        "High",
    ),
    (
        "Missing DHCP Helper Address",
        [r"missing.*ip helper-address", r"no.*helper-address"],
        "High",
    ),
    (
        "DNS Server Not Assigned",
        [r"dns server:\s*0\.0\.0\.0", r"dns server.*not assigned"],
        "Medium",
    ),
    (
        "OSPF Neighbor Not Forming",
        [r"no neighbors listed", r"neighbor.*not form"],
        "High",
    ),
    (
        "Routing Protocol Version Mismatch",
        [r"version 1.*mismatch", r"mismatched.*version"],
        "Medium",
    ),
    (
        "ACL Blocking More Than Intended",
        [r"deny ip.*any", r"blocks all ip traffic"],
        "High",
    ),
    (
        "ACL Not Applied to Interface",
        [r"no.*ip access-group.*line present", r"acl.*never applied"],
        "Medium",
    ),
    (
        "Implicit Deny Blocking Traffic",
        [r"implicit.*deny", r"no explicit permit"],
        "Medium",
    ),
    (
        "NAT Not Configured",
        [r"no translations present", r"no 'ip nat inside source", r"nat.*not configured"],
        "High",
    ),
    (
        "Missing NAT Inside/Outside on Interface",
        [r"not listed as a nat inside", r"missing.*ip nat inside"],
        "Medium",
    ),
    (
        "Duplicate IP Address",
        [r"duplicate ip", r"ip address conflict"],
        "High",
    ),
    (
        "SSID Broadcast Disabled",
        [r"ssid broadcast:\s*disabled"],
        "Low",
    ),
    (
        "Wireless Security Key Mismatch",
        [r"does not match.*passphrase", r"mismatched key"],
        "Medium",
    ),
    (
        "Weak Wireless Signal Settings",
        [r"transmit power set to low", r"channel.*overlapping"],
        "Low",
    ),
]


def check_rules(show_text: str):
    """
    Look through show_text for known problem patterns.
    Returns a list of finding dicts: {"rule", "detail", "severity"}.
    If show_text is empty, returns an empty list (no false findings).
    """
    if not show_text or not show_text.strip():
        return []

    text = show_text.lower()
    findings = []

    for rule_name, patterns, severity in RULES:
        for pattern in patterns:
            if re.search(pattern, text):
                findings.append({
                    "rule": rule_name,
                    "detail": f"Matched pattern related to '{rule_name}' in the show output.",
                    "severity": severity,
                })
                break  # one match per rule is enough, don't duplicate

    return findings
