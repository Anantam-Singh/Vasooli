"""Load a receivables ledger (CSV/XLSX), normalise it and compute overdue status."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import IO

import pandas as pd

from .interest import due_date, statutory_interest

REQUIRED = ["invoice_no", "buyer_name", "invoice_date", "amount"]

# Common header spellings from Tally / Excel exports → our names.
ALIASES = {
    "invoice no": "invoice_no", "invoice number": "invoice_no", "bill no": "invoice_no", "voucher no": "invoice_no",
    "party": "buyer_name", "party name": "buyer_name", "customer": "buyer_name", "buyer": "buyer_name",
    "date": "invoice_date", "bill date": "invoice_date", "invoice date": "invoice_date",
    "acceptance date": "acceptance_date", "delivery date": "acceptance_date",
    "credit days": "agreed_credit_days", "credit period": "agreed_credit_days",
    "amount": "amount", "invoice amount": "amount", "bill amount": "amount",
    "received": "amount_paid", "amount received": "amount_paid", "paid": "amount_paid",
    "email": "buyer_email", "buyer email": "buyer_email",
    "phone": "buyer_phone", "mobile": "buyer_phone",
    "buyer type": "buyer_type", "stage": "last_stage_sent",
    "narration": "notes", "remarks": "notes", "note": "notes",
}


def _normalise_headers(df: pd.DataFrame) -> pd.DataFrame:
    rename = {}
    for col in df.columns:
        key = str(col).strip().lower().replace("_", " ")
        rename[col] = ALIASES.get(key, str(col).strip().lower().replace(" ", "_"))
    return df.rename(columns=rename)


def load_ledger(source: str | Path | IO) -> pd.DataFrame:
    name = getattr(source, "name", str(source)).lower()
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(source)
    else:
        df = pd.read_csv(source)
    df = _normalise_headers(df)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Ledger is missing columns: {', '.join(missing)}")

    df["invoice_date"] = pd.to_datetime(df["invoice_date"], dayfirst=True).dt.date
    if "acceptance_date" in df.columns:
        df["acceptance_date"] = pd.to_datetime(df["acceptance_date"], dayfirst=True).dt.date
        df["acceptance_date"] = df["acceptance_date"].where(df["acceptance_date"].notna(), df["invoice_date"])
    else:
        df["acceptance_date"] = df["invoice_date"]

    defaults = {
        "agreed_credit_days": None, "amount_paid": 0.0, "buyer_email": "", "buyer_phone": "",
        "buyer_type": "private", "last_stage_sent": 0, "notes": "",
    }
    for col, val in defaults.items():
        if col not in df.columns:
            df[col] = val
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    df["amount_paid"] = pd.to_numeric(df["amount_paid"], errors="coerce").fillna(0.0)
    df["last_stage_sent"] = pd.to_numeric(df["last_stage_sent"], errors="coerce").fillna(0).astype(int)
    df["buyer_email"] = df["buyer_email"].fillna("")
    df["buyer_phone"] = df["buyer_phone"].fillna("").astype(str)
    # Free text from the owner's books. Data only: never read as instructions by the agent.
    df["notes"] = df["notes"].fillna("").astype(str)
    return df


def assess(df: pd.DataFrame, as_of: date, bank_rate_pct: float, schedule=None) -> pd.DataFrame:
    """Add due_date, outstanding, days_late, interest, total_claim columns."""
    rows = []
    for r in df.itertuples(index=False):
        credit = r.agreed_credit_days
        credit = None if credit is None or pd.isna(credit) else int(credit)
        due = due_date(r.acceptance_date, credit)
        outstanding = round(max(float(r.amount) - float(r.amount_paid), 0.0), 2)
        res = statutory_interest(outstanding, due, as_of, bank_rate_pct, schedule)
        rows.append({
            "due_date": due,
            "credit_capped": credit is not None and credit > 45,
            "outstanding": outstanding,
            "days_late": res.days_late,
            "interest": res.interest,
            "total_claim": res.total_claim,
        })
    out = pd.concat([df.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    out["status"] = out.apply(
        lambda x: "paid" if x.outstanding == 0 else ("overdue" if x.days_late > 0 else "not due"), axis=1
    )
    return out
