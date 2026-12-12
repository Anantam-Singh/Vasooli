"""Vasooli MCP server: exposes the recovery workflow as tools for a TrueForge agent.

Run:  python -m vasooli.mcp_server          (streamable HTTP on http://127.0.0.1:8765/mcp)
Then register it in TrueForge with trueforge/register.py (or Settings -> Connectors -> Add MCP Server).

Tool annotations drive TrueForge's Tool Approval: read-only tools run on their own; the three
send tools are writes (the legal notice is destructive), so the agent pauses for the owner
before them. `send_gentle_reminder` can be exempted when the owner turns on auto-send.
There is deliberately no tool that files on ODR/Samadhaan.
The send tools also re-check the ledger and refuse unsafe sends server-side, so a wrong
approval click or a stale plan can't push a bad message out.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from . import approvals, casepack
from .config import DATA_DIR, get_settings
from .escalation import COOLDOWN_DAYS, STAGE_LABEL, Stage, _inr, draft, gate_for, next_stage
from .interest import statutory_interest
from .ledger import assess, load_ledger

CASEPACK_DIR = DATA_DIR / "casepacks"
DEFAULT_LEDGER = DATA_DIR / "sample_ledger.csv"
SEND_TOOL = {1: "send_gentle_reminder", 2: "send_reminder", 3: "send_legal_notice", 4: "prepare_case_pack"}

mcp = FastMCP(
    "vasooli",
    instructions=(
        "Tools for recovering delayed payments owed to an Indian micro/small enterprise under the "
        "MSMED Act, 2006. Always start with scan_ledger, then plan_actions. Draft before sending. "
        "Never claim interest unless scan_ledger says the supplier is covered."
    ),
    host=os.getenv("VASOOLI_MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("VASOOLI_MCP_PORT", "8765")),
)

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True)


# ---------- helpers ----------

def _as_of(as_of: str | None) -> date:
    return datetime.strptime(as_of, "%Y-%m-%d").date() if as_of else date.today()


def _ledger_path(path: str | None) -> Path:
    p = Path(path) if path else DEFAULT_LEDGER
    return p if p.is_absolute() else (DATA_DIR.parent / p)


def _assessed(as_of: date, ledger_path: str | None = None):
    s = get_settings()
    df = assess(load_ledger(_ledger_path(ledger_path)), as_of, s.bank_rate_pct)
    # Memory: stages sent in earlier runs (agent or dashboard) override the ledger column.
    sent = approvals.load_state()["sent"]
    df["last_stage_sent"] = df.apply(
        lambda r: max(int(r.last_stage_sent), int(sent.get(str(r.invoice_no), {}).get("stage", 0))), axis=1)
    return df, s


def _row(df, invoice_no: str):
    m = df[df["invoice_no"].astype(str) == str(invoice_no)]
    if m.empty:
        raise ValueError(f"Invoice {invoice_no} not found in ledger.")
    return m.iloc[0]


def _days_since_last_send(invoice_no: str, as_of: date) -> tuple[int, int] | None:
    """(stage, days) of the last reminder on this invoice, or None if Vasooli never sent one."""
    last = approvals.load_state()["sent"].get(str(invoice_no))
    if not last:
        return None
    return int(last["stage"]), max((as_of - datetime.fromisoformat(last["at"]).date()).days, 0)


# ---------- read-only tools ----------

@mcp.tool(annotations=READ)
def scan_ledger(as_of: str | None = None, ledger_path: str | None = None) -> dict:
    """Read the receivables ledger and return totals plus every overdue invoice.

    as_of: YYYY-MM-DD (default today). ledger_path: CSV/XLSX path (default the sample ledger).
    Returns an error object (not an exception) if the ledger can't be read, listing what's missing.
    """
    d = _as_of(as_of)
    try:
        df, s = _assessed(d, ledger_path)
    except Exception as e:  # failure path the agent must handle
        approvals.log_event("ledger_error", error=str(e))
        return {"ok": False, "error": str(e),
                "hint": "Needs columns invoice_no, buyer_name, invoice_date, amount (Tally aliases accepted). "
                        "Ask the owner for a corrected export; do not guess amounts."}
    od = df[df["status"] == "overdue"]
    approvals.log_event("scan", as_of=d.isoformat(), invoices=len(df), overdue=len(od))
    return {
        "ok": True,
        "as_of": d.isoformat(),
        "supplier": {"name": s.supplier_name, "type": s.supplier_type, "udyam": s.supplier_udyam,
                     "covered_by_msmed_s15_s16": s.covered_by_msmed},
        "statutory_rate_pct": s.statutory_rate_pct,
        "totals": {
            "invoices": len(df), "overdue": len(od),
            "outstanding_overdue": round(float(od["outstanding"].sum()), 2),
            "interest_accrued": round(float(od["interest"].sum()), 2),
            "total_claim": round(float(od["total_claim"].sum()), 2),
        },
        "overdue": [
            {"invoice_no": r.invoice_no, "buyer": r.buyer_name, "buyer_type": r.buyer_type,
             "due_date": r.due_date.isoformat(), "days_late": int(r.days_late),
             "outstanding": r.outstanding, "interest": r.interest, "total_claim": r.total_claim,
             "last_stage_sent": int(r.last_stage_sent), "has_email": bool(r.buyer_email),
             "credit_period_capped_at_45": bool(r.credit_capped)}
            for r in od.sort_values("days_late", ascending=False).itertuples()
        ],
    }


@mcp.tool(annotations=READ)
def verify_interest(principal: float, due_date: str, as_of: str, bank_rate_pct: float | None = None) -> dict:
    """Recompute s.16 interest for one amount, with the month/day breakdown, to cross-check a figure."""
    rate = bank_rate_pct if bank_rate_pct is not None else get_settings().bank_rate_pct
    r = statutory_interest(principal, _as_of(due_date), _as_of(as_of), rate)
    return {"principal": r.principal, "days_late": r.days_late, "full_months": r.full_months,
            "extra_days": r.extra_days, "annual_rate_pct": r.annual_rate_pct,
            "interest": r.interest, "total_claim": r.total_claim,
            "method": "monthly compounding at rate/12 for full months, then simple interest actual/365 for leftover days"}


@mcp.tool(annotations=READ)
def plan_actions(as_of: str | None = None, ledger_path: str | None = None) -> dict:
    """For each overdue invoice, the next escalation stage, the tool to use and whether it needs approval.

    Never skips a stage and waits COOLDOWN_DAYS after a reminder before escalating again.
    Stage 4 (ODR pack) is prepare-only: the owner files it.
    """
    d = _as_of(as_of)
    df, s = _assessed(d, ledger_path)
    actions, skipped = [], []
    for r in df[df["status"] == "overdue"].itertuples():
        st = next_stage(int(r.days_late), int(r.last_stage_sent))
        if st == Stage.NONE:
            continue
        last = _days_since_last_send(r.invoice_no, d)
        if last and last[1] < COOLDOWN_DAYS:
            skipped.append({"invoice_no": r.invoice_no,
                            "reason": f"Stage {last[0]} sent {last[1]} day(s) ago; "
                                      f"waiting {COOLDOWN_DAYS} days before escalating."})
            continue
        if st >= Stage.FIRM and not s.covered_by_msmed:
            skipped.append({"invoice_no": r.invoice_no, "reason": "Supplier is not micro/small; no MSMED interest claim."})
            continue
        g = gate_for(st, s)
        actions.append({
            "invoice_no": r.invoice_no, "buyer": r.buyer_name, "days_late": int(r.days_late),
            "stage": int(st), "stage_label": STAGE_LABEL[st], "total_claim": r.total_claim,
            "needs_owner_approval": g.needs_approval, "needs_typed_buyer_name": g.needs_typed_confirm,
            "agent_may_execute": g.agent_may_execute, "why": g.reason,
            "tool": SEND_TOOL[int(st)], "channel_ok": bool(r.buyer_email),
        })
    return {"as_of": d.isoformat(), "actions": sorted(actions, key=lambda a: -a["stage"]), "skipped": skipped}


@mcp.tool(annotations=READ)
def draft_message(invoice_no: str, stage: int, lang: str = "en", as_of: str | None = None) -> dict:
    """Draft the reminder for one invoice at a stage (1 gentle, 2 firm, 3 legal notice). lang: en | hi.

    Drafting sends nothing. Uses the LLM gateway if configured, else a fixed legal template.
    """
    d = _as_of(as_of)
    df, s = _assessed(d)
    row = _row(df, invoice_no)
    subject, body, source = draft(row, Stage(stage), s, lang)
    approvals.log_event("draft", invoice_no=invoice_no, stage=stage, lang=lang, source=source)
    return {"invoice_no": invoice_no, "to": row["buyer_email"], "stage": stage,
            "subject": subject, "body": body, "source": source}


@mcp.tool(annotations=READ)
def prepare_case_pack(buyer: str, as_of: str | None = None) -> dict:
    """Prepare the MSME ODR / Samadhaan case pack (markdown + JSON) for one buyer.

    Saves a local draft only. Vasooli never files: the owner reviews and files under their own login.
    """
    d = _as_of(as_of)
    df, s = _assessed(d)
    rows = df[df["buyer_name"].str.lower() == buyer.lower()]
    if rows.empty or not (rows["status"] == "overdue").any():
        return {"ok": False, "error": f"No overdue invoices for '{buyer}'."}
    name = rows["buyer_name"].iloc[0]
    history = list(reversed([h for h in approvals.read_log(500) if h.get("buyer") == name]))  # oldest first
    md, js = casepack.build(rows, s, d, history)
    CASEPACK_DIR.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c.isalnum() else "_" for c in name)
    (CASEPACK_DIR / f"{stem}.md").write_text(md, encoding="utf-8")
    (CASEPACK_DIR / f"{stem}.json").write_text(js, encoding="utf-8")
    approvals.log_event("casepack_prepared", buyer=name)
    return {"ok": True, "files": [f"data/casepacks/{stem}.md", f"data/casepacks/{stem}.json"],
            "summary": json.loads(js), "next_step": "Owner reviews and files on the MSME ODR portal."}


@mcp.tool(annotations=READ)
def recovery_report(as_of: str | None = None) -> str:
    """One-screen report for the owner: money at stake, what was sent today, what awaits a decision."""
    d = _as_of(as_of)
    df, s = _assessed(d)
    od = df[df["status"] == "overdue"]
    today = [e for e in approvals.read_log(200) if e["ts"].startswith(date.today().isoformat())]
    sent = [e for e in today if e["event"] in ("sent", "approved_and_sent")]
    denied = [e for e in today if e["event"] == "refused"]
    plan = plan_actions(as_of)
    lines = [
        f"# Vasooli recovery report — {s.supplier_name}, {d:%d %b %Y}",
        f"**Overdue:** {len(od)} invoices · **Principal:** {_inr(od['outstanding'].sum())} · "
        f"**Interest (s.16 @ {s.statutory_rate_pct:.2f}%):** {_inr(od['interest'].sum())} · "
        f"**Total claim:** {_inr(od['total_claim'].sum())}",
        "", "## Sent today",
        *([f"- {e['invoice_no']} → {e['buyer']}: {e['stage_label']}" for e in sent] or ["- Nothing sent."]),
        "", "## Needs your decision",
        *([f"- {a['invoice_no']} ({a['buyer']}, {a['days_late']} days late, {_inr(a['total_claim'])}): "
           f"{a['stage_label']}" for a in plan["actions"]] or ["- Nothing pending."]),
    ]
    if plan["skipped"]:
        lines += ["", "## Waiting / not eligible", *[f"- {x['invoice_no']}: {x['reason']}" for x in plan["skipped"]]]
    if denied:
        lines += ["", "## Blocked by safety checks", *[f"- {e['invoice_no']}: {e['reason']}" for e in denied]]
    top = od.groupby("buyer_name")["total_claim"].sum().sort_values(ascending=False).head(3)
    lines += ["", "## Biggest exposures", *[f"- {b}: {_inr(v)}" for b, v in top.items()]]
    lines += ["", "_Audit trail: data/audit_log.jsonl · Outbox: data/outbox/ · Not legal advice._"]
    return "\n".join(lines)


# ---------- gated tools (TrueForge pauses before these) ----------

def _send(invoice_no: str, stage: int, subject: str, body: str, as_of: str | None) -> dict:
    d = _as_of(as_of)
    df, s = _assessed(d)
    row = _row(df, invoice_no)

    def refuse(reason: str) -> dict:
        approvals.log_event("refused", invoice_no=invoice_no, stage=stage, reason=reason, buyer=row["buyer_name"])
        return {"ok": False, "sent": False, "reason": reason}

    # Re-check live state: the plan may be stale by the time the owner approves.
    if row["outstanding"] <= 0:
        return refuse("Invoice is now fully paid. Nothing sent.")
    if stage > int(row["last_stage_sent"]) + 1:
        return refuse(f"Would skip a stage (last sent: stage {int(row['last_stage_sent'])}).")
    if stage <= int(row["last_stage_sent"]):
        return refuse(f"Stage {stage} was already sent for this invoice.")
    last = _days_since_last_send(invoice_no, d)
    if last and last[1] < COOLDOWN_DAYS:
        return refuse(f"Last reminder went {last[1]} day(s) ago; wait {COOLDOWN_DAYS} days before escalating.")
    if stage >= Stage.FIRM and not s.covered_by_msmed:
        return refuse("Supplier is not micro/small; MSMED interest claim not available.")
    if not row["buyer_email"]:
        return refuse("No buyer email on file. Ask the owner for a contact or send by post/WhatsApp manually.")

    path = approvals.send_simulated(s.supplier_email, row["buyer_email"], subject, body, invoice_no, stage)
    approvals.record_sent(invoice_no, stage)
    approvals.log_event("sent", invoice_no=invoice_no, buyer=row["buyer_name"], stage=stage,
                        stage_label=STAGE_LABEL[Stage(stage)], outbox=path.name, via="trueforge_agent")
    return {"ok": True, "sent": True, "to": row["buyer_email"], "outbox_file": f"data/outbox/{path.name}"}


@mcp.tool(annotations=WRITE)
def send_gentle_reminder(invoice_no: str, subject: str, body: str, as_of: str | None = None) -> dict:
    """Send the stage-1 polite reminder (no interest claim).

    Pauses for owner approval unless the owner turned on auto-send for gentle reminders.
    Re-checks the ledger first. Sending is simulated (.eml in data/outbox).
    """
    return _send(invoice_no, 1, subject, body, as_of)


@mcp.tool(annotations=WRITE)
def send_reminder(invoice_no: str, subject: str, body: str, as_of: str | None = None) -> dict:
    """Send the stage-2 firm reminder that claims MSMED s.16 interest in writing.

    Always requires owner approval in TrueForge. Re-checks the ledger first and refuses if the invoice
    is now paid, a stage would be skipped, the last reminder was under 7 days ago, or there's no email.
    Sending is simulated (.eml in data/outbox).
    """
    return _send(invoice_no, 2, subject, body, as_of)


@mcp.tool(annotations=DESTRUCTIVE)
def send_legal_notice(invoice_no: str, subject: str, body: str, confirm_buyer_name: str,
                      as_of: str | None = None) -> dict:
    """Send the stage-3 legal notice. Can end the business relationship.

    Requires owner approval in TrueForge AND confirm_buyer_name typed by the owner exactly as in the ledger.
    The agent must ask the owner for this name; it must not fill it in itself.
    """
    df, _ = _assessed(_as_of(as_of))
    buyer = _row(df, invoice_no)["buyer_name"]
    if confirm_buyer_name.strip().lower() != str(buyer).strip().lower():
        approvals.log_event("refused", invoice_no=invoice_no, stage=3, buyer=buyer,
                            reason="Typed buyer name did not match.")
        return {"ok": False, "sent": False, "reason": "Typed name does not match the ledger buyer. Not sent."}
    return _send(invoice_no, 3, subject, body, as_of)


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
