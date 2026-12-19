"""Basic phone: run Vasooli by SMS on a weak network (offline queue and sync), or by a voice call (IVR)."""

from datetime import date

import streamlit as st

from vasooli import ivr, sms
from vasooli.config import get_settings
from vasooli.ui import T, lang

L = lang()
s = get_settings()
ss = st.session_state
st.title("📱 " + T("phone_title"))
st.caption(T("phone_caption"))

phones = {T("phone_owner", p=s.owner_phone): s.owner_phone, T("phone_sahayak", p=s.sahayak_phone): s.sahayak_phone,
          T("phone_buyer", p="9437000002"): "9437000002"}
as_of = st.date_input(T("as_of"), value=date.today())
tab_call, tab_sms = st.tabs(["📞 " + T("tab_call"), "💬 " + T("tab_sms")])

# ---------------- voice call ----------------
with tab_call:
    st.caption(T("call_caption"))
    left, right = st.columns([1, 1])
    with left:
        who = st.selectbox(T("calling_from"), list(phones), key="call_who")
        c1, c2 = st.columns(2)
        if c1.button(T("call_btn"), type="primary"):
            ss.call = ivr.new_call(phones[who])
            ss.call_turns = [("", ivr.start(ss.call))]
        if c2.button(T("hang_up"), disabled="call" not in ss):
            ss.pop("call", None)
            ss.pop("call_turns", None)
        live = "call" in ss and not ss.call["ended"]
        st.markdown(f"**{T('keypad')}**")
        for keys in (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("*", "0", "#")):
            kc = st.columns(3)
            for k, col in zip(keys, kc):
                if col.button(k, key=f"key_{k}", disabled=not live, width="stretch"):
                    ss.call_turns.append((k, ivr.press(ss.call, k, as_of.isoformat())))
        st.caption(T("keys_help"))
        if live and ss.call["state"] == "code":
            st.info(T("entering_code", d="•" * len(ss.call["digits"]) or "—"))
    with right:
        if "call" not in ss:
            st.caption(T("call_not_started"))
        else:
            turns = ss.call_turns
            last_key, last_clips = turns[-1]
            if last_clips:
                a = ivr.audio(last_clips, L)
                if a:   # a fresh container per turn, so the same prompt plays again if repeated
                    with st.container(key=f"ivr_audio_{len(turns)}"):
                        st.audio(a[0], format=a[1], autoplay=True)
                else:
                    st.caption(T("no_audio"))
            for k, clips in reversed(turns[-8:]):
                if clips:
                    st.markdown(f"🔊 **{T('vasooli_says')}:** {ivr.transcript(clips, L)}")
                if k:
                    st.caption("☎️ " + T("you_pressed", k=k))
            if ss.call["ended"]:
                st.caption(T("call_ended"))

# ---------------- SMS ----------------
with tab_sms:
    left, right = st.columns([1, 1])
    with left:
        sender = st.selectbox(T("sending_from"), list(phones), key="sms_who")
        online = st.toggle(T("network"), value=True, help=T("network_help"))
        msg = st.text_input(T("sms_text"), placeholder="BAKAYA, LIST, HAAN 1234, JAMA 121 50000, RUKO 115, MADAD")
        c1, c2, c3 = st.columns(3)
        if c1.button(T("send_sms"), type="primary", disabled=not msg.strip()):
            sms.receive(phones[sender], msg.strip(), online=online, as_of=as_of.isoformat())
            st.rerun()
        if c2.button(T("sync_now", n=len(sms.pending())), disabled=not online or not sms.pending()):
            sms.process_pending(as_of.isoformat())
            st.rerun()
        if c3.button(T("resend"), help=T("resend_help")):
            q = sms._read(sms.QUEUE)
            if q:
                sms.receive(q[-1]["from"], q[-1]["text"], msg_id=q[-1]["id"], online=online, as_of=as_of.isoformat())
                st.rerun()
        if sms.pending():
            st.warning(T("queued", n=len(sms.pending())))
        st.markdown(f"**{T('quick_commands')}**")
        st.code(T("cmd_list"), language=None)
        st.caption(T("sms_reply_lang"))

    with right:
        st.markdown(f"**{T('conversation')}**")
        waiting = {p["id"] for p in sms.pending()}
        events = [(e["at"], 0, "in", e) for e in sms._read(sms.QUEUE)] + [(o["at"], 1, "out", o) for o in sms.log()]
        for _, _, kind, e in sorted(events, key=lambda x: (x[0], x[1]), reverse=True)[:16]:
            if kind == "in":
                st.markdown(f"📤 {T('from_phone', p=e['from'][-4:])}: `{e['text']}`"
                            + (T("queued_mark") if e["id"] in waiting else ""))
            else:
                st.markdown(f"📥 {T('to_phone', p=e['to'][-4:], n=e['segments'])}")
                st.text(e["text"])
        if not events:
            st.caption(T("no_messages"))
