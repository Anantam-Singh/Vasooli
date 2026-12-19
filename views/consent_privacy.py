"""Consent and privacy: notice, consent per purpose, data inventory, your rights (download, complain, erase)."""

import json

import pandas as pd
import streamlit as st

from vasooli import consent
from vasooli.ui import T, lang

L = lang()
st.title("🔒 " + T("consent_title"))
st.caption(T("consent_caption"))

with st.expander("📄 " + T("notice_title", v=consent.NOTICE_VERSION)):
    st.markdown(consent.notice(L))

status = consent.status()
for key in consent.PURPOSES:
    c1, c2 = st.columns([5, 1])
    on = status[key]["granted"]
    when = T("given_at", at=status[key]["at"], channel=status[key]["channel"]) if status[key].get("at") else ""
    c1.markdown(f"**{T('purpose_' + key)}**  \n<small>{T('given') if on else T('off')}{when}</small>",
                unsafe_allow_html=True)
    new = c2.toggle(T("on"), value=on, key=f"t_{key}")
    if new != on:
        (consent.grant if new else consent.withdraw)(key, channel="consent page")
        st.rerun()

st.subheader(T("what_kept"))
inventory = [  # same rows as consent.DATA_INVENTORY, in the chosen language
    ("inv_bills_f", "inv_bills_w", "inv_bills_s", "kept_erase"),
    ("inv_accept_f", "inv_accept_w", "who_owner_sahayak_officer", "kept_erase"),
    ("inv_buyer_f", "inv_buyer_w", "who_owner_sahayak_officer", "kept_no_ai"),
    ("inv_contact_f", "inv_contact_w", "inv_contact_s", "kept_no_ai"),
    ("inv_udyam_f", "inv_udyam_w", "who_owner_officer", "kept_erase"),
    ("inv_log_f", "inv_log_w", "who_owner_officer", "kept_log"),
    ("inv_notes_f", "inv_notes_w", "who_owner", "kept_notes"),
]
st.dataframe(pd.DataFrame([{T("col_field"): T(f), T("col_why"): T(w), T("col_who"): T(s), T("col_kept"): T(k)}
                           for f, w, s, k in inventory]), hide_index=True, width="stretch")

st.subheader(T("who_sees_what"))
for k in ("role_owner_d", "role_sahayak_d", "role_officer_d", "role_ai_d"):
    st.markdown("- " + T(k))

with st.expander(T("consent_history")):
    h = consent.history()
    if h:
        st.dataframe(pd.DataFrame([{T("col_time"): x.get("at"), T("col_event"): {"grant": T("given"), "withdraw": T("off")}.get(x.get("action"), x.get("action")),
                                    T("col_details"): " · ".join(str(x[k]) for k in ("purpose", "channel", "by")
                                                                 if x.get(k))} for x in h]),
                     hide_index=True, width="stretch")
    else:
        st.caption(T("empty"))

st.subheader(T("your_rights"))
r1, r2 = st.columns(2)
with r1:
    st.markdown(T("see_data"))
    st.caption(T("see_data_d"))
    st.download_button(T("download_data"), json.dumps(consent.export_my_data(), indent=2, ensure_ascii=False),
                       file_name="vasooli_my_data.json", mime="application/json")
with r2:
    st.markdown(T("complaint_h"))
    st.caption(T("complaint_d", target=consent.GRIEVANCE_TARGET_DAYS, limit=consent.GRIEVANCE_LIMIT_DAYS))
    kind = st.radio(T("type"), ["complaint", "correction"], horizontal=True, key="g_kind", format_func=T)
    gtext = st.text_area(T("your_message"), key="g_text", max_chars=500)
    if st.button(T("submit"), disabled=not gtext.strip()):
        g = consent.raise_grievance(gtext, channel="consent page", kind=kind)
        st.success(T("registered", gid=g["id"], by=g["target_by"]))
gs = consent.list_grievances()
if gs:
    st.dataframe(pd.DataFrame([{
        T("col_id"): g["id"], T("col_kind"): T(g["kind"]), T("col_text"): g["text"], T("col_raised"): g["raised_at"],
        T("col_target"): g["target_by"], T("col_limit"): g["must_close_by"], T("col_status"): T("status_" + g["status"]),
        T("col_reply"): g["reply"] or "", T("col_overdue"): T("yes") if g["overdue"] else T("no")} for g in gs]),
        hide_index=True, width="stretch")
    with st.expander(T("officer_close")):
        open_ids = [g["id"] for g in gs if g["status"] == "open"]
        if open_ids:
            gid = st.selectbox(T("complaint"), open_ids)
            reply = st.text_input(T("reply_to_person"))
            if st.button(T("close_reply"), disabled=not reply.strip()):
                consent.resolve_grievance(gid, reply)
                st.rerun()
        else:
            st.caption(T("no_open"))

st.subheader(T("delete_h"))
st.caption(T("delete_d"))
typed = st.text_input(T("type_delete"))
if st.button(T("delete_btn"), type="primary", disabled=typed.strip() != "DELETE"):
    receipt = consent.erase_all()
    st.success(T("deleted", what=", ".join(receipt["removed"]) or T("nothing_stored")))
