"""Failure drills: trigger each failure for real (in a sandbox) and show how Vasooli handles it."""

import streamlit as st

from vasooli import drills
from vasooli.ui import T

st.title("🧯 " + T("drills_title"))
st.caption(T("drills_caption"))

if st.button(T("run_drills"), type="primary"):
    st.session_state["drill_results"] = drills.run_all()

res = st.session_state.get("drill_results")
if res:
    passed = sum(r["passed"] for r in res)
    (st.success if passed == len(res) else st.error)(
        T("drills_summary", p=passed, n=len(res), ms=sum(r["ms"] for r in res)))
    for r in res:
        with st.container(border=True):
            st.markdown(f"{T('passed') if r['passed'] else T('failed')} &nbsp; **{T('dr_' + r['key'])}**")
            st.markdown(T("col_response") + ": " + T("dr_" + r["key"] + "_r"))
            st.caption(f"{T('col_evidence')}: `{r['evidence']}` · {r['ms']} ms")
