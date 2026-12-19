"""Bank and records: Account Aggregator payment matching, GST proof of acceptance, and the decision record."""

from datetime import date

import pandas as pd
import streamlit as st

from vasooli import approvals, consent, interop
from vasooli import mcp_server as m
from vasooli.escalation import _inr
from vasooli.ui import T, audit_table

st.title("🏦 " + T("bank_title"))
st.caption(T("bank_caption"))
as_of = st.date_input(T("as_of"), value=date.today()).isoformat()

st.subheader(T("bank_credits"))
if not consent.has("bank_link"):
    st.info(T("bank_off"))
else:
    try:
        r = m.bank_reconcile(as_of)
    except consent.ConsentMissing:
        r = {"ok": False, "error": T("bank_off")}
    if not r["ok"]:
        st.warning(r["error"])
    else:
        for i, c in enumerate(r["credits"]):
            cols = st.columns([3, 2, 2])
            cols[0].markdown(f"**{_inr(c['amount'])}** · {c['date']} · {c['mode']}  \n`{c['narration']}`")
            if c["match"]:
                cols[1].success(T("matches", inv=c["match"]["invoice_no"], conf=T("conf_" + c["match"]["confidence"])))
                already = any(p.get("ref") == c["reference"]
                              for p in approvals.load_state()["payments"].get(c["match"]["invoice_no"], []))
                if already:
                    cols[2].caption(T("recorded"))
                elif cols[2].button(T("record_this"), key=f"rec{i}"):
                    m.record_payment(c["match"]["invoice_no"], min(c["amount"], c["match"]["outstanding"]),
                                     c["date"], c["reference"], as_of)
                    st.rerun()
            else:
                cols[1].caption(T("no_match"))

st.subheader(T("proof_h"))
proofs = [p for p in (interop.acceptance_proof(i) for i in
                      ["SSF/26-27/101", "SSF/26-27/115", "SSF/26-27/121", "SSF/26-27/146"]) if p["ok"]]
if proofs:
    st.dataframe(pd.DataFrame([{T("col_invoice"): p["invoice_no"], T("col_irn"): p["irn"],
                                T("col_delivered"): p["eway_bill_delivered_on"], T("col_source"): p["source"]}
                               for p in proofs]), hide_index=True, width="stretch")
else:
    st.caption(T("no_proof"))

st.subheader(T("audit_h"))
v = approvals.verify_log()
if v["ok"]:
    st.success(T("chain_ok", n=v["entries"]))
else:
    st.error(T("chain_bad", line=v["broken_at_line"]))
log = approvals.read_log(200)
if log:
    st.dataframe(audit_table(log), hide_index=True, width="stretch")
