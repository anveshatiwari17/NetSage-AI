"""
gemini_diagnosis.py
--------------------
WHAT THIS FILE DOES (in plain language):

This file adds a REAL Gemini LLM diagnosis layer on top of the existing
project. It does NOT replace engine.py's rule-based diagnose() function -
that function still exists and is used as a safety-net fallback if
anything about the Gemini call goes wrong (missing key, no internet,
bad response, etc.).

THE FLOW (called from app.py):
1. app.py already ran checker.check_rules() on the show-command text.
2. app.py calls get_llm_diagnosis(...) in THIS file, passing the user's
   symptom/topology/show text PLUS the checker's findings.
3. This file builds a prompt (see diagnose_prompt.md for the human-
   readable version of the same prompt) that includes:
     - the symptom, topology notes, show output
     - the deterministic rule-checker findings
     - the closest matching known case from cases.csv (if any)
4. It sends that prompt to Gemini's **Interactions API**
   (client.interactions.create) and asks for a JSON-only response, using
   the current stable Gemini Flash model (gemini-3.6-flash by default).
5. It safely parses the JSON. If ANYTHING goes wrong at any step
   (missing API key, network error, bad JSON, missing keys in the
   response), it returns (None, source, error_message) instead of
   raising an exception - app.py checks for None and falls back to
   engine.diagnose() automatically. The app never crashes because of
   the LLM call.

WHY WE STORE THE API KEY IN .env:
Hard-coding an API key directly in a Python file is a security risk -
anyone who sees the code (e.g. if you upload it to GitHub) would see
your key. Instead, the key lives in a local .env file (which should
NEVER be committed to Git / shared publicly), and python-dotenv loads
it into memory at runtime. The code below never prints or logs the key.
"""

import os
import json
import re

import streamlit as st
from dotenv import load_dotenv

# Load local .env variables when running the app locally.
load_dotenv()

# Local: read from .env
# Streamlit Cloud: read from Streamlit Secrets
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    try:
        GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY")
    except Exception:
        GEMINI_API_KEY = None

# You can override the model by setting GEMINI_MODEL in your .env file.
# gemini-3.6-flash is the current stable, fast Gemini Flash text model
# (as of the current Gemini API docs) - well suited to this kind of
# structured-output task. Older models like gemini-2.5-flash and
# gemini-2.0-flash have been retired for new users, which is why this
# was updated.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

# The exact JSON keys we require back from the model. app.py's diagnosis
# cards read these keys directly, so the LLM's response must match.
REQUIRED_KEYS = [
    "root_cause", "osi_layer", "confidence",
    "evidence", "next_command", "fix_steps", "concept_tag",
]

VALID_CONCEPTS = {"VLAN", "Gateway", "DHCP", "DNS", "Routing", "ACL", "NAT", "Wireless", "Unknown"}


# -----------------------------------------------------------------
# PROMPT CONSTRUCTION
# (Kept here as plain Python strings so the app never depends on a
#  file path existing. diagnose_prompt.md documents the same content
#  for humans to read.)
# -----------------------------------------------------------------
SYSTEM_INSTRUCTION = """You are NetSage AI, an evidence-based network troubleshooting assistant
for Cisco-style Packet Tracer / lab networking scenarios.

STRICT RULES YOU MUST FOLLOW:
1. Use ONLY the evidence given to you in the prompt (symptom, topology
   notes, show-command output, deterministic rule-checker findings, and
   the optional similar known case). Do NOT invent facts.
2. Do NOT pretend a command was run if it was not shown to you.
3. If the evidence provided is insufficient to confidently diagnose a
   root cause, say so honestly in root_cause (e.g. "Not enough evidence
   to determine a root cause") and set confidence to "Low", instead of
   guessing.
4. When evidence IS sufficient, always recommend a concrete next_command
   the user should run to further confirm or narrow down the diagnosis.
5. Respond with ONLY a single valid JSON object - no markdown code
   fences, no explanation text before or after it.

Required JSON output shape (all fields required, use empty string/list
if genuinely unknown):
{
  "root_cause": "string",
  "osi_layer": "string, e.g. Layer 2 / Layer 3 / Layer 7",
  "confidence": "string, one of: High, Medium, Low",
  "evidence": ["short string", "..."],
  "next_command": "string, a single concrete command",
  "fix_steps": ["short string", "..."],
  "concept_tag": "one of: VLAN, Gateway, DHCP, DNS, Routing, ACL, NAT, Wireless, Unknown"
}"""


def _build_user_prompt(symptom, topology_note, show_outputs, rule_findings, case_row):
    """Builds the per-request user prompt text described in diagnose_prompt.md."""
    findings_text = "No rule checker findings."
    if rule_findings:
        findings_text = "\n".join(
            f"- {f['rule']} ({f['severity']})" for f in rule_findings
        )

    case_text = "No closely matching known case found."
    if case_row is not None:
        case_text = (
            f"Case {case_row['case_id']}: {case_row['symptom']} "
            f"| Known fault: {case_row['expected_fault']} "
            f"| OSI layer: {case_row['osi_layer']}"
        )

    return f"""SYMPTOM:
{symptom or "(none provided)"}

TOPOLOGY NOTES:
{topology_note or "(none provided)"}

SHOW COMMAND OUTPUT / EVIDENCE:
{show_outputs or "(none provided)"}

DETERMINISTIC RULE CHECKER FINDINGS (already confirmed, treat as reliable evidence):
{findings_text}

CLOSEST KNOWN REFERENCE CASE FROM DATASET (for context only - the real
symptom above may differ, do not assume it's the same fault unless the
evidence supports it):
{case_text}

Now produce your diagnosis as a single JSON object following the exact
shape defined in your instructions."""


