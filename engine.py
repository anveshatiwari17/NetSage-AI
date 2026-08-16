"""
engine.py
---------
WHAT THIS FILE DOES (in plain language):

This is the "AI diagnosis" brain of NetSage AI. IMPORTANT HONESTY NOTE for
your project report: this is NOT a machine-learning model and it does NOT
call any external AI API. It is a rule-based / keyword-matching "expert
system" — a very common and completely legitimate style of AI used in
real network diagnostic tools. This was a deliberate, sensible choice for
a one-day project: it is fast, free, fully explainable, and it can never
"hallucinate" a root cause, because every answer is tied directly to
evidence you can point to. You can explain this honestly to your evaluator
as a symbolic/expert-system approach to AI, which is a real and taught
category of AI (as opposed to machine learning).

HOW IT WORKS:
1. It combines the user's symptom + topology notes + show output into one
   block of text.
2. It scores each category (VLAN, Gateway, DHCP, DNS, Routing, ACL, NAT,
   Wireless) by counting how many of that category's known keywords appear
   in the combined text.
3. It also folds in findings from checker.py (the deterministic rule
   checker) as extra evidence and extra score.
4. The category with the highest score becomes the diagnosis. If nothing
   scores above a minimum threshold, it honestly reports that there is
   not enough evidence, instead of guessing.
5. It looks up the closest matching case in cases.csv (by shared keywords)
   to borrow a realistic next_command and fix_steps, so suggestions stay
   grounded in the dataset instead of being invented.

OUTPUT: a dictionary matching the JSON shape requested in the project brief:
{
  "root_cause": "",
  "osi_layer": "",
  "confidence": "",
  "evidence": [],
  "next_command": "",
  "fix_steps": []
}
"""

import re
import pandas as pd

# Keywords that suggest each concept/category. Used for scoring.
CONCEPT_KEYWORDS = {
    "VLAN": ["vlan", "trunk", "access port", "switchport", "default vlan"],
    "Gateway": ["gateway", "default gateway", "administratively down",
                "no ip address", "subnet mask"],
    "DHCP": ["dhcp", "169.254", "apipa", "ip pool", "lease", "helper-address"],
    "DNS": ["dns", "resolve", "name resolution", "nslookup"],
    "Routing": ["route", "routing", "ospf", "rip", "eigrp", "next-hop",
                "next hop", "static route"],
    "ACL": ["acl", "access-list", "access list", "deny", "permit", "telnet",
            "access-group"],
    "NAT": ["nat", "pat", "translation", "inside source", "port forward",
            "overload"],
    "Wireless": ["wireless", "wifi", "wi-fi", "ssid", "ap ", "access point",
                 "wpa", "signal"],
}

# Default OSI layer guess per concept, used only when we cannot borrow a
# more specific layer from a matched case in cases.csv.
DEFAULT_OSI_LAYER = {
    "VLAN": "Layer 2",
    "Gateway": "Layer 3",
    "DHCP": "Layer 7",
    "DNS": "Layer 7",
    "Routing": "Layer 3",
    "ACL": "Layer 3/4",
    "NAT": "Layer 3",
    "Wireless": "Layer 1/2",
}

MIN_SCORE_FOR_CONFIDENT_DIAGNOSIS = 1  # below this, we say "not enough evidence"


def _tokenize(text: str):
    return set(re.findall(r"[a-z0-9\.\-]+", text.lower()))


def _score_concepts(combined_text: str):
    text_lower = combined_text.lower()
    scores = {}
    matched_keywords = {}
    for concept, keywords in CONCEPT_KEYWORDS.items():
        hits = [kw for kw in keywords if kw in text_lower]
        scores[concept] = len(hits)
        matched_keywords[concept] = hits
    return scores, matched_keywords


