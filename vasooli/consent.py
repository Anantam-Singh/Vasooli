"""Privacy & Consent: what Vasooli collects, why, who sees it, and the owner's consent to each use.

Pillar 01 (compulsory). Built to the shape of India's Digital Personal Data Protection Act, 2023:
purpose-specific consent, withdrawal as easy as giving it, data minimisation and erasure on request.
This is a prototype design, not legal advice.

Consent is per purpose, recorded with time and channel, and checked at the point of use:
- process_ledger  : read the ledger and compute dues. Without it Vasooli does nothing.
- ai_drafting     : send *redacted* invoice facts to a language model. Without it: fixed templates.
- send_reminders  : send messages to buyers on the owner's behalf. Without it: drafts only.
- read_replies    : read buyer replies from the inbox / SMS.
- bank_link       : fetch bank statements through an Account Aggregator to confirm payments.

Buyers (the people being chased) are third parties. Vasooli contacts them only by email (business
contact on the invoice) unless the buyer opted in to SMS/WhatsApp; opt-ins are recorded the same way,
and a buyer's STOP reply withdraws it at once.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime

from .config import DATA_DIR

CONSENT_FILE = DATA_DIR / "consent.json"

PURPOSES = {
    "process_ledger": "Read your ledger and work out who owes what, with interest under the MSMED Act.",
    "ai_drafting": "Send invoice facts, with names, phone numbers and emails removed, to an AI model to word reminders.",
    "send_reminders": "Send reminders to your buyers in your name, only after your approval for firm ones.",
    "read_replies": "Read your buyers' replies so Vasooli can suggest the next step.",
    "bank_link": "Check your bank statement through an RBI Account Aggregator to confirm payments.",
}
PURPOSES_HI = {
    "process_ledger": "आपका बही-खाता पढ़कर बकाया और MSMED ब्याज निकालना।",
    "ai_drafting": "नाम, फ़ोन, ईमेल हटाकर बिल की जानकारी AI को देना ताकि संदेश लिखा जा सके।",
    "send_reminders": "आपके नाम से खरीदारों को याद दिलाना; सख़्त संदेश आपकी मंज़ूरी के बाद ही।",
    "read_replies": "खरीदारों के जवाब पढ़कर अगला कदम सुझाना।",
    "bank_link": "Account Aggregator से बैंक स्टेटमेंट देखकर भुगतान की पुष्टि करना।",
}

# Data inventory: every field Vasooli keeps, why, who can see it, how long it is kept.
DATA_INVENTORY = [
    {"field": "invoice_no, invoice_date, amount, amount_paid", "why": "Work out what is owed and since when",
     "who_sees": "owner, sahayak (assisted mode), MSEFC officer (only in a filed case pack)", "kept": "until erased; 8 years suggested for tax records"},
    {"field": "acceptance_date, agreed_credit_days", "why": "Legal due date under s.15 (45-day cap)",
     "who_sees": "owner, sahayak, officer (case pack)", "kept": "as above"},
    {"field": "buyer_name", "why": "Address the reminder; match replies", "who_sees": "owner, sahayak, officer (case pack)",
     "kept": "as above; never sent to the AI model"},
    {"field": "buyer_email / buyer_phone", "why": "Deliver reminders on a channel the buyer uses",
     "who_sees": "owner only (masked for the sahayak)", "kept": "as above; never sent to the AI model"},
    {"field": "supplier Udyam number", "why": "Prove MSMED coverage before claiming interest",
     "who_sees": "owner, officer (case pack)", "kept": "as above"},
    {"field": "messages sent, approvals, payments, holds", "why": "Audit trail and evidence for an ODR case",
     "who_sees": "owner, officer (case pack)", "kept": "tamper-evident log; erased with the rest on request"},
    {"field": "ledger notes", "why": "Owner's own remarks", "who_sees": "owner only",
     "kept": "never shown to the AI model or in case packs"},
]

ROLES = {
    "owner": "Sees and approves everything.",
    "sahayak": "Helper at a CSC or the owner's accountant (assisted mode): sees dues and drafts, buyer phone and "
               "email masked; can prepare but never approve. Approval comes from the owner's own phone (SMS code).",
    "officer": "MSEFC / ODR officer: sees only a case pack the owner chose to file.",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _load() -> dict:
    if CONSENT_FILE.exists():
        return json.loads(CONSENT_FILE.read_text(encoding="utf-8"))
    return {"owner": {}, "buyers": {}, "history": []}


def _save(c: dict) -> None:
    CONSENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONSENT_FILE.write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8")


def grant(purpose: str, channel: str = "dashboard", by: str = "owner") -> None:
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown purpose {purpose}")
    c = _load()
    c["owner"][purpose] = {"granted": True, "at": _now(), "channel": channel, "by": by}
    c["history"].append({"at": _now(), "action": "grant", "purpose": purpose, "channel": channel, "by": by})
    _save(c)


def withdraw(purpose: str, channel: str = "dashboard", by: str = "owner") -> None:
    c = _load()
    c["owner"][purpose] = {"granted": False, "at": _now(), "channel": channel, "by": by}
    c["history"].append({"at": _now(), "action": "withdraw", "purpose": purpose, "channel": channel, "by": by})
    _save(c)


def has(purpose: str) -> bool:
    return bool(_load()["owner"].get(purpose, {}).get("granted"))


def status() -> dict:
    c = _load()
    return {p: c["owner"].get(p, {"granted": False}) for p in PURPOSES}


def history() -> list[dict]:
    return _load()["history"]


def buyer_opt_in(phone: str, channel: str, opted_in: bool, source: str) -> None:
    """Record a buyer's SMS/WhatsApp opt-in or STOP. `source` says how we know (e.g. 'buyer SMS: START')."""
    c = _load()
    c["buyers"].setdefault(phone, {})[channel] = {"opted_in": opted_in, "at": _now(), "source": source}
    c["history"].append({"at": _now(), "action": "buyer_opt_in" if opted_in else "buyer_stop",
                         "buyer": phone[-4:].rjust(len(phone), "*"), "channel": channel, "source": source})
    _save(c)


def buyer_allows(phone: str, channel: str) -> bool:
    return bool(_load()["buyers"].get(phone, {}).get(channel, {}).get("opted_in"))


class ConsentMissing(PermissionError):
    def __init__(self, purpose: str):
        super().__init__(f"No consent for '{purpose}': {PURPOSES.get(purpose, purpose)} "
                         "The owner can turn it on in Consent & Privacy, or by SMS: HAAN <purpose>.")
        self.purpose = purpose


def require(purpose: str) -> None:
    if not has(purpose):
        raise ConsentMissing(purpose)


def erase_all() -> dict:
    """Right to erasure: delete everything Vasooli wrote, keep only a receipt that erasure happened."""
    removed = []
    for name in ("state.json", "audit_log.jsonl", "sms_queue.jsonl", "sms_log.jsonl"):
        p = DATA_DIR / name
        if p.exists():
            p.unlink()
            removed.append(name)
    for name in ("outbox", "casepacks", "reports", "sms_outbox"):
        p = DATA_DIR / name
        if p.exists():
            shutil.rmtree(p)
            removed.append(name + "/")
    receipt = {"erased_at": _now(), "removed": removed,
               "note": "Your ledger file is yours and was not touched. Consent reset to off."}
    _save({"owner": {}, "buyers": {}, "history": [{"at": _now(), "action": "erase_all", "removed": removed}]})
    return receipt