# -----------------------------------------------------------------
# SAFE JSON PARSING
# -----------------------------------------------------------------
def _extract_json_block(raw_text: str) -> str:
    """
    Gemini is asked to return ONLY JSON, but as a safety net this strips
    accidental markdown code fences (```json ... ```) if the model adds
    them anyway, and grabs the {...} block if there's stray text around it.
    """
    text = raw_text.strip()
    # Remove ```json ... ``` or ``` ... ``` fences if present.
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    # If there's still text before/after the JSON object, grab the outermost braces.
    match = re.search(r"\{.*\}", text, re.DOTALL)
    return match.group(0) if match else text


def _safe_parse(raw_text: str) -> dict:
    """
    Parses the model's raw text into our expected dict shape.
    Raises ValueError with a clear message if anything is wrong -
    the caller (get_llm_diagnosis) catches this and triggers the fallback.
    """
    json_text = _extract_json_block(raw_text)
    data = json.loads(json_text)  # raises json.JSONDecodeError if invalid

    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ValueError(f"Gemini response missing required keys: {missing}")

    # Normalize types defensively so app.py's rendering code never breaks,
    # even if the model returns a string where a list was expected, etc.
    if isinstance(data["evidence"], str):
        data["evidence"] = [data["evidence"]]
    if isinstance(data["fix_steps"], str):
        data["fix_steps"] = [data["fix_steps"]]
    if not isinstance(data["evidence"], list):
        data["evidence"] = [str(data["evidence"])]
    if not isinstance(data["fix_steps"], list):
        data["fix_steps"] = [str(data["fix_steps"])]

    if data.get("concept_tag") not in VALID_CONCEPTS:
        data["concept_tag"] = "Unknown"

    return data


# -----------------------------------------------------------------
# MAIN ENTRY POINT (called from app.py)
# -----------------------------------------------------------------
def get_llm_diagnosis(symptom, topology_note, show_outputs, rule_findings, cases_df):
    """
    Tries to get a diagnosis from Gemini.

    Returns a tuple: (result_dict_or_None, status, error_message_or_None)

    status is one of:
      "gemini"   - success, result_dict is filled in and ready to display
      "no_key"   - no GEMINI_API_KEY found in .env, didn't even try calling
      "error"    - the call was attempted but failed (network, bad
                   response, etc.) - result_dict is None

    app.py is responsible for falling back to engine.diagnose() whenever
    result_dict is None.
    """
    if not GEMINI_API_KEY:
        return None, "no_key", "No GEMINI_API_KEY found in .env file."

    try:
        # Imported here (not at the top of the file) so that the whole
        # app still works even if google-genai somehow isn't installed -
        # app.py would just always fall back to the rule-based engine.
        from google import genai

        # engine.py is imported here (not at the top) purely to avoid a
        # circular import, since engine.py does not need to know about
        # this file at all.
        from engine import find_relevant_case

        combined_text = " ".join([symptom or "", topology_note or "", show_outputs or ""])
        case_row = find_relevant_case(cases_df, combined_text)

        user_prompt = _build_user_prompt(symptom, topology_note, show_outputs, rule_findings, case_row)

        client = genai.Client(api_key=GEMINI_API_KEY)

        # NOTE: this uses the current Interactions API (client.interactions.create),
        # which is Google's recommended entry point going forward and is what
        # current Flash models like gemini-3.6-flash are served through.
        # This requires google-genai >= 2.3.0 (see requirements.txt).
        # The older client.models.generate_content(...) call used previously
        # pointed at gemini-2.5-flash, which Google has since retired for
        # new users (this is the 404 error that prompted this fix).
        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=user_prompt,
            system_instruction=SYSTEM_INSTRUCTION,
            response_format={
                "type": "text",
                "mime_type": "application/json",
            },
            generation_config={
                "temperature": 0.2,  # low temperature = more consistent, less "creative" diagnosis
            },
        )

        # interaction.output_text is a convenience property that returns the
        # final text output directly. Some SDK versions may not expose it,
        # so we fall back to reading it from the outputs list manually.
        raw_text = getattr(interaction, "output_text", None)
        if not raw_text:
            for output in getattr(interaction, "outputs", []) or []:
                if getattr(output, "type", None) == "text":
                    raw_text = output.text
                    break

        if not raw_text or not raw_text.strip():
            return None, "error", "Gemini returned an empty response."

        result = _safe_parse(raw_text)
        return result, "gemini", None

    except json.JSONDecodeError as e:
        return None, "error", f"Gemini response was not valid JSON ({e})."
    except ValueError as e:
        return None, "error", str(e)
    except ImportError:
        return None, "error", "google-genai package is not installed."
    except Exception as e:
        # Catches anything else: network errors, auth errors, rate limits,
        # SDK errors, model-not-found errors, etc. We deliberately catch
        # broadly here because this function must NEVER crash the
        # Streamlit app - any failure just means "fall back to the
        # rule-based engine".
        return None, "error", f"Gemini API call failed: {e}"
