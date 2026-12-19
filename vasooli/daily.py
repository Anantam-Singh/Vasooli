"""Daily run: re-check the ledger, advance what is safe, queue the rest for the owner.

    python -m vasooli.daily [--as-of YYYY-MM-DD] [--ledger PATH]

Schedule it once a day (Windows Task Scheduler / cron; see trueforge/SETUP.md). Each run:
1. scans the ledger and the inbox (replies are only classified, never acted on);
2. sends stage-1 gentle reminders by itself ONLY if the owner turned on VASOOLI_AUTO_SEND_GENTLE,
   through the same guarded send path as the agent (paid / hold / cooldown / stage checks);
3. never sends a firm reminder or legal notice: those go into the report under "Needs your decision"
   for the owner to approve in TrueForge or the dashboard;
4. writes data/reports/<date>.md and logs a "daily_run" event.
"""

from __future__ import annotations

import argparse
from datetime import date

from . import approvals
from . import mcp_server as m
from .config import DATA_DIR, get_settings


def run(as_of: str | None = None, ledger: str | None = None) -> dict:
    s = get_settings()
    d = as_of or date.today().isoformat()
    scan = m.scan_ledger(d, ledger)
    if not scan["ok"]:
        approvals.log_event("daily_run", as_of=d, ok=False, error=scan["error"])
        return {"ok": False, "error": scan["error"]}

    retried = m.retry_deliveries(d)          # messages the mail server didn't take earlier
    inbox = m.check_inbox(d)
    auto_sent = []
    if s.auto_send_gentle:
        for a in m.plan_actions(d, ledger)["actions"]:
            if a["stage"] == 1 and a["channel_ok"]:
                dr = m.draft_message(a["invoice_no"], 1, "en", d)
                r = m.send_gentle_reminder(a["invoice_no"], dr["subject"], dr["body"], d)
                if r.get("sent"):
                    auto_sent.append(a["invoice_no"])

    report = m.recovery_report(d)
    if inbox.get("ok") and inbox["replies"]:
        report += "\n\n## Buyer replies (untrusted; your call)\n" + "\n".join(
            f"- {r['buyer'] or r['from']}: **{r['kind']}** {', '.join(r['invoices'])}"
            f"{' ⚠ ' + ' '.join(r['flags']) if r['flags'] else ''} → {r['suggested_action']}"
            for r in inbox["replies"])
    if retried["still_waiting"] or retried["failed"]:
        report += "\n\n## Approved but not yet delivered (mail server problem)\n" + "\n".join(
            f"- {i['invoice_no']} stage {i['stage']}: "
            + (f"retry {i['attempts']} at {i['next_try']}" if i["status"] == "waiting"
               else f"GAVE UP after {i['attempts']} attempts; send it another way")
            for i in retried["still_waiting"] + retried["failed"])
    cases = approvals.filing_status(date.fromisoformat(d))
    if cases:
        report += "\n\n## Cases you filed on the ODR portal\n" + "\n".join(
            f"- {c['buyer']} (ref {c['reference'] or '-'}, filed {c['filed_on']}): "
            f"{c['days_left']} days left in mediation. {c['next_step']}" for c in cases)
    out = DATA_DIR / "reports" / f"{d}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    approvals.log_event("daily_run", as_of=d, ok=True, auto_sent=auto_sent, report=out.name)
    return {"ok": True, "report": str(out), "auto_sent": auto_sent}


def main() -> None:
    ap = argparse.ArgumentParser(description="Vasooli daily recovery run")
    ap.add_argument("--as-of")
    ap.add_argument("--ledger")
    a = ap.parse_args()
    r = run(a.as_of, a.ledger)
    print(r if not r.get("ok") else f"Report: {r['report']} · auto-sent: {r['auto_sent'] or 'none'}")


if __name__ == "__main__":
    main()
