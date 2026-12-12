"""Fill the official Agent Card (AI & Automation) PDF by overlaying text into each box.

Usage: python build_agent_card.py <template.pdf> <out.pdf> [team.json]
"""

import json
import sys

import pymupdf

TEAM = {"team_name": "[TEAM NAME]", "college": "BIT Mesra",
        "members": [{"name": "Prakhar"}]}

# Content areas (PDF points, x0, y0, x1, y1): from each box's dotted hint line to its bottom edge.
LX, RX = (47, 284), (304, 541)


def _l(y0, y1):
    return (LX[0], y0, LX[1], y1)


def _r(y0, y1):
    return (RX[0], y0, RX[1], y1)


FIELDS = {
    "team":    (47, 188, 178, 209),
    "college": (196, 188, 327, 209),
    "members": (346, 195, 541, 210),
    "01": _l(251.5, 264), "02": _r(251.5, 264),
    "03": _l(306, 319), "04": _r(306, 319),
    "05": _l(360, 399), "06": _r(360, 399),
    "07": (47, 442, 541, 491),
    "08": _l(534, 567), "09": _r(534, 567),
    "10": _l(610, 637), "11": _r(610, 637),
    "12": (47, 679, 541, 729),
    "13": _l(771, 782.5), "14": _r(771, 782.5),
}

TEXT = {
    "01": "<b>Vasooli</b> · 05 Multi-Agent Workflow (receivables recovery)",
    "02": "Recovers late payments owed to micro/small suppliers under the MSMED Act.",
    "03": "Daily 9 am schedule, or the owner uploads a new Tally export.",
    "04": "2-4 min · ~15-25 tool steps for 12 invoices (excl. approval wait).",
    "05": "Free-tier OpenAI-compatible model (Gemini Flash / Llama 3.3 on Groq) via TrueFoundry AI Gateway: "
          "cheap, fast, budgets + traces. Indic model for Hindi. <b>Figures never come from the model</b>, "
          "so a small model is enough.",
    "06": "<b>vasooli MCP</b> (custom, 8 tools: scan, verify_interest, plan, draft, case pack, report, "
          "send_reminder, send_legal_notice) · <b>Gmail MCP</b> (send) · <b>Sheets MCP</b> (ledger) · "
          "Skill <b>msmed-recovery</b> (ss.15-18 + formula) · Daytona sandbox",
    "07": "<b>Tool Approval</b>: pauses before send_reminder (write) and send_legal_notice (destructive); without it a "
          "money claim or notice goes out unchecked. "
          "<b>Sub-agents</b>: ledger / interest auditor / comms / case-pack; without them one context mixes "
          "500 invoices, law and tone. "
          "<b>Memory</b>: stage sent per invoice, promises, language; without it the agent re-sends or skips stages. "
          "<b>Context engineering</b>: Large Tool Results + Code Mode summarise a 5,000-row ledger, deferred "
          "Gmail/Sheets tools; without it figures get lost. "
          "<b>MCP + Skills</b>: no other way to read the ledger or send. "
          "<b>Sandbox</b>: re-runs the s.16 formula and holds any invoice off by more than ₹1; without it an "
          "LLM-typed number could reach a legal claim.",
    "08": "1) Firm reminder + interest claim: pauses before send_reminder; owner sees draft, Allow/Deny. "
          "2) Legal notice: pauses before send_legal_notice; owner allows <b>and types the buyer name</b>. "
          "3) Gentle reminder: pauses unless auto-send is on. "
          "4) ODR filing: never; no tool exists, owner files.",
    "09": "<b>Ledger agent</b> → overdue list + coverage. <b>Interest auditor</b> → sandbox-verified figures. "
          "<b>Comms agent</b> → EN/HI drafts. <b>Case-pack agent</b> → ODR pack for buyers 45+ days late. "
          "Orchestrator gathers approvals, writes the report.",
    "10": "Stage last sent + date per invoice, buyer promises (\"paying on 20th\"), language, holds. "
          "Next run escalates exactly one stage, waits out promises, drafts in the right language.",
    "11": "Money at stake (principal, interest, total) · what was sent · decisions waiting, biggest first · "
          "blocked/held items with reason · top 3 exposures · audit log + outbox links.",
    "12": "<b>1) Messy ledger</b> (missing/renamed columns): scan_ledger returns ok=false naming fields; agent stops, "
          "guesses nothing; owner is asked in chat, ledger_error logged. "
          "<b>2) Stale plan</b> (buyer paid before approval): send tool re-reads the ledger and refuses; shown under "
          "\"Blocked by safety checks\" in the report. "
          "<b>3) Wrong figure / model down</b>: sandbox mismatch → invoice held and listed; LLM down → fixed legal "
          "template, draft labelled with its source.",
    "13": "Synthetic only: 12 invoices, 7 fictional buyers. No real data.",
    "14": "TrueForge (local) chat UI · Python MCP over HTTP · Streamlit",
}

CSS = "* {font-family: sans-serif; font-size: 7px; line-height: 1.15; color: #1C2238;} b {color: #30436B;}"


def main():
    src, out = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        TEAM.update(json.load(open(sys.argv[3], encoding="utf-8")))
    TEXT["team"] = TEAM["team_name"]
    TEXT["college"] = TEAM["college"]
    TEXT["members"] = ", ".join(m["name"] for m in TEAM["members"])
    doc = pymupdf.open(src)
    page = doc[0]
    for key, rect in FIELDS.items():
        css = CSS.replace("7px", "8.5px") if key in ("team", "college", "members") else CSS
        spare, scale = page.insert_htmlbox(pymupdf.Rect(*rect), TEXT[key], css=css, scale_low=0.72)
        if spare < 0:
            print(f"OVERFLOW {key}")
        elif scale < 1:
            print(f"{key}: scaled to {scale:.2f}")
    doc.save(out, garbage=3, deflate=True)
    print("saved", out)


if __name__ == "__main__":
    main()
