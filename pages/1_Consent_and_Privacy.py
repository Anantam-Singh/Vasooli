"""Consent & Privacy: notice, consent per purpose, data inventory, your rights (download, complain, erase)."""

import json

import pandas as pd
import streamlit as st

from vasooli import consent

st.set_page_config(page_title="Consent & Privacy · Vasooli", page_icon="🔒", layout="wide")
st.title("🔒 Consent & Privacy / सहमति और निजता")
st.caption("Withdrawing is as easy as giving. Each switch takes effect immediately, on the dashboard, "
           "the agent and SMS alike. Also by SMS from your phone: `SAHMATI AI NA`.")

with st.expander(f"📄 Privacy notice (version {consent.NOTICE_VERSION}) / निजता सूचना / ଗୋପନୀୟତା ସୂଚନା"):
    lang = st.radio("Language", ["en", "hi", "or"], horizontal=True, key="notice_lang",
                    format_func={"en": "English", "hi": "हिन्दी", "or": "ଓଡ଼ିଆ"}.get)
    st.markdown(consent.notice(lang))

status = consent.status()
for key, text in consent.PURPOSES.items():
    c1, c2 = st.columns([5, 1])
    on = status[key]["granted"]
    c1.markdown(f"**{text}**  \n{consent.PURPOSES_HI[key]}  \n"
                f"<small>{'Given' if on else 'Off'}"
                f"{' · ' + status[key]['at'] + ' via ' + status[key]['channel'] if status[key].get('at') else ''}</small>",
                unsafe_allow_html=True)
    new = c2.toggle("On", value=on, key=f"t_{key}")
    if new != on:
        (consent.grant if new else consent.withdraw)(key, channel="consent page")
        st.rerun()

st.subheader("What Vasooli keeps, and why / कौन-सी जानकारी, क्यों")
st.dataframe(pd.DataFrame(consent.DATA_INVENTORY), hide_index=True, width="stretch")

st.subheader("Who can see what / कौन क्या देख सकता है")
for r, d in consent.ROLES.items():
    st.markdown(f"- **{r}**: {d}")
st.markdown("- **AI model**: only amounts, dates and section numbers. Names, phone numbers, emails, Udyam/GSTIN "
            "and payment references are replaced with tokens before anything is sent, and only if AI drafting is on.")

with st.expander("Consent history"):
    h = consent.history()
    if h:
        st.dataframe(pd.DataFrame(h), hide_index=True, width="stretch")
    else:
        st.caption("Empty.")

st.subheader("Your rights / आपके अधिकार")
r1, r2 = st.columns(2)
with r1:
    st.markdown("**See and download your data / अपना डेटा देखें**")
    st.caption("Everything Vasooli holds about your business, as one file.")
    st.download_button("Download my data (.json)", json.dumps(consent.export_my_data(), indent=2, ensure_ascii=False),
                       file_name="vasooli_my_data.json", mime="application/json")
with r2:
    st.markdown("**Complaint or correction / शिकायत या सुधार**")
    st.caption(f"We reply within {consent.GRIEVANCE_TARGET_DAYS} days, never later than "
               f"{consent.GRIEVANCE_LIMIT_DAYS} (DPDP Rules 2025). Also by SMS: `SHIKAYAT <your message>`.")
    kind = st.radio("Type", ["complaint", "correction"], horizontal=True, key="g_kind",
                    format_func={"complaint": "Complaint / शिकायत", "correction": "Correct my data / सुधार"}.get)
    gtext = st.text_area("Your message", key="g_text", max_chars=500)
    if st.button("Submit", disabled=not gtext.strip()):
        g = consent.raise_grievance(gtext, channel="consent page", kind=kind)
        st.success(f"Registered {g['id']}. Reply by {g['target_by']}.")
gs = consent.list_grievances()
if gs:
    st.dataframe(pd.DataFrame(gs)[["id", "kind", "text", "raised_at", "target_by", "must_close_by", "status",
                                   "reply", "overdue"]], hide_index=True, width="stretch")
    with st.expander("Grievance officer: reply and close"):
        open_ids = [g["id"] for g in gs if g["status"] == "open"]
        if open_ids:
            gid = st.selectbox("Complaint", open_ids)
            reply = st.text_input("Reply to the person")
            if st.button("Close with this reply", disabled=not reply.strip()):
                consent.resolve_grievance(gid, reply)
                st.rerun()
        else:
            st.caption("No open complaints.")

st.subheader("Delete my data / मेरा डेटा मिटाएँ")
st.caption("Deletes Vasooli's memory, messages, audit log, case packs and SMS records, and turns all consent "
           "off. Your own ledger file is not touched. This cannot be undone.")
typed = st.text_input("Type DELETE to confirm")
if st.button("Delete everything", type="primary", disabled=typed.strip() != "DELETE"):
    receipt = consent.erase_all()
    st.success(f"Deleted: {', '.join(receipt['removed']) or 'nothing stored'}. {receipt['note']}")
