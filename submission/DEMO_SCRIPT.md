# Demo video script (max 3 min)

The rules want **one live approval and the final report**. Show one failure path too, since that
scores on "Safety & failure design". Record with Win+Alt+R (Xbox Game Bar) or OBS at 1080p.

Before recording:
1. Make sure the MCP server and TrueForge are running (see `trueforge/SETUP.md`).
2. Reset demo state: `.venv\Scripts\python -m vasooli.reset_demo`
3. In TrueForge open **Agents → vasooli → Chat** (a fresh chat).

| Time | Screen | Say |
|---|---|---|
| 0:00-0:20 | Deck slides 1 → 2 | "₹8.1 lakh crore is stuck in late payments to India's MSMEs. The law says pay within 45 days or owe compound interest at three times the RBI bank rate, 18.75% today. Almost nobody claims it. Vasooli does, and never sends anything without the owner's OK." |
| 0:20-0:30 | `data/sample_ledger.csv` in Excel | "A synthetic Tally export: 12 invoices, 8 buyers." |
| 0:30-1:15 | TrueForge chat. Type: *Run today's recovery for Sharma Steel. Use as_of 2026-12-12. Then send the firm reminder to Utkal Power.* | As the steps appear: "It reads the ledger, re-checks every interest figure in parallel, plans the next stage for each invoice and drafts the messages: 7 overdue, ₹96,000 in statutory interest." |
| 1:15-1:45 | Agent stops: **Tool Approval Required for send_reminder** | "**This is the approval gate.** A money claim is going out in writing, so the agent stops and shows me the exact email." Read one line (the ₹12,81,023.88 total). Click **Approve once**. |
| 1:45-2:00 | The tool result `"sent": true`, then File Explorer: `data/outbox/` | "Sent (simulated as an email file) and written to the audit log." |
| 2:00-2:30 | **Failure path.** Type: *Send the legal notice for SSF/26-27/101. I confirm the buyer is Kalinga Infra.* Approve once. The tool refuses: *Typed name does not match.* | "A legal notice needs the buyer's full name typed by the owner. Wrong name, nothing goes out, and the refusal is logged." |
| 2:30-2:55 | The **recovery report** | "The final report: money at stake, what was sent, what's blocked and why, and what's waiting for me, biggest first. Two minutes to act." |
| 2:55-3:00 | Deck slide 4 | "Vasooli: the recovery clerk that never forgets, and never acts without asking." |

If the agent takes longer than expected, trim the Excel shot. Upload to YouTube (unlisted) or Google
Drive (anyone with the link), then put the link in `submission/team.json` and rebuild the deck.
