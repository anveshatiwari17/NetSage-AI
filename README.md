# NetSage AI — AI-Powered Network Troubleshooting Assistant

A college MVP that takes a network symptom + topology notes + `show`
command output, runs a deterministic rule checker, sends that evidence to a
**real Gemini LLM** for a structured diagnosis (with an automatic rule-based
fallback if Gemini is unavailable), and lets a human accept/edit/reject it —
with every decision logged for audit.

**Architecture:**

```
User symptom + topology + show command evidence
        ↓
checker.py deterministic findings
        ↓
Gemini LLM diagnosis (gemini_diagnosis.py)  --fails?-->  engine.py rule-based fallback
        ↓
structured diagnosis (root_cause, osi_layer, confidence, evidence, next_command, fix_steps)
        ↓
Human Review (Accept / Edit & Accept / Reject)
        ↓
Audit Log + Dashboard
```

---

## 1. What each file does (plain language)

- **`app.py`** — The only file you run. It builds the complete webpage, including input boxes, the Diagnose button, diagnosis cards, Human Review buttons, and the dashboard. It also decides whether to show the Gemini result or the rule-based fallback result.

- **`checker.py`** — The deterministic rule checker. It searches the pasted `show` command output for known problem patterns using keyword/regex matching. Its findings are also passed to Gemini as evidence.

- **`gemini_diagnosis.py`** — Loads the API key from `.env`, builds the prompt using the symptom, topology, show output, rule findings, and a similar known case, then calls the Gemini API and safely parses the response.

- **`diagnose_prompt.md`** — Human-readable documentation of the prompt sent to Gemini. It is provided for reference and is not read by the app at runtime.

- **`engine.py`** — The rule-based fallback diagnosis engine. It is automatically used whenever Gemini is unavailable, such as when there is no API key, no internet connection, or an API failure.

- **`cases.csv`** — The project dataset containing 32 troubleshooting cases covering VLAN, Gateway, DHCP, DNS, Routing, ACL, NAT, and Wireless issues.

- **`generate_cases.py`** — A one-time helper script that created `cases.csv`. It does not need to be run again unless you want to generate additional cases.

- **`audit_log.csv`** — The audit trail. Every Accept, Edit & Accept, or Reject decision made during Human Review is recorded here automatically.

- **`requirements.txt`** — Contains the Python packages required by the project, including Streamlit, Pandas, Google GenAI, and python-dotenv.

- **`.env`** — Stores the `GEMINI_API_KEY` securely for local use. **Never share or commit this file.**

---

## 2. Exact setup commands

Open a terminal **inside your `NetSage-AI` project folder** (the one with
`app.py` in it) and run:

```bash
pip install -r requirements.txt
```

This installs Streamlit, Pandas, `google-genai`, and `python-dotenv`. If
`pip` doesn't work, try `pip3`.
Make sure your `.env` file is in the **same folder as `app.py`** and
contains:

```
GEMINI_API_KEY=your_key_here
```

---

## 3. Exact command to run the app

```bash
streamlit run app.py
```

A browser tab will open automatically (usually at `http://localhost:8501`).
If it doesn't open automatically, copy that URL into your browser.

To stop the app, go back to the terminal and press `Ctrl + C`.

---

## 4. How to demo it to your evaluator

1. **Choose a troubleshooting case** — Use a case from `cases.csv` or enter a network problem manually.

2. **Enter the evidence** — Provide the symptom, topology notes, and relevant `show` command output in the three input sections.

3. **Click `🔍 Diagnose`** — The application first runs the deterministic rule checker and then sends the available evidence to the Gemini LLM for diagnosis.

4. **Review the diagnosis** — The application displays:
   - Root Cause
   - OSI Layer
   - Confidence
   - Evidence
   - Next Command
   - Suggested Fix

   The application also indicates whether the diagnosis came from **Gemini AI** or the **rule-based fallback engine**.

5. **Perform Human Review** — The reviewer can:
   - Click **✅ Accept** to accept the suggested fix.
   - Edit the fix steps and click **✏️ Edit & Accept** to make a human correction.
   - Click **❌ Reject** if the diagnosis is not acceptable.

6. **Check the Dashboard** — The dashboard updates the review statistics and displays:
   - Total dataset cases
   - Accepted cases
   - Edited cases
   - Rejected cases
   - AI-Human Agreement
   - Issue-type distribution
   - Severity distribution
   - Audit log

### Suggested cases for demonstration

The following cases can be used to demonstrate different network troubleshooting scenarios:

- **C001** — VLAN / misassigned port
- **C009** — DHCP / APIPA address
- **C018** — Routing / incorrect default route
- **C021** — ACL / overly broad rule
- **C025** — NAT / missing configuration

For the Human Review demonstration, show at least **5 edited responses** to demonstrate the human-in-the-loop correction process.

---

## 5. Project Architecture and AI Approach

NetSage AI uses multiple components together to provide an explainable network troubleshooting workflow:

1. **`checker.py` — Deterministic Rule Checker**
   The rule checker searches the provided `show` command output for known network problem patterns using keyword and regular-expression matching. Its findings provide additional evidence for the diagnosis.

2. **Gemini LLM — Primary Diagnosis Engine**
   `gemini_diagnosis.py` sends the symptom, topology notes, show command output, rule-checker findings, and relevant dataset context to the Gemini LLM. The model is instructed to base its diagnosis on the provided evidence and return a structured response containing the root cause, OSI layer, confidence, evidence, next command, and suggested fix.

3. **`engine.py` — Rule-Based Fallback**
   If the Gemini API is unavailable because of a missing API key, network problem, API error, or invalid response, the application automatically uses the rule-based diagnosis engine instead. This allows the application to continue functioning even when the LLM is unavailable.

4. **Human-in-the-Loop Review**
   The AI diagnosis is not treated as the final decision. A human reviewer can accept, edit, or reject the suggested fix. Each decision is recorded in `audit_log.csv`.

5. **Dataset Grounding**
   The `cases.csv` dataset contains 32 network troubleshooting cases covering VLAN, Gateway, DHCP, DNS, Routing, ACL, NAT, and Wireless issues. Relevant cases are used to provide additional context for diagnosis and troubleshooting suggestions.

### Security

The Gemini API key is stored in a `.env` file and loaded using `python-dotenv`. The API key is not hard-coded into the source code and should never be shared or committed to a public repository.

---

## 6. Troubleshooting

- **`streamlit: command not found`** — Run `python -m pip install -r requirements.txt` and then `python -m streamlit run app.py`.

- **`ModuleNotFoundError` for `pandas`, `google`, or `dotenv`** — Run `python -m pip install -r requirements.txt`.

- **Gemini diagnosis is unavailable** — Check that `.env` is in the same folder as `app.py`, that `GEMINI_API_KEY` is correctly configured, and that an internet connection is available. If Gemini cannot be reached, the application automatically uses the rule-based fallback engine.

- **Port already in use** — Close the other Streamlit application or run `streamlit run app.py --server.port 8502`.

- **Empty dashboard** — The audit statistics remain empty until a diagnosis is reviewed and an Accept, Edit & Accept, or Reject decision is submitted.

- **Invalid Gemini response** — The application safely handles an invalid response and uses the rule-based fallback engine instead.
