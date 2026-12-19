"""Dues and reminders: upload ledger, see what's owed with interest, draft and approve each step, buyer replies."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import streamlit as st

from vasooli import approvals, casepack, consent, i18n, inbox, interop, ivr, law, privacy, sms
from vasooli.config import DATA_DIR, get_settings
from vasooli.escalation import COOLDOWN_DAYS, Stage, _inr, draft, gate_for, next_stage
from vasooli.ledger import assess, load_ledger
from vasooli.ui import T, audit_table, lang, stage_name

L = lang()
ss = st.session_state
ss.setdefault("drafts", {})    # (invoice_no, stage, lang) -> (subject, body, source)

# ---------------- Sidebar ----------------
base = get_settings()
with st.sidebar:
    st.title("₹ Vasooli")
    st.caption(T("tagline"))
    role = st.radio(T("i_am"), ["owner", "sahayak"], horizontal=True, help=T("role_help"),
                    format_func=lambda r: T("role_" + r))
    upload = st.file_uploader(T("ledger_upload"), type=["csv", "xlsx", "xls"])
    as_of = st.date_input(T("as_of"), value=date.today())
    bank_rate = st.number_input(T("bank_rate"), value=base.bank_rate_pct, step=0.25, help=T("bank_rate_help"))
    supplier_type = st.selectbox(T("your_enterprise"), ["micro", "small", "medium"],
                                 index=["micro", "small", "medium"].index(base.supplier_type),
                                 format_func=lambda x: T("ent_" + x))
    auto_gentle = st.toggle(T("auto_gentle"), value=base.auto_send_gentle)
    if base.llm_enabled and consent.has("ai_drafting"):
        st.caption(T("drafting_ai", model=base.llm_model))
    elif base.llm_enabled:
        st.caption(T("drafting_ai_off"))
    else:
        st.caption(T("drafting_templates"))
    if base.send_mode == "smtp":
        st.caption(T("sending_demo", to=base.redirect_to) if base.redirect_to
                   else T("sending_allow", n=len(base.email_allowlist)))
    else:
        st.caption(T("sending_sim"))

s = replace(base, bank_rate_pct=bank_rate, supplier_type=supplier_type, auto_send_gentle=auto_gentle)

# ---------------- Consent first (Privacy & Consent pillar) ----------------
if not consent.has("process_ledger"):
    st.header(T("before_start"))
    st.markdown(T("before_start_intro"))
    with st.expander("📄 " + T("read_notice", v=consent.NOTICE_VERSION), expanded=True):
        st.markdown(consent.notice(L))
    picks = {key: st.checkbox(f"**{T('purpose_' + key)}**", value=key == "process_ledger", key=f"c_{key}")
             for key in consent.PURPOSES}
    st.caption(T("consent_required"))
    if st.button(T("save_choices"), type="primary", disabled=not picks["process_ledger"]):
        for key, on in picks.items():
            (consent.grant if on else consent.withdraw)(key, channel="dashboard onboarding")
        st.rerun()
    st.stop()

try:
    raw = load_ledger(upload if upload else DATA_DIR / "sample_ledger.csv")
except Exception as e:  # noqa: BLE001
    st.error(T("ledger_error", e=e))
    st.stop()

# Memory shared with the agent: stages already sent override the ledger column, an invoice reminded in the
# last COOLDOWN_DAYS waits, confirmed payments reduce what is owed and held invoices don't escalate.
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

st.header(T("receivables", name=s.supplier_name, date=f"{as_of:%d-%m-%Y}"))
overdue = df[df["status"] == "overdue"]

# ---- Today: three big numbers and a Listen button, for owners who'd rather not read tables ----
n_decisions = int((overdue["next_stage"].map(int) > 0).sum())
try:
    _replies = [inbox.classify(x, df) for x in inbox.fetch()[0]] if consent.has("read_replies") else []
except Exception:  # noqa: BLE001  inbox trouble is shown further down
    _replies = []
n_replies = sum(1 for r in _replies if not r["handled"] and (r["kind"] != "other" or r["suspicious"]))
with st.container(border=True):
    h1, h2 = st.columns([3, 1], vertical_alignment="center")
    h1.markdown(f"### {T('today')}")
    listen = h2.button(T("listen"), help=T("listen_help"), width="stretch")
    st.markdown(f"{T('today_owed')}  \n<span style='font-size:2.4rem;font-weight:700'>"
                f"{_inr(overdue['total_claim'].sum())}</span>", unsafe_allow_html=True)
    k2, k3 = st.columns(2)
    k2.markdown(f"{T('today_decisions')}  \n<span style='font-size:1.8rem;font-weight:600'>{n_decisions}</span>",
                unsafe_allow_html=True)
    k3.markdown(f"{T('today_replies')}  \n<span style='font-size:1.8rem;font-weight:600'>{n_replies}</span>",
                unsafe_allow_html=True)
    if listen:
        st.session_state["listen_turn"] = st.session_state.get("listen_turn", 0) + 1
    if st.session_state.get("listen_turn"):
        clips = ivr.dues_clips(len(overdue), overdue["total_claim"].sum(), overdue["interest"].sum())
        a = ivr.audio(clips, L)
        if a:
            with st.container(key=f"listen_{st.session_state['listen_turn']}"):
                st.audio(a[0], format=a[1], autoplay=True)
        st.caption("🔊 " + ivr.transcript(clips, L))
_v = interop.verify_udyam(s.supplier_udyam)
st.info(T("summary", total=_inr(overdue["total_claim"].sum()), interest=_inr(overdue["interest"].sum()),
          n=overdue["buyer_name"].nunique()) + "  \n"
        + (T("udyam_ok", type=T("ent_" + _v["type"]), district=_v["district"], source=_v["source"]) if _v["ok"]
           else T("udyam_not")))
if not s.covered_by_msmed:
    st.warning(T("medium_warning"))

c1, c2 = st.columns(2)
c3, c4 = st.columns(2)
c1.metric(T("m_overdue"), len(overdue))
c2.metric(T("m_principal"), _inr(overdue["outstanding"].sum()))
c3.metric(T("m_interest"), _inr(overdue["interest"].sum()))
c4.metric(T("m_total"), _inr(overdue["total_claim"].sum()))

capped = df[df["credit_capped"]]
if len(capped):
    st.info(T("capped", n=len(capped)))

cols = {"invoice_no": "col_invoice", "buyer_name": "col_buyer", "buyer_type": "col_buyer_type", "due_date": "col_due",
        "days_late": "col_days_late", "outstanding": "col_outstanding", "interest": "col_interest",
        "total_claim": "col_total", "last_stage_sent": "col_last_stage", "next_stage": "col_next_stage"}
view = overdue.sort_values("days_late", ascending=False)[list(cols)].copy()
view["next_stage"] = view["next_stage"].map(lambda x: stage_name(int(x)))
view["last_stage_sent"] = view["last_stage_sent"].map(lambda x: stage_name(int(x)))
view["buyer_type"] = view["buyer_type"].map(lambda x: T("bt_" + str(x).lower()) if "bt_" + str(x).lower() in i18n.S
                                            else x)
view = view.rename(columns={k: T(v) for k, v in cols.items()})
st.subheader(T("overdue_bills"))
st.dataframe(view, hide_index=True, width="stretch",
             column_config={T(c): st.column_config.NumberColumn(format="₹%.2f")
                            for c in ["col_outstanding", "col_interest", "col_total"]})

# ---------------- Action queue ----------------
st.subheader(T("next_actions"))
for inv, days in waiting.items():
    st.caption("⏳ " + T("waiting", inv=inv, days=days, cd=COOLDOWN_DAYS))
for inv, h in held.items():
    st.caption("✋ " + T("on_hold", inv=inv, until=T("until", d=h["until"]) if h.get("until") else "",
                         reason=T("kind_promise") if "promise" in h["reason"]
                         else T("kind_dispute") if "dispute" in h["reason"] else h["reason"]))
for it in approvals.retry_items():
    if it["status"] == "waiting":
        st.caption("📮 " + T("retry_waiting", inv=it["invoice_no"], step=stage_name(it["stage"]),
                             n=it["attempts"], t=it["next_try"]))
    else:
        st.error("📮 " + T("retry_failed", inv=it["invoice_no"], step=stage_name(it["stage"]), n=it["attempts"]))
if any(it["status"] == "waiting" for it in approvals.retry_items()) and st.button(T("retry_now")):
    from vasooli import mcp_server
    mcp_server.retry_deliveries(as_of.isoformat(), force=True)
    st.rerun()
pending_retry = {it["invoice_no"] for it in approvals.retry_items()}
queue = overdue[(overdue["next_stage"].map(int) > 0) & ~overdue["invoice_no"].astype(str).isin(pending_retry)]
queue = queue.sort_values("days_late", ascending=False)
if queue.empty:
    st.success(T("nothing_to_do"))
else:
    by_inv = queue.set_index("invoice_no")
    pick = st.selectbox(T("bill"), queue["invoice_no"],
                        format_func=lambda i: f"{i} · {by_inv.loc[i, 'buyer_name']} · "
                                              f"{stage_name(int(by_inv.loc[i, 'next_stage']))}")
    row = by_inv.loc[pick].copy()
    row["invoice_no"] = pick
    stage = Stage(int(row["next_stage"]))
    if not s.covered_by_msmed and stage > Stage.GENTLE:
        stage = Stage.GENTLE
    gate = gate_for(stage, s)
    reason = T(f"gate_{int(stage)}")

    left, right = st.columns([2, 1])
    with right:
        st.markdown(f"**{T('step')}:** {stage_name(int(stage))}")
        st.markdown(f"**{T('col_days_late')}:** {int(row['days_late'])}  \n**{T('claim')}:** {_inr(row['total_claim'])}")
        if interop.treds_suggestion(row):
            st.caption("💡 " + T("treds_tip", buyer=row["buyer_name"]))
        if gate.agent_may_execute and gate.needs_approval:
            st.warning("⏸ " + T("needs_approval", reason=reason))
        elif not gate.agent_may_execute:
            st.error("⛔ " + T("wont_alone", reason=reason))
        else:
            st.success(T("auto_allowed", reason=reason))

    with left:
        if stage == Stage.ODR_PACK:
            buyer_rows = df[df["buyer_name"] == row["buyer_name"]]
            hist = [h for h in approvals.read_log(500) if h.get("buyer") == row["buyer_name"]]
            md, js = casepack.build(buyer_rows, s, as_of, list(reversed(hist)))
            if L != "en":
                st.caption(T("casepack_note"))
            st.markdown(md)
            st.download_button(T("dl_md"), md, file_name=f"casepack_{pick}.md")
            st.download_button(T("dl_json"), js, file_name=f"casepack_{pick}.json")
            filed = approvals.load_state()["filings"].get(row["buyer_name"])
            if filed:
                days_left = (date.fromisoformat(filed["mediation_due"]) - as_of).days
                msg = T("filed_msg", filed=filed["filed_on"], ref=filed["reference"] or "-",
                        due=filed["mediation_due"], left=days_left)
                if days_left > 0:
                    st.success(msg)
                else:
                    st.error(msg + " " + T("arbitration"))
            else:
                st.markdown(T("filed_prompt"))
                f1, f2 = st.columns(2)
                fdate = f1.date_input(T("filed_on"), value=as_of, key="odr_date")
                fref = f2.text_input(T("odr_ref"), key="odr_ref")
                if st.button(T("mark_filed")):
                    approvals.record_filing(row["buyer_name"], fdate.isoformat(), fref)
                    approvals.log_event("owner_filed_odr", invoice_no=pick, buyer=row["buyer_name"],
                                        filed_on=fdate.isoformat(), reference=fref[:60])
                    approvals.record_sent(pick, int(stage))
                    st.rerun()
        else:
            letter_lang = st.radio(T("letter_lang"), i18n.LANGS, index=i18n.LANGS.index(L), horizontal=True,
                                   format_func=i18n.LANG_NAME.get, key=f"ll_{pick}_{L}")
            key = (pick, int(stage), letter_lang)
            redraft = st.button(T("redraft"))
            if key not in ss.drafts or redraft:
                with st.spinner(T("drafting")):
                    ss.drafts[key] = draft(row, stage, s, letter_lang)
                ss.pop(f"subj_{key}", None)
                ss.pop(f"body_{key}", None)
            subject, body, source = ss.drafts[key]
            to = row["buyer_email"] if role == "owner" else privacy.mask_email(row["buyer_email"])
            st.caption(T("drafted_by", source=T("src_template") if source == "template" else source,
                         to=to or T("no_email")))
            basis = law.for_stage(int(stage))
            if basis:
                st.caption(T("legal_basis") + ": " + " · ".join(b["section"] for b in basis))
            subject = st.text_input(T("subject"), subject, key=f"subj_{key}")
            body = st.text_area(T("message"), body, height=320, key=f"body_{key}")

            confirm_ok = True
            if gate.needs_typed_confirm:
                typed = st.text_input(T("type_name", name=row["buyer_name"]))
                confirm_ok = typed.strip().lower() == str(row["buyer_name"]).strip().lower()

            if role == "sahayak":
                code = sms._code_for(pick, int(stage))
                sms._issue_codes([{"invoice_no": pick, "stage": int(stage), "buyer": row["buyer_name"],
                                   "total_claim": float(row["total_claim"])}])
                st.warning(T("sahayak_wait", code=code,
                             name=(" " + row["buyer_name"].split()[0]) if int(stage) == 3 else ""))
            elif not consent.has("send_reminders"):
                st.warning(T("sending_off"))
            else:
                b1, b2 = st.columns(2)
                label = T("approve_send") if gate.needs_approval else T("send")
                if b1.button(label, type="primary", disabled=not confirm_ok or not row["buyer_email"]):
                    try:
                        out = approvals.deliver(s, row["buyer_email"], subject, body, pick, int(stage))
                    except PermissionError as e:
                        approvals.log_event("refused", invoice_no=pick, buyer=row["buyer_name"], stage=int(stage),
                                            reason=str(e) or type(e).__name__)
                        st.error(T("not_sent", e=e or type(e).__name__))
                    except OSError as e:   # mail server down: keep the approval, retry later with back-off
                        item = approvals.queue_retry(pick, int(stage), subject, body, f"{type(e).__name__}: {e}")
                        approvals.log_event("send_failed_will_retry", invoice_no=pick, buyer=row["buyer_name"],
                                            stage=int(stage), attempts=item["attempts"], next_try=item["next_try"])
                        st.warning(T("queued_retry", t=item["next_try"]))
                    else:
                        approvals.log_event("approved_and_sent", invoice_no=pick, buyer=row["buyer_name"],
                                            stage=int(stage), stage_label=i18n.t(f"stage_{int(stage)}"),
                                            outbox=out["outbox"], mode=out["mode"], delivered_to=out["delivered_to"],
                                            claim=float(row["total_claim"]), via="dashboard")
                        approvals.record_sent(pick, int(stage))
                        st.toast(T("sent_toast", mode=out["mode"],
                                   to=out["delivered_to"] or "data/outbox/" + out["outbox"]))
                        st.rerun()
                if b2.button(T("reject")):
                    approvals.log_event("rejected_by_owner", invoice_no=pick, buyer=row["buyer_name"],
                                        stage=int(stage), stage_label=i18n.t(f"stage_{int(stage)}"))
                    st.info(T("rejected"))

# ---------------- Buyer replies ----------------
st.subheader(T("buyer_replies"))
st.caption(T("replies_caption"))
msgs = []
if not consent.has("read_replies"):
    st.caption(T("replies_off"))
else:
    try:
        msgs, _src = inbox.fetch()
    except Exception as e:  # noqa: BLE001
        st.warning(T("inbox_error", e=e))
if not msgs:
    st.caption(T("no_replies"))


def _flag(f: str, r: dict) -> str:
    if f.startswith("Contains text"):
        return T("flag_injection")
    if f.startswith("Mentions invoices"):
        return T("flag_foreign", inv=f.split(":", 1)[1].strip().rstrip("."))
    if f.startswith("Sender is not"):
        return T("flag_unknown")
    return f


def _suggestion(r: dict) -> str:
    if r["handled"]:
        return T("handled_paid") if r["kind"] == "paid" else T("handled_hold")
    if r["kind"] == "promise":
        return T("suggest_promise", d=r["promised_date"] or T("promised_date"))
    return T("suggest_" + r["kind"])


icons = {"paid": "💰", "promise": "🤝", "dispute": "⚠️", "other": "✉️"}
for i, msg in enumerate(msgs):
    r = inbox.classify(msg, df)
    title = (f"{icons[r['kind']]} {r['buyer'] or r['from']} · {T('kind_' + r['kind'])} · "
             f"{', '.join(r['invoices']) or T('no_invoice_matched')}")
    with st.expander(title + (f"  🚩 {T('suspicious')}" if r["suspicious"] else "")
                     + (f"  ✅ {T('done')}" if r["handled"] else "")):
        for f in r["flags"]:
            st.error(_flag(f, r))
        st.markdown(f"> {r['excerpt']}")
        st.caption(_suggestion(r))
        target = r["invoices"][0] if r["invoices"] and not r["handled"] and role == "owner" else None
        if target and r["kind"] == "paid":
            c1, c2, c3 = st.columns([1, 1, 1])
            amt = c1.number_input(T("amount_credited"), min_value=0.0,
                                  value=float(r["amounts_mentioned"][0]) if r["amounts_mentioned"] else 0.0,
                                  key=f"amt{i}")
            ref = c2.text_input(T("utr"), r["payment_reference"] or "", key=f"ref{i}")
            owed = float(df.loc[df["invoice_no"].astype(str) == target, "outstanding"].iloc[0])
            if amt > owed + 1:
                c1.error(T("more_than", owed=_inr(owed)))
            if c3.button(T("record_payment"), key=f"pay{i}", disabled=amt <= 0 or amt > owed + 1):
                approvals.record_payment(target, amt, as_of.isoformat(), ref)
                approvals.log_event("payment_recorded", invoice_no=target, buyer=r["buyer"], amount=amt,
                                    reference=ref, via="dashboard")
                st.rerun()
        if target and r["kind"] in ("promise", "dispute"):
            until = r["promised_date"] if r["kind"] == "promise" else None
            label = T("hold_until", inv=target, d=until) if until else T("hold_dispute", inv=target)
            if st.button(label, key=f"hold{i}"):
                approvals.set_hold(target, until, f"{r['kind']} from buyer reply")
                approvals.log_event("hold_set", invoice_no=target, buyer=r["buyer"], until=until,
                                    reason=r["kind"], via="dashboard")
                st.rerun()

with st.expander(T("audit_log")):
    log = approvals.read_log()
    if log:
        st.dataframe(audit_table(log), hide_index=True, width="stretch")
    else:
        st.caption(T("empty"))
