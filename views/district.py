"""District view (DIC officer): totals across a synthetic Khordha portfolio, peak-day load and running cost."""

from datetime import date

import pandas as pd
import streamlit as st

from vasooli import district, i18n
from vasooli.config import get_settings
from vasooli.escalation import _inr
from vasooli.ui import T, lang

L = lang()
N = 200
st.title("🗺️ " + T("district_title"))
st.caption(T("district_caption", n=N, k=district.K_MIN))


@st.cache_data(show_spinner=False)
def _portfolio(n: int, as_of: str, rate: float):
    return district.assess_portfolio(district.generate(n, date.fromisoformat(as_of)), date.fromisoformat(as_of), rate)


r = _portfolio(N, "2026-12-19", get_settings().bank_rate_pct)
c1, c2 = st.columns(2)
c3, c4 = st.columns(2)
c1.metric(T("enterprises_n"), f"{r['with_overdue']} / {r['enterprises']}")
c2.metric(T("d_stuck"), _inr(r["principal"]))
c3.metric(T("d_interest"), _inr(r["interest"]))
c4.metric(T("d_odr"), _inr(r["odr_ready"]))

st.subheader(T("by_block"))
b = r["blocks"]
st.dataframe(pd.DataFrame({T("col_block"): b["block"], T("enterprises_n"): b["enterprises"],
                           T("col_with_overdue"): b["with_overdue"], T("d_stuck"): b["principal"].map(_inr),
                           T("d_odr"): b["odr_ready"].map(_inr)}), hide_index=True, width="stretch")
st.subheader(T("by_buyer_type"))
t = r["buyer_types"]
st.dataframe(pd.DataFrame({
    T("col_buyer_type"): t["buyer_type"].map(lambda x: T("bt_" + x) if "bt_" + x in i18n.S else x),
    T("enterprises_n"): t["enterprises"], T("col_avg_late"): t["days_late"].round(0).astype(int),
    T("col_amount"): t["amount"].map(_inr)}), hide_index=True, width="stretch")

st.subheader(T("peak_h"))
st.markdown(T("peak_assess", inv=f"{r['invoices']:,}", n=r["enterprises"], s=f"{r['seconds']:.1f}",
              rate=f"{r['invoices_per_sec']:,.0f}"))
burst_n = 120
if st.button(T("run_burst", n=burst_n)):
    st.session_state["burst"] = district.sms_burst(burst_n)
if "burst" in st.session_state:
    b = st.session_state["burst"]
    st.success(T("burst_result", n=b["messages"], s=f"{b['seconds']:.1f}", rate=f"{b['per_sec']:.0f}",
                 ms=f"{b['store_ms_each']:.1f}", hour=f"{b['per_sec'] * 3600:,.0f}"))

st.subheader(T("cost_h"))
c = district.monthly_cost(N)
st.markdown(T("cost_line", n=N, lo=f"{c['sms_low']:,.0f}", hi=f"{c['sms_high']:,.0f}", srv=f"{c['server']:,}",
              plo=f"{c['per_enterprise_low']:.1f}", phi=f"{c['per_enterprise_high']:.1f}"))

st.subheader(T("rollout_h"))
st.markdown(T("rollout"))
