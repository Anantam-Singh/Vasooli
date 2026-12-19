"""Basic phone simulator: run Vasooli by SMS on a weak network, including offline queueing and sync."""

from datetime import date

import streamlit as st

from vasooli import sms
from vasooli.config import get_settings

st.set_page_config(page_title="Basic phone · Vasooli", page_icon="📱", layout="wide")
s = get_settings()
st.title("📱 Basic phone / साधारण फ़ोन")
st.caption("What the owner does from a ₹1,000 keypad phone: plain SMS, Hindi or English words, or IVR digits. "
           "No app, no data pack.")

phones = {f"Owner (मालिक) {s.owner_phone}": s.owner_phone,
          f"Sahayak (सहायक) {s.sahayak_phone}": s.sahayak_phone,
          "Buyer: Utkal Power 9437000002": "9437000002"}
left, right = st.columns([1, 1])
with left:
    who = st.selectbox("Sending from", list(phones))
    as_of = st.date_input("As of", value=date.today())
    online = st.toggle("Network available", value=True,
                       help="Turn off to simulate no signal: messages wait in the queue and nothing is lost.")
    msg = st.text_input("SMS text", placeholder="BAKAYA, LIST, HAAN 1234, JAMA 121 50000, RUKO 115, MADAD")
    c1, c2, c3 = st.columns(3)
    if c1.button("Send SMS", type="primary", disabled=not msg.strip()):
        sms.receive(phones[who], msg.strip(), online=online, as_of=as_of.isoformat())
        st.rerun()
    if c2.button(f"Sync now ({len(sms.pending())} waiting)", disabled=not online or not sms.pending()):
        sms.process_pending(as_of.isoformat())
        st.rerun()
    if c3.button("Resend last (duplicate)", help="A phone that resends the same SMS id is ignored."):
        q = sms._read(sms.QUEUE)
        if q:
            sms.receive(q[-1]["from"], q[-1]["text"], msg_id=q[-1]["id"], online=online, as_of=as_of.isoformat())
            st.rerun()
    if sms.pending():
        st.warning(f"{len(sms.pending())} message(s) queued offline. They'll be handled in order when the network is back.")

    st.markdown("**Quick commands**")
    st.code("BAKAYA        → total owed\nLIST          → decisions with codes\nHAAN <code>   → approve and send\n"
            "NA <code>     → don't send\nJAMA 121 50000→ payment received\nRUKO 115      → hold a bill\n"
            "HAAL 115      → status\nSAHMATI       → consent\nBHASHA EN     → English", language=None)
    st.markdown("**IVR (missed-call back):** press 1 for total owed, 2 for decisions, 0 for help.")

with right:
    st.markdown("**Conversation** (newest first)")
    waiting = {p["id"] for p in sms.pending()}
    events = [(m["at"], 0, "in", m) for m in sms._read(sms.QUEUE)] + [(o["at"], 1, "out", o) for o in sms.log()]
    for _, _, kind, e in sorted(events, key=lambda x: (x[0], x[1]), reverse=True)[:16]:
        if kind == "in":
            st.markdown(f"📤 from …{e['from'][-4:]}: `{e['text']}`" + ("  ⏳ queued (no network)" if e["id"] in waiting else ""))
        else:
            st.markdown(f"📥 to …{e['to'][-4:]} · {e['segments']} SMS part(s)")
            st.text(e["text"])
    if not events:
        st.caption("No messages yet. Try BAKAYA from the owner's phone.")