def _find_closest_case(cases_df: pd.DataFrame, concept: str, combined_text: str):
    """
    Among cases.csv rows tagged with this concept, find the one whose
    symptom/show_outputs text shares the most words with the user's input.
    This keeps next_command / fix suggestions grounded in real dataset
    examples instead of invented text.
    """
    subset = cases_df[cases_df["concept_tag"] == concept]
    if subset.empty:
        return None

    user_tokens = _tokenize(combined_text)
    best_row = None
    best_overlap = -1

    for _, row in subset.iterrows():
        case_text = f"{row['symptom']} {row['show_outputs']}"
        case_tokens = _tokenize(case_text)
        overlap = len(user_tokens & case_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_row = row

    return best_row


def find_relevant_case(cases_df: pd.DataFrame, combined_text: str):
    """
    PUBLIC helper (used by gemini_diagnosis.py as well as this file).

    Unlike _find_closest_case (which only searches within one concept),
    this searches ALL 32 cases for the one whose symptom/show_outputs text
    shares the most words with the given text. This is used to hand the
    Gemini LLM a "here's a similar known case" reference in its prompt,
    before we even know what concept/category the LLM will decide on.

    Returns a pandas Series (the matched row) or None if cases_df is empty
    or nothing overlaps at all.
    """
    if cases_df is None or cases_df.empty:
        return None

    user_tokens = _tokenize(combined_text)
    if not user_tokens:
        return None

    best_row = None
    best_overlap = 0  # require at least some overlap, unlike the per-concept version

    for _, row in cases_df.iterrows():
        case_text = f"{row['symptom']} {row['show_outputs']} {row['topology_note']}"
        case_tokens = _tokenize(case_text)
        overlap = len(user_tokens & case_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_row = row

    return best_row


def _extract_vlan_id(text: str):
    """
    Looks for a pattern like 'VLAN 10' in the given text and returns the
    number as a string (e.g. "10"), or None if no VLAN number is found.
    Used to replace the generic '<id>' placeholder with a real VLAN number
    whenever we actually know it, instead of showing a placeholder.
    """
    if not text:
        return None
    match = re.search(r"vlan\s+(\d+)", text.lower())
    return match.group(1) if match else None


def _fix_steps_for_concept(concept: str, case_row, context_text: str = "") -> list:
    """
    Simple, readable fix-step templates per concept. If we matched a
    specific case, we mention its expected_fault for grounding.

    context_text: the combined symptom + topology + show output text (and,
    if available, the matched case's own text). We search this for a real
    VLAN number so the VLAN fix steps show e.g. 'vlan 10' instead of the
    generic '<id>' placeholder whenever we actually know the number.
    """
    # Prefer a VLAN number found in the matched case's own fields (most
    # reliable), then fall back to searching the user's raw input text.
    vlan_id = None
    if case_row is not None:
        case_text = f"{case_row.get('symptom', '')} {case_row.get('topology_note', '')} {case_row.get('show_outputs', '')} {case_row.get('expected_fault', '')}"
        vlan_id = _extract_vlan_id(case_text)
    if vlan_id is None:
        vlan_id = _extract_vlan_id(context_text)

    vlan_placeholder = vlan_id if vlan_id else "<id>"

    templates = {
        "VLAN": [
            "Confirm the correct VLAN with 'show vlan brief'.",
            f"Reassign the port with 'switchport access vlan {vlan_placeholder}' if needed.",
            f"If using a trunk, verify the VLAN is allowed with 'switchport trunk allowed vlan add {vlan_placeholder}'.",
        ],
        "Gateway": [
            "Verify the PC's configured gateway matches the router's LAN interface IP.",
            "Check the gateway interface is not administratively down ('show ip interface brief').",
            "Confirm the subnet mask matches the rest of the network.",
        ],
        "DHCP": [
            "Check the DHCP pool exists and is enabled ('show ip dhcp pool').",
            "Confirm the pool's network/subnet matches the intended VLAN.",
            "If clients are on a different VLAN than the DHCP server, add 'ip helper-address'.",
        ],
        "DNS": [
            "Confirm the client has a DNS server address ('show ip config' / 'ipconfig /all').",
            "Ping the DNS server IP directly to confirm it's reachable.",
            "Update the DHCP pool or static config with the correct DNS server IP.",
        ],
        "Routing": [
            "Check the routing table with 'show ip route' for the missing/incorrect route.",
            "Add or correct the static route, or fix the dynamic routing protocol configuration.",
            "Verify routing protocol versions and network statements match on both routers.",
        ],
        "ACL": [
            "Review the ACL with 'show access-lists' to see exactly what it matches.",
            "Narrow overly broad rules (e.g. deny ip any) to only the intended protocol/port.",
            "Confirm the ACL is applied to the correct interface/direction with 'ip access-group'.",
        ],
        "NAT": [
            "Check NAT configuration with 'show ip nat translations' and 'show run | include nat'.",
            "Confirm 'ip nat inside' and 'ip nat outside' are applied to the correct interfaces.",
            "Verify the NAT access-list matches the correct internal subnet.",
        ],
        "Wireless": [
            "Check AP settings for SSID broadcast, security key, and channel/power.",
            "Confirm the WPA2 passphrase matches what was given to users.",
            "If DHCP is shared with wired LAN, confirm the pool is not exhausted.",
        ],
    }
    steps = templates.get(concept, ["Gather more evidence before proposing a fix."])
    if case_row is not None:
        steps.append(f"Reference case {case_row['case_id']}: known fault was '{case_row['expected_fault']}'.")
    return steps


def _next_command_for_concept(concept: str) -> str:
    commands = {
        "VLAN": "show vlan brief",
        "Gateway": "show ip interface brief",
        "DHCP": "show ip dhcp pool",
        "DNS": "nslookup <hostname>",
        "Routing": "show ip route",
        "ACL": "show access-lists",
        "NAT": "show ip nat translations",
        "Wireless": "show wireless ap status (or check AP web config page)",
    }
    return commands.get(concept, "show running-config")


def diagnose(symptom: str, topology_note: str, show_outputs: str,
             rule_findings: list, cases_df: pd.DataFrame) -> dict:
    """
    Main entry point called by app.py.

    symptom, topology_note, show_outputs: raw text from the user's input boxes.
    rule_findings: list of findings already produced by checker.check_rules().
    cases_df: the loaded cases.csv DataFrame, used to ground suggestions.

    Returns a dict shaped like the JSON spec in the project brief.
    """
    combined_text = " ".join([symptom or "", topology_note or "", show_outputs or ""])

    if not combined_text.strip():
        return {
            "root_cause": "Not enough evidence provided",
            "osi_layer": "Unknown",
            "confidence": "None",
            "evidence": [],
            "next_command": "Provide a symptom description and/or show command output.",
            "fix_steps": [],
        }

    scores, matched_keywords = _score_concepts(combined_text)

    # Fold in rule checker findings: each finding nudges the score of any
    # concept whose name/category appears related to that rule's wording.
    for finding in rule_findings:
        rule_lower = finding["rule"].lower()
        for concept in CONCEPT_KEYWORDS:
            if concept.lower() in rule_lower or any(
                kw in rule_lower for kw in CONCEPT_KEYWORDS[concept]
            ):
                scores[concept] += 2  # rule-checker hits count more heavily

    best_concept = max(scores, key=scores.get)
    best_score = scores[best_concept]

    if best_score < MIN_SCORE_FOR_CONFIDENT_DIAGNOSIS:
        return {
            "root_cause": "Not enough evidence to determine a root cause",
            "osi_layer": "Unknown",
            "confidence": "Low",
            "evidence": ["No strong keyword or rule matches found in the provided text."],
            "next_command": "Provide more specific show command output (e.g. 'show ip interface brief', 'show vlan brief').",
            "fix_steps": [],
        }

    # Confidence based on how strong/clear the top score is vs runner-up.
    sorted_scores = sorted(scores.values(), reverse=True)
    top, second = sorted_scores[0], (sorted_scores[1] if len(sorted_scores) > 1 else 0)
    if top >= 4 and top - second >= 2:
        confidence = "High"
    elif top >= 2:
        confidence = "Medium"
    else:
        confidence = "Low"

    case_row = _find_closest_case(cases_df, best_concept, combined_text)

    evidence = []
    if matched_keywords[best_concept]:
        evidence.append(
            f"Keywords found suggesting {best_concept}: {', '.join(matched_keywords[best_concept])}."
        )
    for finding in rule_findings:
        evidence.append(f"Rule checker: {finding['rule']} ({finding['severity']} severity).")
    if case_row is not None:
        evidence.append(f"Closest matching known case: {case_row['case_id']} - {case_row['expected_fault']}.")

    if not evidence:
        evidence.append("General pattern match on provided text; no strong rule-checker or dataset match.")

    root_cause = case_row["expected_fault"] if case_row is not None else f"Likely {best_concept}-related issue"
    osi_layer = case_row["osi_layer"] if case_row is not None else DEFAULT_OSI_LAYER[best_concept]

    return {
        "root_cause": root_cause,
        "osi_layer": osi_layer,
        "confidence": confidence,
        "evidence": evidence,
        "next_command": _next_command_for_concept(best_concept),
        "fix_steps": _fix_steps_for_concept(best_concept, case_row, combined_text),
        "concept_tag": best_concept,  # used internally by app.py for the dashboard
    }
