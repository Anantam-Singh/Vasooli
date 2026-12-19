"""Vasooli, AI for Bharat edition. Run: streamlit run app.py

One language picker in the sidebar applies to every page, so the screen shows only that language.
Pages live in views/: dues and reminders, consent and privacy, basic phone (SMS and voice call), bank and records.
"""

import streamlit as st

from vasooli import i18n
from vasooli.config import get_settings

st.set_page_config(page_title="Vasooli", page_icon="₹", layout="wide")

if "ui_lang" not in st.session_state:   # first load: language from the address (?lang=or), else settings
    q = st.query_params.get("lang")
    st.session_state["ui_lang"] = q if q in i18n.LANGS else get_settings().ui_lang
with st.sidebar:
    # Each option is written in its own script, so anyone can find their language whatever is shown now.
    lang = st.radio("🌐 " + i18n.t("language", st.session_state["ui_lang"]), i18n.LANGS, key="ui_lang",
                    horizontal=True, format_func=i18n.LANG_NAME.get)
st.query_params["lang"] = lang   # survives a reload or a shared link

pages = [
    st.Page("views/home.py", title=i18n.t("nav_home", lang), icon="💰", default=True),
    st.Page("views/consent_privacy.py", title=i18n.t("nav_consent", lang), icon="🔒", url_path="consent"),
    st.Page("views/basic_phone.py", title=i18n.t("nav_phone", lang), icon="📱", url_path="phone"),
    st.Page("views/bank_records.py", title=i18n.t("nav_bank", lang), icon="🏦", url_path="bank"),
    st.Page("views/district.py", title=i18n.t("nav_district", lang), icon="🗺️", url_path="district"),
    st.Page("views/drills.py", title=i18n.t("nav_drills", lang), icon="🧯", url_path="drills"),
]
st.navigation(pages).run()
