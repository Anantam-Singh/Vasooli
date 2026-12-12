# ₹ Vasooli

An agent that recovers delayed payments for Indian micro and small enterprises using the
MSMED Act, 2006, and asks the owner before every step that can't be undone.

**Problem:** about ₹8.1 lakh crore is stuck in delayed payments to MSMEs (Economic Survey 2025-26).
The law gives small suppliers a 45-day payment limit and compound interest at 3x the RBI bank
rate, but almost nobody enforces it.

**What it does**
1. Reads your receivables ledger (CSV/Excel export from Tally).
2. Works out each invoice's legal due date (s.15) and the statutory interest owed (s.16).
3. Drafts reminders that escalate: gentle → firm (with interest) → legal notice, in English or Hindi.
4. **Stops for your approval** before a money claim or legal notice goes out.
5. Prepares an ODR / Samadhaan case pack. Vasooli never files it; you do.
6. Logs every decision to an audit trail.

## Run it as a TrueForge agent (the hackathon prototype)

Vasooli's logic is exposed as an MCP server (`vasooli/mcp_server.py`, 8 tools). A TrueForge agent calls
those tools and **pauses for the owner** before `send_reminder` (write) and `send_legal_notice`
(destructive). There is no filing tool at all. Setup: [trueforge/SETUP.md](trueforge/SETUP.md).

```bash
.venv\Scripts\python -m vasooli.mcp_server      # http://127.0.0.1:8765/mcp
npx @truefoundry/trueforge@latest               # http://localhost:8790
```

| Tool | Kind | What it does |
|---|---|---|
| `scan_ledger` | read | Totals + every overdue invoice; structured error if the ledger is broken |
| `verify_interest` | read | Recompute s.16 interest with month/day breakdown |
| `plan_actions` | read | Next stage per invoice and the gate that applies |
| `draft_message` | read | EN/HI draft for a stage (LLM or fixed template) |
| `prepare_case_pack` | read | ODR / Samadhaan pack (MD + JSON), saved locally |
| `recovery_report` | read | One-screen report for the owner |
| `send_reminder` | **write, approval** | Stage 1-2; re-checks the ledger first |
| `send_legal_notice` | **destructive, approval** | Stage 3; also needs the owner to type the buyer name |

Memory between runs lives in `data/state.json`; every decision goes to `data/audit_log.jsonl`.
The rules the agent follows are in [skills/msmed-recovery/SKILL.md](skills/msmed-recovery/SKILL.md).

## Run the Streamlit dashboard

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q
streamlit run app.py
```

The sample ledger in `data/sample_ledger.csv` loads automatically. Set "As of" to 12 Dec 2026
to match the test data.

To use an LLM for drafting, copy `.env.example` to `.env` and point it at an OpenAI-compatible
endpoint (e.g. TrueFoundry AI Gateway). Without it, Vasooli uses built-in templates.

Sending is simulated: approved messages are saved as `.eml` files in `data/outbox/`.

## Approval gates

| Action | Alone? |
|---|---|
| Read ledger, compute interest, draft | Yes |
| Gentle reminder | Only if auto-send is on |
| Firm reminder with interest claim | Owner approves |
| Legal notice | Owner approves and types buyer's name |
| ODR filing | Never; owner files the prepared pack |

_Prototype. Not legal advice; verify figures and legal grounds before acting._
