"""Data minimisation before anything leaves the device, and role-based masking.

redact(): replaces buyer names, emails, phone numbers, Udyam/GSTIN/PAN and UTRs with tokens before text
goes to an AI model, and restore() puts them back in the reply. The model only ever sees amounts, dates
and section numbers it needs to word the message.
mask_for(): what a sahayak (assisted mode) or officer sees.
"""

from __future__ import annotations

import re

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("UDYAM", re.compile(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", re.I)),
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[- ]?)?[6-9]\d{9}(?!\d)")),
    ("UTR", re.compile(r"\b[A-Z]{4}[A-Z0-9]{8,18}\b")),
]


def redact(text: str, names: list[str] | None = None) -> tuple[str, dict]:
    """Return (redacted_text, mapping token->original)."""
    mapping: dict[str, str] = {}

    def token(kind: str, value: str) -> str:
        for t, v in mapping.items():
            if v == value:
                return t
        t = f"[{kind}_{sum(1 for k in mapping if k.startswith('[' + kind)) + 1}]"
        mapping[t] = value
        return t

    for n in sorted({n for n in (names or []) if n}, key=len, reverse=True):
        text = re.sub(re.escape(n), lambda m: token("PARTY", m.group(0)), text)
    for kind, pat in PATTERNS:
        text = pat.sub(lambda m, k=kind: token(k, m.group(0)), text)
    return text, mapping


def restore(text: str, mapping: dict) -> str:
    for t, v in mapping.items():
        text = text.replace(t, v)
    return text


def mask_phone(p: str) -> str:
    p = str(p or "")
    return ("*" * max(len(p) - 4, 0) + p[-4:]) if p else ""


def mask_email(e: str) -> str:
    e = str(e or "")
    if "@" not in e:
        return e
    user, dom = e.split("@", 1)
    return user[:1] + "***@" + dom


def mask_for(role: str, row: dict) -> dict:
    """Copy of an invoice row as `role` may see it."""
    r = dict(row)
    if role == "owner":
        return r
    r["buyer_phone"] = mask_phone(r.get("buyer_phone", ""))
    r["buyer_email"] = mask_email(r.get("buyer_email", ""))
    r.pop("notes", None)
    return r
