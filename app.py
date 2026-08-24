"""
app.py
------
WHAT THIS FILE DOES (in plain language):

This is the main Streamlit application - the only file you actually
"run". It builds the whole webpage: the input boxes, the Diagnose
button, the diagnosis cards, the human review buttons, and the
dashboard at the bottom.

It does NOT contain the diagnosis logic itself (that lives in
engine.py) or the rule-checking logic (that lives in checker.py).
This file's job is just to display things and wire the buttons together.

HOW STREAMLIT WORKS (if you're new to it):
Every time you click a button or change an input, Streamlit re-runs this
whole file from top to bottom. To remember things between those re-runs
(like "what diagnosis did we just generate?"), we use st.session_state,
which is just a dictionary that survives across re-runs.

Run this file with:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
from datetime import datetime
import os

from checker import check_rules
from engine import diagnose
from gemini_diagnosis import get_llm_diagnosis

# ---------------------------------------------------------------------
# PAGE CONFIG + LIGHT STYLING
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="NetSage AI",
    page_icon="🛰️",
    layout="wide",
)

st.markdown("""
<style>
.block-container {
    padding-top: 3rem;
    padding-bottom: 2rem;
}

.ns-header-title {
    font-size: 2.2rem;
    font-weight: 700;
    color: var(--text-color);
    margin: 0;
    line-height: 1.3;
}

.ns-header-sub {
    color: var(--text-color);
    opacity: 0.7;
    font-size: 1.05rem;
    margin-top: 0.25rem;
    margin-bottom: 1rem;
    line-height: 1.4;
}

.ns-card {
    background-color: var(--secondary-background-color);
    border: 1px solid rgba(128, 128, 128, 0.25);
    border-radius: 10px;
    padding: 1.1rem 1.3rem;
    margin-bottom: 0.8rem;
}

