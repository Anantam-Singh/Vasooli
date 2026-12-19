"""Approval decisions, sending (simulated or real SMTP), shared memory and the audit log."""

from __future__ import annotations

import hashlib
import json
import re
import smtplib
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path

from .config import DATA_DIR

OUTBOX = DATA_DIR / "outbox"
AUDIT_LOG = DATA_DIR / "audit_log.jsonl"
STATE_FILE = DATA_DIR / "state.json"   # memory shared by the agent and the dashboard


def load_state() -> dict:
    """Memory shared by the agent, the dashboard and the daily run.

    sent:     {invoice_no: {"stage": int, "at": iso}}         last reminder Vasooli sent
    payments: {invoice_no: [{"amount", "on", "ref", "at"}]}   payments the owner confirmed
    holds:    {invoice_no: {"until": date|None, "reason", "at"}}  promise to pay / dispute: no escalation
    filings:  {buyer: {"filed_on", "reference", "mediation_due", "at"}}  ODR cases the owner filed
    retry:    {"invoice:stage": {...}}   approved messages the mail server didn't take; retried with back-off
    """
    st = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    for k in ("sent", "payments", "holds", "filings", "retry"):
        st.setdefault(k, {})
    return st


def _save(st: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def record_sent(invoice_no: str, stage: int) -> None:
    st = load_state()
    st["sent"][str(invoice_no)] = {"stage": int(stage), "at": _now()}
    _save(st)


def record_payment(invoice_no: str, amount: float, on: str, ref: str = "") -> float:
    """Add a confirmed payment; returns the total recorded for the invoice."""
    st = load_state()
    st["payments"].setdefault(str(invoice_no), []).append(
        {"amount": round(float(amount), 2), "on": on, "ref": ref, "at": _now()})
    _save(st)
    return round(sum(p["amount"] for p in st["payments"][str(invoice_no)]), 2)


def paid_via_vasooli(invoice_no: str) -> float:
    return round(sum(p["amount"] for p in load_state()["payments"].get(str(invoice_no), [])), 2)


def set_hold(invoice_no: str, until: str | None, reason: str) -> None:
    st = load_state()
    st["holds"][str(invoice_no)] = {"until": until, "reason": reason, "at": _now()}
    _save(st)


def clear_hold(invoice_no: str) -> None:
    st = load_state()
    st["holds"].pop(str(invoice_no), None)
    _save(st)


def active_hold(invoice_no: str, as_of) -> dict | None:
    """The hold on an invoice if it still applies on as_of (a hold with no date lasts until cleared)."""
    h = load_state()["holds"].get(str(invoice_no))
    if not h:
        return None
    if h.get("until") and datetime.strptime(h["until"], "%Y-%m-%d").date() < as_of:
        return None
    return h


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def log_event(event: str, **fields) -> dict:
    """Append to the audit log. Each entry carries the previous entry's hash (tamper-evident chain)."""
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    prev = "0" * 64
    if AUDIT_LOG.exists():
        lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()
        if lines:
            prev = json.loads(lines[-1]).get("hash", prev)
    entry = {"ts": datetime.now().isoformat(timespec="seconds"), "event": event, **fields, "prev": prev}
    entry = json.loads(json.dumps(entry, ensure_ascii=False, default=str))
    entry["hash"] = _digest(entry)
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def verify_log() -> dict:
    """Re-walk the chain. Any edited, deleted or reordered line breaks it at that point."""
    if not AUDIT_LOG.exists():
        return {"ok": True, "entries": 0}
    prev = "0" * 64
    lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines, 1):
        e = json.loads(line)
        if e.get("prev") != prev or e.get("hash") != _digest(e):
            return {"ok": False, "entries": len(lines), "broken_at_line": i}
        prev = e["hash"]
    return {"ok": True, "entries": len(lines)}


def read_log(limit: int = 50) -> list[dict]:
    if not AUDIT_LOG.exists():
        return []
    lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(l) for l in reversed(lines)]


def _message(sender: str, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to or "unknown@buyer.example", subject
    msg.set_content(body)
    return msg


def send_simulated(sender: str, to: str, subject: str, body: str, invoice_no: str, stage: int) -> Path:
    """Write the approved message as an .eml file instead of sending it."""
    OUTBOX.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(invoice_no))
    path = OUTBOX / f"{datetime.now():%Y%m%d-%H%M%S}_{safe}_stage{stage}.eml"
    path.write_bytes(bytes(_message(sender, to, subject, body)))
    return path


