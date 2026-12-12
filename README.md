# ₹ Vasooli

An agent that recovers delayed payments for Indian micro and small enterprises using the
MSMED Act, 2006, and asks the owner before every step that can't be undone.

Team **OutLiars** (Prakhar Agnihotri, Anantam Singh, Mohit Kumar Sharma, Ayush Soni), BIT Mesra · Code Relay 5.0, IIT Bhubaneswar ·
Web2 track: Agentic AI x TrueFoundry.

**Demo video (1:39):** https://youtu.be/xWVytZcyUB8

**Problem:** about ₹8.1 lakh crore is stuck in delayed payments to MSMEs (Economic Survey 2025-26).
The law says a buyer must pay a micro or small supplier within the agreed period (45 days at most, 15 if
nothing was agreed) and owes compound interest at 3x the RBI bank rate after that. Almost nobody claims it.

**What it does**
1. Reads your receivables ledger (CSV/Excel export from Tally).
2. Works out each invoice's legal due date (s.15) and the statutory interest owed (s.16), and re-checks every figure.
3. Drafts reminders that escalate: gentle → firm (with interest) → legal notice, in English or Hindi.
4. **Stops for your approval** before a money claim or legal notice goes out.
5. Prepares an ODR / Samadhaan case pack. Vasooli never files it; you do.
6. Remembers what it sent, waits 7 days before escalating again, and logs every decision.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -q                         # 22 tests
```

### 1. TrueForge agent (the prototype)

Vasooli's logic is an MCP server (`vasooli/mcp_server.py`). A TrueForge agent calls its tools and
**pauses for the owner** before every send. There is no filing tool at all.

```bash
python -m vasooli.mcp_server                                        # http://127.0.0.1:8765/mcp
# PowerShell: $env:OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]'; npx @truefoundry/trueforge@0.189.0
OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]' npx @truefoundry/trueforge@0.189.0   # http://localhost:8790
python trueforge/register.py                                        # after adding a model key in the UI
```

Full steps: [trueforge/SETUP.md](trueforge/SETUP.md).

| Tool | Kind | What it does |
|---|---|---|
| `scan_ledger` | read | Totals + every overdue invoice; structured error if the ledger is broken |
| `verify_interest` | read | Recompute s.16 interest with the month/day breakdown |
| `plan_actions` | read | Next stage per invoice, the tool to use and the gate that applies |
| `draft_message` | read | EN/HI draft for a stage (LLM or fixed template) |
| `prepare_case_pack` | read | ODR / Samadhaan pack (MD + JSON), saved locally |
| `recovery_report` | read | One-screen report for the owner |
| `send_gentle_reminder` | write · approval unless auto-send | Stage 1 polite reminder |
| `send_reminder` | **write · always approval** | Stage 2 firm reminder claiming interest |
| `send_legal_notice` | **destructive · approval + typed buyer name** | Stage 3 legal notice |

Every send tool re-checks the live ledger after approval and refuses if the invoice was paid meanwhile,
a stage would be skipped or repeated, the last reminder was under 7 days ago, or there's no email.

### 2. Streamlit dashboard (optional)

```bash
streamlit run app.py              # http://localhost:8501
```

The sample ledger loads automatically; "As of" 12 Dec 2026 matches the test data. The dashboard and
the agent share the same memory (`data/state.json`), outbox and audit log.

## Approval gates

| Action | Agent alone? |
|---|---|
| Read ledger, compute interest, plan, draft | Yes |
| Gentle reminder | Only if the owner turned on auto-send |
| Firm reminder with interest claim | No: owner approves |
| Legal notice | No: owner approves and types the buyer's name |
| ODR filing | Never: owner files the prepared pack |

## Limits of this prototype

- Sending is simulated: approved messages are saved as `.eml` files in `data/outbox/`. Real Gmail and
  WhatsApp sending are planned for Round 2.
- All data is synthetic: 12 invoices from 8 fictional buyers.
- The interest rules follow ss.15-16 of the MSMED Act, 2006 with the RBI bank rate at 6.25% (4 Dec 2026).
  Not legal advice; verify figures and legal grounds before acting.
