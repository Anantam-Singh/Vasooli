"""Shared helpers for the dashboard pages: the chosen language and translated tables."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from . import i18n
from .config import get_settings


def lang() -> str:
    """The language picked in the sidebar (same on every page)."""
    return st.session_state.get("ui_lang") or get_settings().ui_lang


def T(key: str, **kw) -> str:
    return i18n.t(key, lang(), **kw)


def stage_name(stage: int) -> str:
    return T(f"stage_{int(stage)}")


def audit_table(log: list[dict]) -> pd.DataFrame:
    """Decision record: time, event in the chosen language, and the remaining facts as one line."""
    skip = {"ts", "event", "prev", "hash", "stage_label"}
    rows = [{T("col_time"): e.get("ts", ""), T("col_event"): i18n.event(e.get("event", ""), lang()),
             T("col_details"): " · ".join(f"{v}" for k, v in e.items() if k not in skip and v not in (None, "", []))}
            for e in log]
    return pd.DataFrame(rows)