def deliver(s, to: str, subject: str, body: str, invoice_no: str, stage: int) -> dict:
    """Send an approved message. Always keeps an .eml copy in the outbox.

    simulate (default): .eml only.
    smtp: real email. With VASOOLI_REDIRECT_TO set (demo mode) every message goes to that inbox, with
    the real buyer named in the subject. Without it, only allowlisted addresses receive mail.
    Raises PermissionError when a real send isn't allowed, so the caller can refuse and log it.
    """
    path = send_simulated(s.supplier_email, to, subject, body, invoice_no, stage)
    if s.send_mode != "smtp":
        return {"mode": "simulated", "outbox": path.name, "delivered_to": None}
    if not (s.smtp_user and s.smtp_password):
        raise PermissionError("SMTP mode is on but VASOOLI_SMTP_USER / VASOOLI_SMTP_PASSWORD are not set.")
    if s.redirect_to:
        rcpt, subj = s.redirect_to, f"[demo → {to}] {subject}"
    elif to.lower() in s.email_allowlist:
        rcpt, subj = to, subject
    else:
        raise PermissionError(f"{to} is not in VASOOLI_EMAIL_ALLOWLIST; real email not sent.")
    msg = _message(s.smtp_user, rcpt, subj, body)
    msg["Reply-To"] = s.supplier_email
    msg["X-Vasooli-Invoice"] = str(invoice_no)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
    return {"mode": "smtp", "outbox": path.name, "delivered_to": rcpt}


MEDIATION_DAYS = 90   # s.18(3A), MSMED (Amendment) Act 2026: mediation to finish within 90 days of reference


def record_filing(buyer: str, filed_on: str, reference: str = "") -> dict:
    """The owner filed on the MSME ODR portal. Track the 90-day mediation limit from that date."""
    from datetime import timedelta
    d = date.fromisoformat(filed_on)
    st = load_state()
    st["filings"][buyer] = {"filed_on": d.isoformat(), "reference": reference[:60],
                            "mediation_due": (d + timedelta(days=MEDIATION_DAYS)).isoformat(),
                            "at": datetime.now().isoformat(timespec="seconds")}
    _save(st)
    return st["filings"][buyer]


def filing_status(as_of: date) -> list[dict]:
    """Every filed case with days left in mediation; past the limit means ask the Council to move to arbitration."""
    out = []
    for buyer, f in load_state()["filings"].items():
        left = (date.fromisoformat(f["mediation_due"]) - as_of).days
        out.append({"buyer": buyer, **f, "days_left": left,
                    "next_step": "Mediation running; reply to the Council's notices." if left > 0 else
                    "90-day mediation limit (s.18(3A)) has passed: ask the MSEFC to take up arbitration."})
    return out


# ---------- delivery retries (mail server down) ----------
# An approved message that couldn't be delivered is never recorded as sent. It waits here and is tried again
# after 5 min, 30 min, 2 h and 12 h. Every retry re-runs the safety checks (paid since? on hold? consent?),
# so a stale approval never goes out. After the last attempt it is marked failed and the owner is told.
RETRY_BACKOFF_MIN = (5, 30, 120, 720)


def queue_retry(invoice_no: str, stage: int, subject: str, body: str, error: str, now: datetime | None = None) -> dict:
    from datetime import timedelta
    now = now or datetime.now()
    st = load_state()
    key = f"{invoice_no}:{int(stage)}"
    item = st["retry"].get(key) or {"invoice_no": invoice_no, "stage": int(stage), "subject": subject, "body": body,
                                    "attempts": 0, "queued_at": now.isoformat(timespec="seconds"), "status": "waiting"}
    item["attempts"] += 1
    item["last_error"] = error[:200]
    if item["attempts"] > len(RETRY_BACKOFF_MIN):
        item.update(status="failed", next_try=None)
    else:
        item["next_try"] = (now + timedelta(minutes=RETRY_BACKOFF_MIN[item["attempts"] - 1])).isoformat(timespec="seconds")
    st["retry"][key] = item
    _save(st)
    return item


def retry_items() -> list[dict]:
    return list(load_state()["retry"].values())


def drop_retry(invoice_no: str, stage: int) -> None:
    st = load_state()
    st["retry"].pop(f"{invoice_no}:{int(stage)}", None)
    _save(st)
