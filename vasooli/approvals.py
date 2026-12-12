"""Approval decisions, simulated outbox and the audit log."""

from __future__ import annotations

import json
import re
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from .config import DATA_DIR

OUTBOX = DATA_DIR / "outbox"
AUDIT_LOG = DATA_DIR / "audit_log.jsonl"
STATE_FILE = DATA_DIR / "state.json"   # memory shared by the agent and the dashboard


def load_state() -> dict:
    """What was sent per invoice: {"sent": {invoice_no: {"stage": int, "at": iso-datetime}}}."""
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"sent": {}}


def record_sent(invoice_no: str, stage: int) -> None:
    st = load_state()
    st.setdefault("sent", {})[str(invoice_no)] = {"stage": int(stage),
                                                 "at": datetime.now().isoformat(timespec="seconds")}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")


def log_event(event: str, **fields) -> dict:
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": datetime.now().isoformat(timespec="seconds"), "event": event, **fields}
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return entry


def read_log(limit: int = 50) -> list[dict]:
    if not AUDIT_LOG.exists():
        return []
    lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(l) for l in reversed(lines)]


def send_simulated(sender: str, to: str, subject: str, body: str, invoice_no: str, stage: int) -> Path:
    """Write the approved message as an .eml file instead of sending it."""
    OUTBOX.mkdir(parents=True, exist_ok=True)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to or "unknown@buyer.example", subject
    msg.set_content(body)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(invoice_no))
    path = OUTBOX / f"{datetime.now():%Y%m%d-%H%M%S}_{safe}_stage{stage}.eml"
    path.write_bytes(bytes(msg))
    return path
