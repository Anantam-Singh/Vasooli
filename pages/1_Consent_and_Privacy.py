"""Consent & Privacy: see, give and withdraw consent per purpose; what data is kept; erase everything."""

import pandas as pd
import streamlit as st

from vasooli import consent

st.set_page_config(page_title="Consent & Privacy · Vasooli", page_icon="🔒", layout="wide")
st.title("🔒 Consent & Privacy / सहमति और निजता")
st.caption("Withdrawing is as easy as giving. Each switch takes effect immediately, on the dashboard, "
           "the agent and SMS alike. Also by SMS from your phone: `SAHMATI AI NA`.")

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
    st.dataframe(pd.DataFrame(h), hide_index=True, width="stretch") if h else st.caption("Empty.")

st.subheader("Delete my data / मेरा डेटा मिटाएँ")
st.caption("Deletes Vasooli's memory, messages, audit log, case packs and SMS records, and turns all consent "
           "off. Your own ledger file is not touched. This cannot be undone.")
typed = st.text_input("Type DELETE to confirm")
if st.button("Delete everything", type="primary", disabled=typed.strip() != "DELETE"):
    receipt = consent.erase_all()
    st.success(f"Deleted: {', '.join(receipt['removed']) or 'nothing stored'}. {receipt['note']}")
