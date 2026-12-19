"""Interoperability: get facts from other systems instead of asking the owner for papers.

Pillar 04. Each adapter has one function with a stable shape. In this prototype every adapter reads
SYNTHETIC mock responses from data/mock_apis/ (VASOOLI_INTEROP_MODE=mock, the only mode built). A live
integration replaces the body of the function, not its callers.

| Adapter | Replaces | Real system it stands in for |
|---|---|---|
| verify_udyam | uploading the Udyam certificate | Udyam registration verification |
| acceptance_proof | photocopies of delivery challans | GST e-invoice (IRN) and e-way bill records |
| bank_credits / match_payments | typing payments in by hand | RBI Account Aggregator (consent-based bank data) |
| treds_suggestion | separate visit to a bank | TReDS invoice discounting platforms |
| case pack JSON (casepack.py) | filling the ODR form by hand | MSME ODR / Samadhaan portal |
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import consent
from .config import DATA_DIR

MOCK_DIR = Path(os.getenv("VASOOLI_MOCK_DIR") or (DATA_DIR / "mock_apis"))
MODE = os.getenv("VASOOLI_INTEROP_MODE", "mock")


def _mock(name: str) -> dict:
    p = MOCK_DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def verify_udyam(udyam: str) -> dict:
    rec = _mock("udyam.json").get(udyam.strip().upper())
    if not rec:
        return {"ok": False, "source": f"{MODE}:udyam", "error": "Udyam number not found. Interest claims stay off."}
    return {"ok": True, "source": f"{MODE}:udyam", **rec,
            "covered_by_msmed": rec["type"] in ("micro", "small") and rec["status"] == "active"}


def acceptance_proof(invoice_no: str) -> dict:
    """Delivery date from the e-way bill = evidence of acceptance for s.15, with the e-invoice IRN."""
    rec = _mock("gst_einvoice.json").get(str(invoice_no))
    if not rec:
        return {"ok": False, "source": f"{MODE}:gst", "invoice_no": invoice_no,
                "error": "No e-invoice found; ask the owner for the signed delivery challan instead."}
    return {"ok": True, "source": f"{MODE}:gst", "invoice_no": invoice_no, **rec}


def bank_credits() -> dict:
    """Credits from the owner's bank account. Needs the owner's bank_link consent (AA consent artefact)."""
    consent.require("bank_link")
    d = _mock("aa_statement.json")
    return {"ok": True, "source": f"{MODE}:account_aggregator", "account": d.get("account"),
            "credits": [t for t in d.get("transactions", []) if t["type"] == "CREDIT"]}


def match_payments(ledger) -> list[dict]:
    """Match bank credits to open invoices by reference/narration and amount. Suggestions only."""
    out = []
    credits = bank_credits()["credits"]
    open_rows = ledger[ledger["outstanding"] > 0]
    for c in credits:
        text = c["narration"].upper()
        best = None
        for r in open_rows.itertuples():
            inv = str(r.invoice_no)
            suffix = inv.split("/")[-1]
            name_hit = str(r.buyer_name).split()[0].upper() in text
            inv_hit = inv.upper() in text or f" {suffix}" in text
            if name_hit and (inv_hit or abs(c["amount"] - r.outstanding) < 1):
                best = {"invoice_no": inv, "buyer": r.buyer_name, "outstanding": r.outstanding,
                        "confidence": "high" if inv_hit else "medium"}
                break
        out.append({**c, "match": best})
    return out


def treds_suggestion(row) -> str | None:
    """Big buyers (CPSEs, PSUs, large companies) are on TReDS; the owner can get paid now by discounting there."""
    if str(row.get("buyer_type", "")).lower() in {"cpse", "state_psu", "large"}:
        return (f"{row['buyer_name']} is a {row['buyer_type']} buyer. You can upload this invoice on a TReDS "
                "platform (RXIL, M1xchange, Invoicemart) and get paid in days while the buyer pays the platform.")
    return None