.ns-card h4 {
    margin-top: 0;
    color: #38bdf8;
    font-size: 0.95rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

.ns-card p,
.ns-card li {
    color: var(--text-color);
    font-size: 0.98rem;
}
</style>
""", unsafe_allow_html=True)

CASES_PATH = "cases.csv"
AUDIT_LOG_PATH = "audit_log.csv"

# ---------------------------------------------------------------------
# LOAD DATA (cases dataset). Cached so it's not re-read on every click.
# ---------------------------------------------------------------------
@st.cache_data
def load_cases():
    return pd.read_csv(CASES_PATH)

cases_df = load_cases()

# ---------------------------------------------------------------------
# SESSION STATE - remembers the current diagnosis between button clicks
# ---------------------------------------------------------------------
if "diagnosis" not in st.session_state:
    st.session_state.diagnosis = None
if "rule_findings" not in st.session_state:
    st.session_state.rule_findings = []
if "last_inputs" not in st.session_state:
    st.session_state.last_inputs = {}
if "review_submitted" not in st.session_state:
    st.session_state.review_submitted = False
if "diagnosis_label" not in st.session_state:
    st.session_state.diagnosis_label = ""  # e.g. "🤖 Gemini AI Diagnosis"

# ---------------------------------------------------------------------
# HEADER
# ---------------------------------------------------------------------
st.markdown('<p class="ns-header-title">NetSage AI</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="ns-header-sub">AI-Powered Network Troubleshooting Assistant</p>',
    unsafe_allow_html=True,
)
st.divider()

# ---------------------------------------------------------------------
# INPUT SECTION
# ---------------------------------------------------------------------
st.subheader("1. Describe the Problem")

input_mode = st.radio(
    "Choose input mode",
    ["📂 Select Existing Case", "✍️ Enter New Problem"],
    horizontal=True,
)

# Default values
selected_case = None

if input_mode == "📂 Select Existing Case":

    case_options = cases_df["case_id"].tolist()

    def case_label(case_id):
        row = cases_df[cases_df["case_id"] == case_id].iloc[0]
        return f"{case_id} — {row['concept_tag']} — {row['symptom']}"

    selected_case = st.selectbox(
        "Select a troubleshooting case",
        case_options,
        format_func=case_label,
     )

    case_data = cases_df[cases_df["case_id"] == selected_case].iloc[0]

    st.info(
        f"**Case {selected_case}**  \n"
        f"Concept: **{case_data['concept_tag']}**  |  "
        f"Severity: **{case_data['severity']}**"
    )

    col1, col2 = st.columns(2)

    with col1:
        symptom = st.text_area(
            "Symptom / Problem",
            value=str(case_data["symptom"]),
             key=f"symptom_{selected_case}",
            height=120,
        )

        topology_note = st.text_area(
            "Topology Notes",
            value=str(case_data["topology_note"]),
            key=f"topology_{selected_case}",
            height=120,    
        )

    with col2:
        show_outputs = st.text_area(
            "Show Command Output / Evidence",
            value=str(case_data["show_outputs"]),
            key=f"show_output_{selected_case}",
            height=260,
        )

else:

    col1, col2 = st.columns(2)

    with col1:
        symptom = st.text_area(
            "Symptom / Problem",
            placeholder="e.g. PC in VLAN 10 cannot reach PC in VLAN 20...",
            height=120,
            key="new_symptom",
        )

        topology_note = st.text_area(
            "Topology Notes",
            placeholder="e.g. Two switches connected by a trunk, VLAN 10 and 20 exist...",
            height=120,
            key="new_topology",
        )

    with col2:
        show_outputs = st.text_area(
            "Show Command Output / Evidence",
            placeholder="e.g. show vlan brief -> Fa0/5 is under VLAN 1, not VLAN 10...",
            height=260,
            key="new_show_output",
        )

diagnose_clicked = st.button("🔍 Diagnose", type="primary")

# ---------------------------------------------------------------------
# RUN THE RULE CHECKER, THEN THE GEMINI AI DIAGNOSIS, WHEN CLICKED
# ---------------------------------------------------------------------
# Architecture:
#   symptom + topology + show evidence
#        -> checker.check_rules()          (deterministic findings, unchanged)
#        -> gemini_diagnosis.get_llm_diagnosis()  (real Gemini LLM call)
#        -> IF Gemini fails for any reason -> engine.diagnose()   (rule-based fallback)
#        -> structured diagnosis shown to the user -> Human Review -> Audit Log
if diagnose_clicked:
    if not symptom.strip() and not show_outputs.strip():
        st.warning("Please enter at least a symptom description or show command output before diagnosing.")
    else:
        # Step 1: deterministic rule checker (exactly as before, unchanged).
        findings = check_rules(show_outputs)

        # Step 2: try the real Gemini LLM diagnosis first.
        with st.spinner("Asking Gemini for a diagnosis..."):
            llm_result, llm_status, llm_error = get_llm_diagnosis(
                symptom, topology_note, show_outputs, findings, cases_df
            )

        if llm_result is not None:
            # Gemini succeeded - use its structured diagnosis.
            result = llm_result
            st.session_state.diagnosis_label = "🤖 Gemini AI Diagnosis"
        else:
            # Step 3: Gemini did not return a usable result -> fall back to
            # the existing rule-based engine so the app NEVER breaks.
            result = diagnose(symptom, topology_note, show_outputs, findings, cases_df)
            st.session_state.diagnosis_label = "⚙️ Rule-Based Diagnosis (fallback engine)"

            if llm_status == "no_key":
                st.info(
                    "No GEMINI_API_KEY found in .env — using the built-in rule-based "
                    "diagnosis engine instead. Add a key to .env to enable real Gemini diagnoses."
                )
            else:
                st.warning(f"Gemini AI diagnosis unavailable ({llm_error}). Falling back to the rule-based engine.")

        st.session_state.diagnosis = result
        st.session_state.rule_findings = findings
        st.session_state.last_inputs = {
            "symptom": symptom,
            "topology_note": topology_note,
            "show_outputs": show_outputs,
        }
        st.session_state.review_submitted = False
        st.session_state.edited_fix_text = "\n".join(f"- {s}" for s in result["fix_steps"])

# ---------------------------------------------------------------------
# DIAGNOSIS SECTION
# ---------------------------------------------------------------------
if st.session_state.diagnosis:
    result = st.session_state.diagnosis
    st.subheader("2. Diagnosis")

    # Clearly show whether this diagnosis came from the real Gemini LLM
    # or the rule-based fallback engine, so it's never ambiguous which
    # one produced the result below (required for the demo/evaluation).
    if st.session_state.diagnosis_label:
        st.markdown(f"**{st.session_state.diagnosis_label}**")

    if st.session_state.rule_findings:
        with st.expander(f"🔧 Rule Checker Findings ({len(st.session_state.rule_findings)})", expanded=True):
            for f in st.session_state.rule_findings:
                st.write(f"**{f['rule']}** — {f['severity']} severity. {f['detail']}")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f"""
        <div class="ns-card"><h4>Root Cause</h4><p>{result['root_cause']}</p></div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div class="ns-card"><h4>OSI Layer</h4><p>{result['osi_layer']}</p></div>
        """, unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
        <div class="ns-card"><h4>Confidence</h4><p>{result['confidence']}</p></div>
        """, unsafe_allow_html=True)

    ev_html = "".join(f"<li>{e}</li>" for e in result["evidence"]) or "<li>No evidence available.</li>"
    st.markdown(f"""
    <div class="ns-card"><h4>Evidence</h4><ul>{ev_html}</ul></div>
    """, unsafe_allow_html=True)

    c4, c5 = st.columns(2)
    with c4:
        st.markdown(f"""
        <div class="ns-card"><h4>Next Command</h4><p><code>{result['next_command']}</code></p></div>
        """, unsafe_allow_html=True)
    with c5:
        fix_html = "".join(f"<li>{s}</li>" for s in result["fix_steps"]) or "<li>No fix steps available.</li>"
        st.markdown(f"""
        <div class="ns-card"><h4>Suggested Fix</h4><ul>{fix_html}</ul></div>
        """, unsafe_allow_html=True)

    # -------------------------------------------------------------
    # HUMAN REVIEW SECTION
    # -------------------------------------------------------------
    st.subheader("3. Human Review")
    st.caption("A human always makes the final call. Accept, edit, or reject the AI's suggestion below.")

    default_fix_text = "\n".join(f"- {s}" for s in result["fix_steps"])
    edited_fix = st.text_area(
        "Fix steps (edit if needed before accepting)",
        value=default_fix_text,
        height=140,
        key="edited_fix_text",
    )

    b1, b2, b3 = st.columns(3)
    decision = None
    with b1:
        if st.button("✅ Accept", use_container_width=True):
            decision = "Accepted"
    with b2:
        if st.button("✏️ Edit & Accept", use_container_width=True):
            decision = "Edited"
    with b3:
        if st.button("❌ Reject", use_container_width=True):
            decision = "Rejected"

    if decision:
        # "Accepted" and "Edited" both count as the human agreeing with
        # the AI's overall diagnosis (they just may have tweaked wording).
        # "Rejected" means the human disagreed with the AI's diagnosis.
        ai_human_agree = decision in ("Accepted", "Edited")

        final_fix_text = edited_fix if decision == "Edited" else default_fix_text
        if decision == "Rejected":
            final_fix_text = "N/A - diagnosis rejected by human reviewer."

        new_row = pd.DataFrame([{
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "symptom": st.session_state.last_inputs.get("symptom", ""),
            "root_cause": result["root_cause"],
            "osi_layer": result["osi_layer"],
            "concept_tag": result.get("concept_tag", "Unknown"),
            "confidence": result["confidence"],
            "decision": decision,
            "final_fix_text": final_fix_text.replace("\n", " | "),
            "ai_human_agree": ai_human_agree,
        }])

        # Append to the audit log CSV. If the file doesn't exist yet
        # (e.g. it was deleted), write it fresh with headers.
        header_needed = not os.path.exists(AUDIT_LOG_PATH)
        new_row.to_csv(AUDIT_LOG_PATH, mode="a", header=header_needed, index=False)

        st.session_state.review_submitted = True
        st.success(f"Decision recorded: **{decision}**. This has been added to the audit log.")

