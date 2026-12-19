"""Build a ready-to-file case pack for one buyer (MSME ODR / Samadhaan)."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd

from . import interop
from .config import Settings
from .escalation import _inr


def build(buyer_rows: pd.DataFrame, s: Settings, as_of: date, history: list[dict]) -> tuple[str, str]:
    """Return (markdown, json) for the buyer's overdue invoices."""
    overdue = buyer_rows[buyer_rows["status"] == "overdue"]
    buyer = overdue["buyer_name"].iloc[0]
    principal = float(overdue["outstanding"].sum())
    interest = float(overdue["interest"].sum())

    lines = [
        f"# Delayed-payment case pack: {s.supplier_name} vs {buyer}",
        f"_Prepared by Vasooli on {as_of:%d %b %Y}. To be reviewed and filed by the owner on the MSME ODR portal._",
        "",
        "## Applicant",
        f"- Enterprise: {s.supplier_name} ({s.supplier_type.title()})",
        f"- Udyam registration: {s.supplier_udyam}",
        "",
        "## Respondent",
        f"- Buyer: {buyer}",
        f"- Buyer type: {overdue['buyer_type'].iloc[0]}",
        f"- Contact: {overdue['buyer_email'].iloc[0] or 'n/a'}",
        "",
        "## Claim",
        "| Invoice | Invoice date | Due date | Days late | Outstanding | Interest |",
        "|---|---|---|---|---|---|",
    ]
    for r in overdue.itertuples():
        lines.append(f"| {r.invoice_no} | {r.invoice_date:%d-%m-%Y} | {r.due_date:%d-%m-%Y} | {r.days_late} | "
                     f"{_inr(r.outstanding)} | {_inr(r.interest)} |")
    lines += [
        "",
        f"**Principal:** {_inr(principal)}  ",
        f"**Statutory interest (s.16, {s.statutory_rate_pct:.2f}% p.a., monthly rests):** {_inr(interest)}  ",
        f"**Total claimed:** {_inr(principal + interest)}",
        "",
        "## Communication history",
    ]
    if history:
        lines += [f"- {h['ts']}: {h['event']} — {h.get('stage_label', '')} ({h.get('invoice_no', '')})" for h in history]
    else:
        lines.append("- No reminders recorded in Vasooli yet.")
    proofs = [interop.acceptance_proof(str(r.invoice_no)) for r in overdue.itertuples()]
    found = [p for p in proofs if p["ok"]]
    if found:
        lines += ["", "## Proof of acceptance (from GST e-invoice / e-way bill records)",
                  *[f"- {p['invoice_no']}: IRN {p['irn']}, delivered {p['eway_bill_delivered_on']} ({p['source']})"
                    for p in found]]
    lines += [
        "",
        "## Documents to attach",
        "- Copies of the invoices above and delivery challans / proof of acceptance",
        "- Purchase orders or contract showing agreed credit period",
        "- Copies of reminders and the legal notice (see outbox)",
        "- Udyam registration certificate",
        "",
        "## After you file",
        "- Note the ODR reference number and tell Vasooli (dashboard or agent) so it can track the case.",
        "- Mediation of the reference has to finish within 90 days (s.18(3A), MSMED Amendment Act 2026). "
        "If it doesn't, ask the Facilitation Council to take up arbitration.",
        "- An award under s.19 needs the buyer to deposit 75% of the amount before any appeal.",
        "",
        "_This pack is a draft. Verify figures and legal grounds before filing._",
    ]
    payload = {
        "applicant": {"name": s.supplier_name, "udyam": s.supplier_udyam, "type": s.supplier_type},
        "respondent": {"name": buyer, "type": overdue["buyer_type"].iloc[0]},
        "as_of": as_of.isoformat(),
        "invoices": json.loads(overdue[["invoice_no", "invoice_date", "due_date", "days_late",
                                        "outstanding", "interest"]].to_json(orient="records", date_format="iso")),
        "principal": round(principal, 2),
        "interest": round(interest, 2),
        "total": round(principal + interest, 2),
    }
    return "\n".join(lines), json.dumps(payload, indent=2, ensure_ascii=False)
