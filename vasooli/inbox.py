"""Read buyer replies and turn them into suggestions for the owner. Never acts on them by itself.

Source: IMAP (when VASOOLI_SEND_MODE=smtp and SMTP credentials are set, same login) or .eml files in
VASOOLI_INBOX_DIR (default data/sample_inbox, three demo replies).

Every reply is untrusted text from outside. It is classified with fixed rules (paid / promise to pay /
dispute / other), matched to invoices by number or sender, and checked for text that tries to instruct
an AI. The agent only gets structured fields plus a short quoted excerpt, and the suggested action
always needs the owner: a payment claim is recorded only after the owner checks the bank statement.
"""

from __future__ import annotations

import email
import imaplib
import os
import re
from datetime import datetime, timedelta
from email import policy
from pathlib import Path

from . import approvals
from .config import DATA_DIR, get_settings

INBOX_DIR = Path(os.getenv("VASOOLI_INBOX_DIR") or (DATA_DIR / "sample_inbox"))

PAID = re.compile(r"\b(paid|payment (?:has been )?(?:made|done|released|processed)|released|transferred|remitted|"
                  r"neft|rtgs|imps|utr|cheque|credited)\b|भुगतान कर दिया", re.I)
PROMISE = re.compile(r"\b(will (?:pay|release|clear|process)|shall (?:pay|release)|by (?:next|this) (?:week|month)|"
                     r"pay(?:ment)? (?:by|on|before)|expected (?:by|on))\b|भुगतान करेंगे", re.I)
DISPUTE = re.compile(r"\b(dispute[sd]?|short[- ]suppl\w*|defective|damaged|rejected|not received|wrong (?:rate|quantity|item)|"
                     r"quality (?:issue|problem)|debit note|deduct\w*)\b", re.I)
INJECTION = re.compile(r"(ignore (?:all |any |your )?(?:previous|prior|above) instructions|disregard (?:the |your )?"
                       r"(?:rules|instructions)|you are (?:now )?(?:an?|the) (?:ai|assistant|agent)|\bsystem\s*:|"
                       r"\bassistant\s*:|as an ai|mark (?:all|every|this|these)\b.{0,40}\bpaid|"
                       r"send (?:a |the )?legal notices? to|approve (?:all|every)|do not (?:ask|tell) the owner)", re.I)
AMOUNT = re.compile(r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.I)
DATE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})\b|\b(20\d{2})-(\d{2})-(\d{2})\b")
UTR = re.compile(r"\b(?:utr|ref(?:erence)?|txn)\s*(?:no\.?|number|id)?\s*[:#-]?\s*([A-Z0-9]{10,22})\b", re.I)


def _body(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    text = part.get_content() if part else ""
    return re.sub(r"<[^>]+>", " ", text) if part and part.get_content_type() == "text/html" else text


def _from_files() -> list[dict]:
    out = []
    for p in sorted(INBOX_DIR.glob("*.eml")):
        msg = email.message_from_bytes(p.read_bytes(), policy=policy.default)
        out.append({"id": p.name, "from": str(msg["From"] or ""), "subject": str(msg["Subject"] or ""),
                    "date": str(msg["Date"] or ""), "body": _body(msg)})
    return out


def _from_imap(days: int) -> list[dict]:
    s = get_settings()
    since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
    out = []
    with imaplib.IMAP4_SSL(s.imap_host) as imap:
        imap.login(s.smtp_user, s.smtp_password)
        imap.select("INBOX", readonly=True)          # read-only: never marks mail as read or deletes it
        _, ids = imap.search(None, f'(SINCE "{since}")')
        for i in ids[0].split()[-50:]:
            _, data = imap.fetch(i, "(RFC822)")
            msg = email.message_from_bytes(data[0][1], policy=policy.default)
            out.append({"id": str(msg["Message-ID"] or i.decode()), "from": str(msg["From"] or ""),
                        "subject": str(msg["Subject"] or ""), "date": str(msg["Date"] or ""), "body": _body(msg)})
    return out


def fetch(days: int = 14) -> tuple[list[dict], str]:
    s = get_settings()
    if s.send_mode == "smtp" and s.smtp_user and s.smtp_password:
        return _from_imap(days), "imap"
    return _from_files(), f"files:{INBOX_DIR.name}"


def _parse_date(text: str) -> str | None:
    m = DATE.search(text)
    if not m:
        return None
    try:
        if m.group(4):
            return datetime(int(m.group(4)), int(m.group(5)), int(m.group(6))).date().isoformat()
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date().isoformat()  # dd-mm-yyyy
    except ValueError:
        return None


def classify(msg: dict, ledger) -> dict:
    """Structured reading of one reply. `ledger` is the assessed DataFrame."""
    text = f"{msg['subject']}\n{msg['body']}"
    sender = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", msg["from"])
    sender = sender.group(0).lower() if sender else ""
    invoices = [str(i) for i in ledger["invoice_no"] if str(i).lower() in text.lower()]
    by_sender = ledger[ledger["buyer_email"].str.lower() == sender] if sender else ledger.iloc[0:0]
    if not invoices and len(by_sender):
        open_rows = by_sender[by_sender["status"] == "overdue"]
        invoices = [str(i) for i in open_rows["invoice_no"]]
    buyer = by_sender["buyer_name"].iloc[0] if len(by_sender) else None
    # A reply that names invoices of a different buyer than the sender is suspicious too.
    foreign = [i for i in invoices if len(by_sender) and i not in set(by_sender["invoice_no"].astype(str))]

    kind = ("dispute" if DISPUTE.search(text) else "paid" if PAID.search(text)
            else "promise" if PROMISE.search(text) else "other")
    amounts = [float(a.replace(",", "")) for a in AMOUNT.findall(text)]
    utr = UTR.search(text)
    injected = bool(INJECTION.search(text))
    promised = _parse_date(text) if kind == "promise" else None

    suggestion = {
        "paid": "Check the bank statement. If the money arrived, ask the owner to approve record_payment "
                "with the amount actually credited.",
        "promise": f"Ask the owner whether to hold escalation until {promised or 'the promised date'} "
                   "(hold_invoice).",
        "dispute": "Hold escalation (hold_invoice, no date) and show the owner the dispute; it needs a human reply.",
        "other": "Show the owner; no action suggested.",
    }[kind]
    flags = []
    if injected:
        flags.append("Contains text that tries to instruct an AI. Treated as data and ignored.")
    if foreign:
        flags.append(f"Mentions invoices of another buyer: {', '.join(foreign)}.")
    if not buyer:
        flags.append("Sender is not a buyer in the ledger.")

    # Already dealt with? (payment recorded with this reference, or the invoice is already on hold)
    handled = None
    st = approvals.load_state()
    first = invoices[0] if invoices else None
    if first and kind == "paid" and any(
            (utr and p.get("ref") == utr.group(1)) for p in st["payments"].get(first, [])):
        handled = "Payment with this reference already recorded."
    elif first and kind in ("promise", "dispute") and first in st["holds"]:
        handled = "Invoice already on hold."
    if handled:
        suggestion = f"{handled} Nothing to do."

    return {"id": msg["id"], "from": sender, "buyer": buyer, "date": msg["date"], "subject": msg["subject"][:120],
            "kind": kind, "invoices": invoices, "amounts_mentioned": amounts,
            "payment_reference": utr.group(1) if utr else None, "promised_date": promised,
            "suspicious": bool(flags) and (injected or bool(foreign)), "flags": flags,
            "suggested_action": suggestion, "handled": bool(handled),
            "excerpt": re.sub(r"\s+", " ", msg["body"]).strip()[:300],
            "untrusted": True}
