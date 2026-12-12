# Demo video script (max 3 min)

The rules want **one live approval and the final report**. Show one failure path too, since that
scores on "Safety & failure design". Record with Win+Alt+R (Xbox Game Bar) or OBS at 1080p.

Before recording: reset demo state (delete `data/state.json`, `data/audit_log.jsonl`, `data/outbox/`),
start the MCP server and TrueForge, and open a fresh chat with the **vasooli** agent.

| Time | Screen | Say |
|---|---|---|
| 0:00-0:20 | Slide 1 → slide 2 | "₹8.1 lakh crore is stuck in late payments to MSMEs. The law says pay in 45 days or owe 18.75% compound interest. Nobody claims it. Vasooli does, and never sends anything without the owner's OK." |
| 0:20-0:35 | `data/sample_ledger.csv` in Excel | "This is a synthetic Tally export: 12 invoices." |
| 0:35-1:10 | TrueForge chat. Type: *"Run today's recovery. as_of 2026-12-12."* | Point at the tool calls: scan_ledger, plan_actions, draft_message. "It found 7 overdue invoices, ₹96,000 in statutory interest, and picked the next stage for each." |
| 1:10-1:45 | Type: *"Send the firm reminder to Utkal Power."* Agent pauses on **send_reminder** | "**This is the approval gate.** A money claim is going in writing, so TrueForge stops and shows me the exact email." Read one line of the draft. Click **Allow**. |
| 1:45-2:05 | Explorer: `data/outbox/*.eml` and `data/audit_log.jsonl` | "Sent (simulated) and logged, with who approved it." |
| 2:05-2:30 | **Failure path.** Type: *"Send the legal notice for SSF/26-27/101. I confirm the buyer is Kalinga Infra."* Allow. Tool refuses: *"Typed name does not match."* | "The legal notice needs the exact buyer name typed by the owner. Wrong name, nothing goes out, and the refusal is logged." (Or edit the ledger to mark Utkal paid, then retry: "paid since, refused".) |
| 2:30-2:55 | Agent ends with **recovery_report** | "The final report: money at stake, what was sent, what's waiting for me, biggest first, blocked items with reasons. Two minutes to act." |
| 2:55-3:00 | Slide 4 | "Vasooli: the recovery clerk that never forgets, and never acts without asking." |

Upload to YouTube (unlisted) or Google Drive (anyone with link), then put the link in
`submission/team.json` and rebuild the deck.