# ---------------------------------------------------------------------
# DASHBOARD / STATISTICS SECTION
# ---------------------------------------------------------------------
st.divider()
st.subheader("4. Dashboard & Statistics")

if os.path.exists(AUDIT_LOG_PATH):
    log_df = pd.read_csv(AUDIT_LOG_PATH)
else:
    log_df = pd.DataFrame(columns=[
        "timestamp", "symptom", "root_cause", "osi_layer", "concept_tag",
        "confidence", "decision", "final_fix_text", "ai_human_agree",
    ])

total_cases_in_dataset = len(cases_df)
total_reviewed = len(log_df)
accepted = int((log_df["decision"] == "Accepted").sum()) if total_reviewed else 0
edited = int((log_df["decision"] == "Edited").sum()) if total_reviewed else 0
rejected = int((log_df["decision"] == "Rejected").sum()) if total_reviewed else 0
agreement_pct = round((log_df["ai_human_agree"].mean() * 100), 1) if total_reviewed else 0.0

m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Total Dataset Cases", total_cases_in_dataset)
m2.metric("Reviewed This Session", total_reviewed)
m3.metric("Accepted", accepted)
m4.metric("Edited", edited)
m5.metric("Rejected", rejected)
m6.metric("AI-Human Agreement", f"{agreement_pct}%")

d1, d2 = st.columns(2)
with d1:
    st.markdown("**Issue Types in Dataset**")
    st.bar_chart(cases_df["concept_tag"].value_counts())
with d2:
    st.markdown("**Severity Distribution in Dataset**")
    st.bar_chart(cases_df["severity"].value_counts())

if total_reviewed:
    st.markdown("**Audit Log (most recent first)**")
    st.dataframe(
        log_df.sort_values("timestamp", ascending=False).reset_index(drop=True),
        use_container_width=True,
        height=250,
    )
else:
    st.info("No reviews recorded yet this session. Diagnose a case above and submit a review to populate the audit log.")

with st.expander("📁 View full cases.csv dataset"):
    st.dataframe(cases_df, use_container_width=True)
