"""Basic-phone channel: run Vasooli by SMS (or IVR keypad digits), and keep working on a weak network.

Pillars 02 (Inclusive access) and 03 (Low-bandwidth & offline).

Owner commands (Hindi or English words, or keypad digits for IVR; case doesn't matter):
  MADAD / HELP / 0          list of commands
  BAKAYA / DUES / 1         one-line summary of what is owed
  LIST / SOOCHI / 2         up to 3 decisions waiting, each with a 4-digit code
  HAAN <code> [name]        approve and send (legal notice: add the buyer's first name as a second check)
  NA <code>                 don't send
  JAMA <bill> <amount>      record a payment you received (owner's own phone = owner's confirmation)
  RUKO <bill> [DD-MM-YYYY]  hold a bill (promise or dispute)
  HAAL <bill>               status of one bill
  SAHMATI [AI|SEND|REPLY|BANK|LEDGER] [HAAN|NA]   see or change consent
  BHASHA HI|EN              reply language
<bill> is the last part of the invoice number (115 for SSF/26-27/115).

Who can do what: the owner's phone can do everything. The sahayak's phone (assisted mode: CSC operator
or accountant) can read and list, but HAAN/JAMA must come from the owner's phone. Buyers can send
STOP/START (opt out/in of SMS) and replies, which are logged as untrusted. Other numbers are ignored.

Offline: every inbound SMS goes into an append-only queue with an id first, then gets processed. If the
network or server is down, messages wait in the queue and `process_pending()` handles them in order
when it's back. A resent message with the same id is ignored, so nothing is lost or done twice.
Replies use plain GSM characters (Rs, not ₹) so each fits in 160-character SMS segments.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta

from . import approvals, consent, inbox
from .config import DATA_DIR, get_settings

QUEUE = DATA_DIR / "sms_queue.jsonl"
SMS_LOG = DATA_DIR / "sms_log.jsonl"
SMS_OUTBOX = DATA_DIR / "sms_outbox"
CODE_TTL_HOURS = 48

ALIASES = {
    "HELP": {"MADAD", "HELP", "0", "?"}, "DUES": {"BAKAYA", "DUES", "1"}, "LIST": {"LIST", "SOOCHI", "2"},
    "YES": {"HAAN", "HA", "HAN", "YES", "Y"}, "NO": {"NA", "NAHI", "NO", "N"}, "PAID": {"JAMA", "PAID", "MILA"},
    "HOLD": {"RUKO", "HOLD"}, "STATUS": {"HAAL", "STATUS"}, "CONSENT": {"SAHMATI", "CONSENT"},
    "LANG": {"BHASHA", "LANG"}, "COMPLAINT": {"SHIKAYAT", "COMPLAINT"}, "STOP": {"STOP", "BAND"}, "START": {"START", "SHURU"},
}
CMD = {w: k for k, ws in ALIASES.items() for w in ws}
PURPOSE_KEYS = {"LEDGER": "process_ledger", "AI": "ai_drafting", "SEND": "send_reminders",
                "REPLY": "read_replies", "BANK": "bank_link"}
STAGE_SHORT = {1: "yaad", 2: "sakht+byaj", 3: "legal notice"}
STAGE_SHORT_EN = {1: "gentle", 2: "firm+interest", 3: "legal notice"}

T = {
    "hi": {
        "help": "Vasooli: BAKAYA=kul bakaya, LIST=faisle, HAAN <code>=bhejo, NA <code>=mat bhejo, "
                "JAMA <bill> <rakam>, RUKO <bill>, HAAL <bill>, SAHMATI, BHASHA EN",
        "grievance": "Shikayat {gid} darj. Jawab {by} tak, kanoon se 90 din ke andar.",
        "dues": "Bakaya: {n} bill, kul Rs{total} (byaj Rs{interest}). Aapke faisle: {k}. LIST bhejein.",
        "list_head": "Faisle:", "list_tail": "HAAN <code> = bhejo, NA <code> = mat bhejo",
        "nothing": "Koi faisla baaki nahi.", "sent": "Bhej diya: {what}. Rakam Rs{amt}.",
        "refused": "Nahi bheja: {why}", "rejected": "Theek hai, {what} nahi bhejenge.",
        "code_bad": "Code {code} nahi mila ya purana ho gaya. LIST bhejein.",
        "need_name": "Legal notice ke liye: HAAN {code} <kharidar ka pehla naam>",
        "name_bad": "Naam mel nahi khaya. Legal notice nahi bheja.",
        "owner_only": "Yeh kaam sirf maalik ke phone se ho sakta hai.",
        "paid": "Jama: {inv} Rs{amt}. Ab baaki Rs{left}.", "hold": "Ruka: {inv}{until}.",
        "status": "{inv} {buyer}: baaki Rs{out}, byaj Rs{interest}, {late} din der, aakhri sandesh: {stage}{hold}",
        "bill_bad": "Bill {bill} nahi mila.", "consent_need": "Pehle sahmati dein: SAHMATI {key} HAAN",
        "consent": "Sahmati: {list}. Badalne ke liye: SAHMATI AI NA", "consent_set": "Sahmati {key}: {val}.",
        "lang": "Bhasha: Hindi.", "unknown": "Samajh nahi aaya. MADAD bhejein.",
        "buyer_stop": "Aapko SMS band. Dobara ke liye START.", "buyer_start": "SMS chalu.",
        "buyer_reply": "Dhanyavad. Aapka sandesh {supplier} tak pahunch gaya.",
    },
    "en": {
        "help": "Vasooli: DUES=summary, LIST=decisions, YES <code>=send, NO <code>=don't, "
                "PAID <bill> <amt>, HOLD <bill>, STATUS <bill>, CONSENT, LANG HI",
        "dues": "Overdue: {n} bills, total Rs{total} (interest Rs{interest}). Decisions waiting: {k}. Send LIST.",
        "list_head": "Decisions:", "list_tail": "YES <code> = send, NO <code> = don't send",
        "nothing": "No decisions waiting.", "sent": "Sent: {what}. Amount Rs{amt}.",
        "refused": "Not sent: {why}", "rejected": "OK, {what} will not be sent.",
        "code_bad": "Code {code} not found or expired. Send LIST.",
        "need_name": "For a legal notice: YES {code} <buyer's first name>",
        "name_bad": "Name didn't match. Legal notice not sent.",
        "owner_only": "Only the owner's phone can do this.",
        "paid": "Recorded: {inv} Rs{amt}. Still due Rs{left}.", "hold": "On hold: {inv}{until}.",
        "status": "{inv} {buyer}: due Rs{out}, interest Rs{interest}, {late} days late, last message: {stage}{hold}",
        "bill_bad": "Bill {bill} not found.", "consent_need": "Consent needed first: CONSENT {key} YES",
        "consent": "Consent: {list}. To change: CONSENT AI NO", "consent_set": "Consent {key}: {val}.",
        "grievance": "Complaint {gid} registered. Reply by {by}, at most 90 days by law.",
        "lang": "Language: English.", "unknown": "Didn't understand. Send HELP.",
        "buyer_stop": "SMS stopped. Send START to resume.", "buyer_start": "SMS on.",
        "buyer_reply": "Thank you. Your message has reached {supplier}.",
    },
}

GSM = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§"
          "¿abcdefghijklmnopqrstuvwxyzäöñüà")


def segments(text: str) -> int:
    """SMS parts needed: 160 GSM chars (153 when split), 70 Unicode chars (67 when split)."""
    one, multi = (160, 153) if set(text) <= GSM else (70, 67)
    return 1 if len(text) <= one else -(-len(text) // multi)


def _rs(x: float) -> str:
    x = float(x)
    if x >= 1e5:
        return f"{x / 1e5:.2f}L"
    s = f"{x:,.0f}"
    return s


def _lang() -> str:
    return approvals.load_state().get("sms_lang") or get_settings().sms_lang


def _t(_name: str, **kw) -> str:
    return T.get(_lang(), T["en"])[_name].format(**kw)


def _mcp():
    from . import mcp_server  # late import: mcp_server imports heavy deps
    return mcp_server


# ---------- decision codes ----------

def _code_for(invoice_no: str, stage: int) -> str:
    return str(1000 + int(hashlib.sha1(f"{invoice_no}:{stage}".encode()).hexdigest(), 16) % 9000)


def _issue_codes(actions: list[dict]) -> list[tuple[str, dict]]:
    st = approvals.load_state()
    codes = st.setdefault("sms_codes", {})
    out = []
    exp = (datetime.now() + timedelta(hours=CODE_TTL_HOURS)).isoformat(timespec="seconds")
    for a in actions:
        c = _code_for(a["invoice_no"], a["stage"])
        codes[c] = {"invoice_no": a["invoice_no"], "stage": a["stage"], "buyer": a["buyer"],
                    "amount": a["total_claim"], "expires": exp}
        out.append((c, a))
    approvals._save(st)
    return out


def _take_code(code: str) -> dict | None:
    st = approvals.load_state()
    rec = st.get("sms_codes", {}).get(code)
    if not rec or datetime.fromisoformat(rec["expires"]) < datetime.now():
        return None
    return rec


def _drop_code(code: str) -> None:
    st = approvals.load_state()
    st.get("sms_codes", {}).pop(code, None)
    approvals._save(st)


# ---------- queue (offline-safe) ----------

def _append(path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _read(path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def receive(sender: str, text: str, msg_id: str | None = None, online: bool = True,
            as_of: str | None = None) -> list[dict]:
    """Accept one inbound SMS. Stored first (so it can't be lost), processed now if online."""
    msg_id = msg_id or hashlib.sha1(f"{sender}|{text}|{datetime.now().isoformat()}".encode()).hexdigest()[:12]
    if not any(m["id"] == msg_id for m in _read(QUEUE)):
        _append(QUEUE, {"id": msg_id, "from": sender, "text": text, "at": datetime.now().isoformat(timespec="seconds"),
                        "queued_offline": not online})
    return process_pending(as_of) if online else []


def pending() -> list[dict]:
    done = set(approvals.load_state().get("sms_processed", []))
    return [m for m in _read(QUEUE) if m["id"] not in done]


def process_pending(as_of: str | None = None) -> list[dict]:
    """Handle every queued message once, oldest first. Safe to call repeatedly (idempotent)."""
    results = []
    for msg in pending():
        try:
            reply = handle(msg["from"], msg["text"], as_of)
        except consent.ConsentMissing as e:
            reply = _t("consent_need", key={v: k for k, v in PURPOSE_KEYS.items()}[e.purpose])
        except Exception as e:  # noqa: BLE001  a bad message must not block the queue behind it
            approvals.log_event("sms_error", msg_id=msg["id"], error=f"{type(e).__name__}: {e}")
            reply = _t("unknown")
        st = approvals.load_state()
        st.setdefault("sms_processed", []).append(msg["id"])
        approvals._save(st)
        if reply:
            _send_sms(msg["from"], reply)
        results.append({"id": msg["id"], "from": msg["from"], "text": msg["text"], "reply": reply,
                        "was_queued_offline": msg.get("queued_offline", False)})
    return results


def _send_sms(to: str, text: str) -> None:
    SMS_OUTBOX.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    (SMS_OUTBOX / f"{stamp}_{to[-4:]}.txt").write_text(text, encoding="utf-8")
    _append(SMS_LOG, {"at": datetime.now().isoformat(timespec="seconds"), "to": to, "text": text,
                      "segments": segments(text)})


def log() -> list[dict]:
    return _read(SMS_LOG)


# ---------- command handling ----------

def _find_bill(df, bill: str):
    bill = bill.strip().upper()
    m = df[df["invoice_no"].astype(str).str.upper().str.endswith("/" + bill) |
           (df["invoice_no"].astype(str).str.upper() == bill)]
    return m.iloc[0] if len(m) == 1 else None


def handle(sender: str, text: str, as_of: str | None = None) -> str | None:
    s = get_settings()
    m = _mcp()
    d = m._as_of(as_of)
    words = re.sub(r"\s+", " ", text.strip()).split(" ")
    cmd = CMD.get(words[0].upper(), None) if words and words[0] else None
    args = words[1:]
    role = "owner" if sender == s.owner_phone else "sahayak" if sender == s.sahayak_phone else None

    if cmd == "COMPLAINT":   # a data-protection grievance: open to anyone, no consent needed
        g = consent.raise_grievance(" ".join(args) or "(no text)", channel=f"sms:{role or 'other'}:{sender[-4:]}")
        return _t("grievance", gid=g["id"], by=g["target_by"])
    if role is None:
        return _handle_buyer(sender, text, cmd, d)

    if cmd in (None, "HELP"):
        return _t("help" if cmd == "HELP" else "unknown")
    if cmd == "LANG":
        if args and args[0].upper() in ("HI", "EN"):
            st = approvals.load_state()
            st["sms_lang"] = args[0].lower()
            approvals._save(st)
        return _t("lang")
    if cmd == "CONSENT":
        if len(args) >= 2 and args[0].upper() in PURPOSE_KEYS:
            if role != "owner":
                return _t("owner_only")
            purpose = PURPOSE_KEYS[args[0].upper()]
            yes = CMD.get(args[1].upper()) == "YES"
            (consent.grant if yes else consent.withdraw)(purpose, channel="sms")
            return _t("consent_set", key=args[0].upper(), val="ON" if yes else "OFF")
        st = consent.status()
        return _t("consent", list=", ".join(f"{k}:{'ON' if st[v]['granted'] else 'OFF'}" for k, v in PURPOSE_KEYS.items()))

    consent.require("process_ledger")
    if cmd == "DUES":
        scan = m.scan_ledger(d.isoformat())
        if not scan["ok"]:
            return _t("refused", why=scan["error"][:100])
        tot = scan["totals"]
        return _t("dues", n=tot["overdue"], total=_rs(tot["total_claim"]), interest=_rs(tot["interest_accrued"]),
                  k=len(m.plan_actions(d.isoformat())["actions"]))
    if cmd == "LIST":
        acts = [a for a in m.plan_actions(d.isoformat())["actions"] if a["stage"] <= 3 and a["channel_ok"]][:3]
        if not acts:
            return _t("nothing")
        names = STAGE_SHORT if _lang() == "hi" else STAGE_SHORT_EN
        lines = [f"{c}: {a['buyer'].split()[0]} {names[a['stage']]} Rs{_rs(a['total_claim'])}"
                 + (" (+naam)" if a["stage"] == 3 else "") for c, a in _issue_codes(acts)]
        return "\n".join([_t("list_head"), *lines, _t("list_tail")])

    df, _ = m._assessed(d)
    if cmd in ("YES", "NO"):
        if not args:
            return _t("unknown")
        rec = _take_code(args[0])
        if not rec:
            return _t("code_bad", code=args[0])
        what = f"{rec['buyer'].split()[0]} {STAGE_SHORT_EN[rec['stage']]}"
        if cmd == "NO":
            approvals.log_event("rejected_by_owner", invoice_no=rec["invoice_no"], buyer=rec["buyer"],
                                stage=rec["stage"], via=f"sms:{role}")
            _drop_code(args[0])
            return _t("rejected", what=what)
        if role != "owner":
            approvals.log_event("refused", invoice_no=rec["invoice_no"], buyer=rec["buyer"], stage=rec["stage"],
                                reason="approval attempted from sahayak phone")
            return _t("owner_only")
        if rec["stage"] == 3:
            if len(args) < 2:
                return _t("need_name", code=args[0])
            if args[1].lower() != rec["buyer"].split()[0].lower():
                approvals.log_event("refused", invoice_no=rec["invoice_no"], buyer=rec["buyer"], stage=3,
                                    reason="SMS name check failed")
                return _t("name_bad")
        dr = m.draft_message(rec["invoice_no"], rec["stage"], "en", d.isoformat())
        if rec["stage"] == 1:
            r = m.send_gentle_reminder(rec["invoice_no"], dr["subject"], dr["body"], d.isoformat())
        elif rec["stage"] == 2:
            r = m.send_reminder(rec["invoice_no"], dr["subject"], dr["body"], d.isoformat())
        else:
            r = m.send_legal_notice(rec["invoice_no"], dr["subject"], dr["body"], rec["buyer"], d.isoformat())
        _drop_code(args[0])
        return _t("sent", what=what, amt=_rs(rec["amount"])) if r.get("sent") else _t("refused", why=r["reason"][:110])

    if cmd in ("PAID", "HOLD", "STATUS"):
        if not args:
            return _t("unknown")
        row = _find_bill(df, args[0])
        if row is None:
            return _t("bill_bad", bill=args[0])
        inv = str(row["invoice_no"])
        if cmd == "STATUS":
            h = approvals.active_hold(inv, d)
            return _t("status", inv=inv.split("/")[-1], buyer=row["buyer_name"].split()[0], out=_rs(row["outstanding"]),
                      interest=_rs(row["interest"]), late=int(row["days_late"]),
                      stage=STAGE_SHORT_EN.get(int(row["last_stage_sent"]), "none"),
                      hold=", ON HOLD" if h else "")
        if role != "owner":
            return _t("owner_only")
        if cmd == "PAID":
            try:
                amt = float(args[1].replace(",", "")) if len(args) > 1 else 0.0
            except ValueError:
                amt = 0.0
            r = m.record_payment(inv, amt, d.isoformat(), "sms", d.isoformat())
            if not r["ok"]:
                return _t("refused", why=r["error"][:110])
            return _t("paid", inv=inv.split("/")[-1], amt=_rs(amt), left=_rs(r["outstanding_now"]))
        until = None
        if len(args) > 1:
            dt = inbox._parse_date(args[1])
            until = dt
        m.hold_invoice(inv, "held by owner over SMS", until, d.isoformat())
        return _t("hold", inv=inv.split("/")[-1], until=f" till {until}" if until else "")
    return _t("unknown")


def _handle_buyer(sender: str, text: str, cmd: str | None, d: date) -> str | None:
    m = _mcp()
    df, s = m._assessed(d)
    rows = df[df["buyer_phone"].astype(str).str[-10:] == sender[-10:]]
    if rows.empty:
        approvals.log_event("sms_unknown_sender", sender=sender[-4:].rjust(10, "*"))
        return None
    if cmd == "STOP":
        consent.buyer_opt_in(sender, "sms", False, "buyer SMS: STOP")
        return _t("buyer_stop")
    if cmd == "START":
        consent.buyer_opt_in(sender, "sms", True, "buyer SMS: START")
        return _t("buyer_start")
    r = inbox.classify({"id": "sms", "from": rows["buyer_email"].iloc[0] or sender, "subject": "SMS",
                        "date": d.isoformat(), "body": text}, df)
    approvals.log_event("buyer_sms_reply", buyer=rows["buyer_name"].iloc[0], kind=r["kind"],
                        invoice_no=",".join(r["invoices"]), suspicious=r["suspicious"], excerpt=r["excerpt"][:160])
    return _t("buyer_reply", supplier=s.supplier_name)
