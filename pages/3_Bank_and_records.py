"""Bank & records: Account Aggregator payment matching, GST proof of acceptance, and the audit chain."""

from datetime import date

import pandas as pd
import streamlit as st

from vasooli import approvals, consent, interop
from vasooli.escalation import _inr
from vasooli import mcp_server as m

st.set_page_config(page_title="Bank & records · Vasooli", page_icon="🏦", layout="wide")
st.title("🏦 Bank & records / बैंक और रिकॉर्ड")
st.caption("Facts pulled from other systems instead of asking you for papers. Prototype uses synthetic "
           "mock responses (data/mock_apis/).")
as_of = st.date_input("As of", value=date.today()).isoformat()

st.subheader("Payments in your bank account (Account Aggregator)")
if not consent.has("bank_link"):
    st.info("Bank link is off. Turn on 'Check your bank statement' in Consent & Privacy to use this.")
else:
    try:
        r = m.bank_reconcile(as_of)
    except consent.ConsentMissing as e:
        r = {"ok": False, "error": str(e)}
    if not r["ok"]:
        st.warning(r["error"])
    else:
        for i, c in enumerate(r["credits"]):
            cols = st.columns([3, 2, 2])
            cols[0].markdown(f"**{_inr(c['amount'])}** · {c['date']} · {c['mode']}  \n`{c['narration']}`")
            if c["match"]:
                cols[1].success(f"Matches {c['match']['invoice_no']} ({c['match']['confidence']})")
                already = any(p.get("ref") == c["reference"]
                              for p in approvals.load_state()["payments"].get(c["match"]["invoice_no"], []))
                if already:
                    cols[2].caption("Recorded ✅")
                elif cols[2].button("Record this payment", key=f"rec{i}"):
                    m.record_payment(c["match"]["invoice_no"], min(c["amount"], c["match"]["outstanding"]),
                                     c["date"], c["reference"], as_of)
                    st.rerun()
            else:
                cols[1].caption("No open invoice matches")

st.subheader("Proof of acceptance (GST e-invoice / e-way bill)")
rows = [interop.acceptance_proof(i) for i in ["SSF/26-27/101", "SSF/26-27/115", "SSF/26-27/121", "SSF/26-27/146"]]
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.subheader("Audit trail")
v = approvals.verify_log()
if v["ok"]:
    st.success(f"Tamper check passed: {v['entries']} entries, each linked to the one before by a SHA-256 hash.")
else:
    st.error(f"Tamper check FAILED at line {v['broken_at_line']}: the log was edited after the fact.")
log = approvals.read_log(200)
if log:
    st.dataframe(pd.DataFrame(log).drop(columns=["prev", "hash"], errors="ignore"), hide_index=True, width="stretch")
