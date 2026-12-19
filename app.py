"""Vasooli prototype UI. Run: streamlit run app.py"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pandas as pd
import streamlit as st

from vasooli import approvals, casepack, inbox, law
from vasooli.config import DATA_DIR, get_settings
from vasooli.escalation import COOLDOWN_DAYS, STAGE_LABEL, Stage, _inr, draft, gate_for, next_stage
from vasooli.ledger import assess, load_ledger

st.set_page_config(page_title="Vasooli", page_icon="₹", layout="wide")
ss = st.session_state
ss.setdefault("drafts", {})    # (invoice_no, stage, lang) -> (subject, body, source)

# ---------------- Sidebar ----------------
base = get_settings()
with st.sidebar:
    st.title("₹ Vasooli")
    st.caption("Recovers delayed payments for micro & small enterprises under the MSMED Act.")
    upload = st.file_uploader("Ledger (CSV or Excel export from Tally)", type=["csv", "xlsx", "xls"])
    as_of = st.date_input("As of", value=date.today())
    bank_rate = st.number_input("RBI Bank Rate (%)", value=base.bank_rate_pct, step=0.25,
                                help="Statutory interest = 3x this, compounded monthly.")
    supplier_type = st.selectbox("Your enterprise", ["micro", "small", "medium"],
                                 index=["micro", "small", "medium"].index(base.supplier_type))
    lang = st.radio("Message language", ["en", "hi"], format_func=lambda x: "English" if x == "en" else "हिन्दी",
                    horizontal=True)
    auto_gentle = st.toggle("Auto-send gentle reminders", value=base.auto_send_gentle)
    if base.llm_enabled:
        gw = "TrueFoundry AI Gateway" if base.via_truefoundry else "LLM endpoint"
        st.caption(f"Drafting: {gw} ✅ · {base.llm_model}"
                   + (f" (+{len(base.llm_models) - 1} fallback)" if len(base.llm_models) > 1 else ""))
    else:
        st.caption("Drafting: fixed legal templates (no model configured)")
    if base.send_mode == "smtp":
        st.caption("Sending: real email · " + (f"demo inbox {base.redirect_to}" if base.redirect_to
                                                else f"allowlist only ({len(base.email_allowlist)})"))
    else:
        st.caption("Sending: simulated (.eml in data/outbox)")

s = replace(base, bank_rate_pct=bank_rate, supplier_type=supplier_type, auto_send_gentle=auto_gentle)

try:
    raw = load_ledger(upload if upload else DATA_DIR / "sample_ledger.csv")
except Exception as e:  # noqa: BLE001
    st.error(f"Couldn't read the ledger: {e}")
    st.stop()

# Memory shared with the TrueForge agent: stages already sent (by either) override the ledger column,
# an invoice reminded in the last COOLDOWN_DAYS waits, confirmed payments reduce what is owed and
# held invoices (promise to pay / dispute) don't escalate.
raw["amount_paid"] = raw["amount_paid"] + raw["invoice_no"].astype(str).map(approvals.paid_via_vasooli)
held = {str(i): h for i in raw["invoice_no"] if (h := approvals.active_hold(i, as_of))}
waiting = {}
for inv, rec in approvals.load_state()["sent"].items():
    mask = raw["invoice_no"].astype(str) == inv
    raw.loc[mask, "last_stage_sent"] = raw.loc[mask, "last_stage_sent"].clip(lower=int(rec["stage"]))
    days = (as_of - datetime.fromisoformat(rec["at"]).date()).days
    if days < COOLDOWN_DAYS:
        waiting[inv] = max(days, 0)

df = assess(raw, as_of, s.bank_rate_pct, s.rate_schedule)
df["next_stage"] = [Stage.NONE if str(i) in waiting or str(i) in held else next_stage(int(d), int(l))
                    for i, d, l in zip(df["invoice_no"], df["days_late"], df["last_stage_sent"])]

st.header(f"{s.supplier_name}: receivables as of {as_of:%d %b %Y}")
if not s.covered_by_msmed:
    st.warning("Medium enterprises aren't covered by MSMED Act ss.15-16. Interest claims and ODR filing "
               "won't apply; Vasooli will only send plain reminders.")

overdue = df[df["status"] == "overdue"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Overdue invoices", len(overdue))
c2.metric("Principal overdue", _inr(overdue["outstanding"].sum()))
c3.metric("Statutory interest", _inr(overdue["interest"].sum()))
c4.metric("Total recoverable", _inr(overdue["total_claim"].sum()))

capped = df[df["credit_capped"]]
if len(capped):
    st.info(f"{len(capped)} invoice(s) had credit terms over 45 days. The MSMED Act caps the agreed period "
            "at 45 days, so Vasooli uses 45.")

view = overdue.sort_values("days_late", ascending=False)[
    ["invoice_no", "buyer_name", "buyer_type", "due_date", "days_late", "outstanding", "interest",
     "total_claim", "last_stage_sent", "next_stage"]
].copy()
view["next_stage"] = view["next_stage"].map(lambda x: STAGE_LABEL.get(Stage(x), "—"))
st.subheader("Overdue invoices")
st.dataframe(view, hide_index=True, width="stretch",
             column_config={c: st.column_config.NumberColumn(format="₹%.2f")
                            for c in ["outstanding", "interest", "total_claim"]})

# ---------------- Action queue ----------------
st.subheader("Next actions")
for inv, days in waiting.items():
    st.caption(f"⏳ {inv}: reminded {days} day(s) ago, waiting {COOLDOWN_DAYS} days before escalating.")
for inv, h in held.items():
    st.caption(f"✋ {inv}: on hold{' until ' + h['until'] if h.get('until') else ''} ({h['reason']}).")
queue = overdue[overdue["next_stage"].map(int) > 0].sort_values("days_late", ascending=False)
if queue.empty:
    st.success("Nothing to do: every overdue invoice is at its current stage.")
else:
    pick = st.selectbox(
        "Invoice",
        queue["invoice_no"],
        format_func=lambda i: f"{i} · {queue.set_index('invoice_no').loc[i, 'buyer_name']} · "
                              f"{STAGE_LABEL[Stage(queue.set_index('invoice_no').loc[i, 'next_stage'])]}",
    )
    row = queue.set_index("invoice_no").loc[pick].copy()
    row["invoice_no"] = pick
    stage = Stage(int(row["next_stage"]))
    if not s.covered_by_msmed and stage > Stage.GENTLE:
        stage = Stage.GENTLE
    gate = gate_for(stage, s)

    left, right = st.columns([2, 1])
    with right:
        st.markdown(f"**Stage:** {STAGE_LABEL[stage]}")
        st.markdown(f"**Days late:** {int(row['days_late'])}  \n**Claim:** {_inr(row['total_claim'])}")
        if gate.agent_may_execute and gate.needs_approval:
            st.warning(f"⏸ Needs your approval. {gate.reason}")
        elif not gate.agent_may_execute:
            st.error(f"⛔ Vasooli won't do this alone. {gate.reason}")
        else:
            st.success(f"Auto-send allowed. {gate.reason}")

    with left:
        if stage == Stage.ODR_PACK:
            buyer_rows = df[df["buyer_name"] == row["buyer_name"]]
            hist = [h for h in approvals.read_log(500) if h.get("buyer") == row["buyer_name"]]
            md, js = casepack.build(buyer_rows, s, as_of, list(reversed(hist)))
            st.markdown(md)
            st.download_button("Download case pack (.md)", md, file_name=f"casepack_{pick}.md")
            st.download_button("Download case data (.json)", js, file_name=f"casepack_{pick}.json")
            if st.button("Mark as filed by me on the ODR portal"):
                approvals.log_event("owner_filed_odr", invoice_no=pick, buyer=row["buyer_name"],
                                    stage_label=STAGE_LABEL[stage])
                approvals.record_sent(pick, int(stage))
                st.rerun()
        else:
            key = (pick, int(stage), lang)
            redraft = st.button("Redraft")
            if key not in ss.drafts or redraft:
                with st.spinner("Drafting…"):
                    ss.drafts[key] = draft(row, stage, s, lang)
                ss.pop(f"subj_{key}", None)
                ss.pop(f"body_{key}", None)
            subject, body, source = ss.drafts[key]
            st.caption(f"Drafted by: {source} · To: {row['buyer_email'] or 'no email on file'}")
            basis = law.for_stage(int(stage))
            if basis:
                st.caption("Legal basis: " + " · ".join(f"{b['section']} {b['title']}" for b in basis))
            subject = st.text_input("Subject", subject, key=f"subj_{key}")
            body = st.text_area("Message", body, height=320, key=f"body_{key}")

            confirm_ok = True
            if gate.needs_typed_confirm:
                typed = st.text_input(f"Type the buyer's name to confirm: **{row['buyer_name']}**")
                confirm_ok = typed.strip().lower() == str(row["buyer_name"]).strip().lower()

            b1, b2 = st.columns(2)
            label = "Approve & send" if gate.needs_approval else "Send"
            if b1.button(label, type="primary", disabled=not confirm_ok or not row["buyer_email"]):
                try:
                    out = approvals.deliver(s, row["buyer_email"], subject, body, pick, int(stage))
                except (PermissionError, OSError) as e:
                    approvals.log_event("refused", invoice_no=pick, buyer=row["buyer_name"], stage=int(stage),
                                        reason=str(e) or type(e).__name__)
                    st.error(f"Not sent: {e or type(e).__name__}")
                else:
                    approvals.log_event("approved_and_sent", invoice_no=pick, buyer=row["buyer_name"],
                                        stage=int(stage), stage_label=STAGE_LABEL[stage], outbox=out["outbox"],
                                        mode=out["mode"], delivered_to=out["delivered_to"],
                                        claim=float(row["total_claim"]), via="dashboard")
                    approvals.record_sent(pick, int(stage))
                    st.toast(f"Sent ({out['mode']}) → {out['delivered_to'] or 'data/outbox/' + out['outbox']}")
                    st.rerun()
            if b2.button("Reject"):
                approvals.log_event("rejected_by_owner", invoice_no=pick, buyer=row["buyer_name"],
                                    stage=int(stage), stage_label=STAGE_LABEL[stage])
                st.info("Logged. Vasooli won't send this.")

# ---------------- Buyer replies ----------------
st.subheader("Buyer replies")
st.caption("Read from the inbox and sorted by fixed rules. Reply text is untrusted: nothing changes until you act.")
try:
    msgs, src = inbox.fetch()
except Exception as e:  # noqa: BLE001
    msgs, src = [], ""
    st.warning(f"Couldn't read the inbox: {e}")
if not msgs:
    st.caption("No replies.")
icons = {"paid": "💰", "promise": "🤝", "dispute": "⚠️", "other": "✉️"}
for i, msg in enumerate(msgs):
    r = inbox.classify(msg, df)
    title = f"{icons[r['kind']]} {r['buyer'] or r['from']} · {r['kind']} · {', '.join(r['invoices']) or 'no invoice matched'}"
    with st.expander(title + ("  🚩 suspicious" if r["suspicious"] else "") + ("  ✅ done" if r["handled"] else "")):
        for f in r["flags"]:
            st.error(f)
        st.markdown(f"> {r['excerpt']}")
        st.caption(r["suggested_action"])
        target = r["invoices"][0] if r["invoices"] and not r["handled"] else None
        if target and r["kind"] == "paid":
            c1, c2, c3 = st.columns([1, 1, 1])
            amt = c1.number_input("Amount credited (from your bank statement)", min_value=0.0,
                                  value=float(r["amounts_mentioned"][0]) if r["amounts_mentioned"] else 0.0,
                                  key=f"amt{i}")
            ref = c2.text_input("UTR / cheque no.", r["payment_reference"] or "", key=f"ref{i}")
            owed = float(df.loc[df["invoice_no"].astype(str) == target, "outstanding"].iloc[0])
            if amt > owed + 1:
                c1.error(f"More than the outstanding {_inr(owed)}.")
            if c3.button("I checked my bank: record payment", key=f"pay{i}", disabled=amt <= 0 or amt > owed + 1):
                approvals.record_payment(target, amt, as_of.isoformat(), ref)
                approvals.log_event("payment_recorded", invoice_no=target, buyer=r["buyer"], amount=amt,
                                    reference=ref, via="dashboard")
                st.rerun()
        if target and r["kind"] in ("promise", "dispute"):
            until = r["promised_date"] if r["kind"] == "promise" else None
            if st.button(f"Hold {target}" + (f" until {until}" if until else " (dispute)"), key=f"hold{i}"):
                approvals.set_hold(target, until, f"{r['kind']} from buyer reply")
                approvals.log_event("hold_set", invoice_no=target, buyer=r["buyer"], until=until,
                                    reason=r["kind"], via="dashboard")
                st.rerun()

with st.expander("Audit log"):
    log = approvals.read_log()
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")
    else:
        st.caption("Empty.")
