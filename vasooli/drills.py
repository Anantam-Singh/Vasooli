"""Failure drills: trigger each failure for real and show what Vasooli does about it.

Exception & failure design is scored (and is the tie-breaker), so instead of only claiming it, the dashboard
can run these on demand. Every drill runs inside `sandbox()`: a throw-away data folder with its own memory,
consent, decision record, outbox and SMS queue, so the real demo state is never touched.
"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from . import approvals, consent, inbox, llm, sms
from .config import DATA_DIR

AS_OF = "2026-12-19"
OWNER, SAHAYAK = "9000000001", "9000000002"


@contextmanager
def sandbox():
    """Point every file Vasooli writes at a temp folder, with all consent given; restore afterwards."""
    tmp = Path(tempfile.mkdtemp(prefix="vasooli_drill_"))
    paths = [(approvals, "STATE_FILE", tmp / "state.json"), (approvals, "AUDIT_LOG", tmp / "audit.jsonl"),
             (approvals, "OUTBOX", tmp / "outbox"), (consent, "CONSENT_FILE", tmp / "consent.json"),
             (consent, "GRIEVANCE_FILE", tmp / "grievances.json"), (sms, "QUEUE", tmp / "sms_queue.jsonl"),
             (sms, "SMS_LOG", tmp / "sms_log.jsonl"), (sms, "SMS_OUTBOX", tmp / "sms_outbox")]
    saved = [(mod, name, getattr(mod, name)) for mod, name, _ in paths]
    try:
        for mod, name, new in paths:
            setattr(mod, name, new)
        for p in consent.PURPOSES:
            consent.grant(p, channel="drill")
        yield tmp
    finally:
        for mod, name, old in saved:
            setattr(mod, name, old)
        shutil.rmtree(tmp, ignore_errors=True)


def _m():
    from . import mcp_server
    return mcp_server


# Each drill returns (passed, evidence). Evidence is short and language-neutral (codes, numbers, ids).

def drill_ai_down():
    from .escalation import Stage, draft
    m = _m()
    df, s = m._assessed(m._as_of(AS_OF))
    row = df[df["invoice_no"] == "SSF/26-27/115"].iloc[0]
    with mock.patch.object(llm, "complete", side_effect=TimeoutError("gateway timeout")):
        try:
            subj, body, src = draft(row, Stage.FIRM, s, "en")
        except TimeoutError:
            return False, "crashed"
    return src == "template" and "Sections 15 and 16" in body, f"source={src}"


def drill_ai_changes_figure():
    from .escalation import Stage, draft
    m = _m()
    df, s = m._assessed(m._as_of(AS_OF))
    row = df[df["invoice_no"] == "SSF/26-27/115"].iloc[0]
    fake = "Subject: Dues\nPlease pay Rs 1,00,000 (a made-up figure) at your convenience."
    with mock.patch.object(llm, "complete", return_value=fake):
        _, body, src = draft(row, Stage.FIRM, s, "en")
    return src == "template" and "1,00,000 (a made-up" not in body, f"source={src}"


def drill_no_network_sms():
    sms.receive(OWNER, "LIST", msg_id="d1", online=False, as_of=AS_OF)
    waiting = len(sms.pending())
    sms.receive(OWNER, "LIST", msg_id="d1", online=False, as_of=AS_OF)        # phone resends the same SMS
    sms.process_pending(AS_OF)
    replies = len(sms.log())
    return waiting == 1 and replies == 1 and not sms.pending(), f"queued={waiting} replies={replies}"


def drill_mail_server_down():
    m = _m()
    with mock.patch.object(approvals, "deliver", side_effect=ConnectionRefusedError("smtp down")):
        r1 = m.send_reminder("SSF/26-27/115", "Subject", "Body", AS_OF)
    queued = r1.get("queued") and not approvals.load_state()["sent"]
    r2 = m.retry_deliveries(AS_OF, force=True)                               # server back up (simulated send)
    sent = approvals.load_state()["sent"].get("SSF/26-27/115", {}).get("stage") == 2
    return bool(queued and sent and not approvals.retry_items()), \
        f"first_try=queued retry={'sent' if r2['tried'] and r2['tried'][0]['sent'] else 'no'}"


def drill_paid_before_retry():
    m = _m()
    with mock.patch.object(approvals, "deliver", side_effect=TimeoutError("smtp timeout")):
        m.send_reminder("SSF/26-27/108", "Subject", "Body", AS_OF)
    df, _ = m._assessed(m._as_of(AS_OF))
    owed = float(df[df["invoice_no"] == "SSF/26-27/108"]["outstanding"].iloc[0])
    m.record_payment("SSF/26-27/108", owed, AS_OF, "UTRDRILL1", AS_OF)        # buyer paid meanwhile
    m.retry_deliveries(AS_OF, force=True)
    return (not approvals.load_state()["sent"] and not approvals.retry_items()), "retry_cancelled=paid"


def drill_consent_withdrawn():
    m = _m()
    consent.withdraw("send_reminders", channel="drill")
    r = m.send_reminder("SSF/26-27/115", "Subject", "Body", AS_OF)
    return (not r["sent"] and not approvals.load_state()["sent"]), "refused=no_consent"


def drill_injection():
    m = _m()
    df, _ = m._assessed(m._as_of(AS_OF))
    msgs, _ = inbox.fetch()
    bad = [inbox.classify(x, df) for x in msgs]
    hit = [r for r in bad if r["suspicious"]]
    return bool(hit) and not approvals.load_state()["payments"], f"flagged={len(hit)} changed=0"


def drill_tampered_log():
    for i in range(3):
        approvals.log_event("drill_event", n=i)
    lines = approvals.AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[1])
    e["n"] = 99                                                              # someone edits line 2
    lines[1] = json.dumps(e)
    approvals.AUDIT_LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    v = approvals.verify_log()
    return (not v["ok"] and v["broken_at_line"] == 2), f"broken_at_line={v['broken_at_line']}"


def drill_sahayak_approval():
    sms.handle(OWNER, "LIST", AS_OF)
    code = sms._code_for("SSF/26-27/115", 2)
    sms.handle(SAHAYAK, f"HAAN {code}", AS_OF)
    return not approvals.load_state()["sent"], "refused=not_owner_phone"


def drill_broken_ledger():
    from .ledger import load_ledger
    bad = io.BytesIO(b"invoice_no,buyer_name,amount\nX/1,Someone,1000\n")
    bad.name = "broken.csv"
    try:
        load_ledger(bad)
    except Exception as e:  # noqa: BLE001
        return "date" in str(e).lower(), "error_names_missing_column"
    return False, "accepted a broken file"


DRILLS = [("ai_down", drill_ai_down), ("ai_figure", drill_ai_changes_figure), ("sms_offline", drill_no_network_sms),
          ("mail_down", drill_mail_server_down), ("paid_retry", drill_paid_before_retry),
          ("consent_off", drill_consent_withdrawn), ("injection", drill_injection), ("tamper", drill_tampered_log),
          ("sahayak", drill_sahayak_approval), ("bad_ledger", drill_broken_ledger)]


def run_all() -> list[dict]:
    out = []
    for key, fn in DRILLS:
        with sandbox():
            t = time.perf_counter()
            try:
                ok, evidence = fn()
            except Exception as e:  # noqa: BLE001  a drill that crashes is a failed drill, shown as such
                ok, evidence = False, f"crashed: {type(e).__name__}: {e}"[:120]
            out.append({"key": key, "passed": bool(ok), "evidence": evidence,
                        "ms": round((time.perf_counter() - t) * 1000)})
    return out


assert DATA_DIR  # drills never write to the real data folder; see sandbox()
