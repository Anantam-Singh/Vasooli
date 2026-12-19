"""MSMED Act, 2006 sections Vasooli relies on, in plain-English paraphrase, plus a small keyword search.

The agent cites from here instead of from memory, so a message never names a section that doesn't
say what the message claims. Paraphrases of the principal Act, not the official text; check the
MSMED (Amendment) Act, 2026 before relying on them. Official text: India Code (SOURCE below).
"""

from __future__ import annotations

import re

SOURCE = ("India Code, https://www.indiacode.nic.in: The Micro, Small and Medium Enterprises Development Act, 2006 "
          "(Act 27 of 2006)")
CAVEAT = ("Paraphrase of the MSMED Act, 2006 for orientation, not legal advice. "
          "Confirm against the official text and the 2026 amendment before relying on it.")

SECTIONS = [
    {"id": "2(b)", "title": "Appointed day",
     "text": "The appointed day is the day after 15 days from the buyer's acceptance (or deemed acceptance) "
             "of the goods or services. It applies when there is no written agreement on when to pay.",
     "used_for": "due date when no credit period is agreed", "keys": "appointed day 15 days no agreement acceptance due"},
    {"id": "2(n)", "title": "Supplier",
     "text": "A supplier is a micro or small enterprise that has filed its memorandum (now Udyam registration). "
             "Medium enterprises are not suppliers for the delayed-payment chapter.",
     "used_for": "who can claim", "keys": "supplier micro small medium udyam registration covered eligible who"},
    {"id": "15", "title": "Liability of buyer to make payment",
     "text": "The buyer must pay on or before the date agreed in writing, and that agreed period cannot exceed "
             "45 days from acceptance or deemed acceptance. With no agreement, payment is due before the "
             "appointed day.",
     "used_for": "due date and the 45-day cap", "keys": "due date 45 days credit period agreed payment buyer liable cap"},
    {"id": "16", "title": "Date from which and rate at which interest is payable",
     "text": "If the buyer fails to pay as section 15 requires, the buyer must pay compound interest with "
             "monthly rests on the amount, from the appointed day or the agreed date, at three times the bank "
             "rate notified by the Reserve Bank. This applies notwithstanding anything in any agreement or law.",
     "used_for": "interest claim", "keys": "interest compound monthly rests three times bank rate rbi rate late"},
    {"id": "17", "title": "Recovery of amount due",
     "text": "For goods supplied or services rendered, the buyer is liable to pay the amount with interest "
             "under section 16.",
     "used_for": "principal plus interest is owed", "keys": "recovery amount due liable pay principal with interest"},
    {"id": "18", "title": "Reference to Micro and Small Enterprises Facilitation Council",
     "text": "Either party may refer a dispute over amounts due under section 17 to the Micro and Small "
             "Enterprises Facilitation Council, which conducts conciliation and, if that fails, arbitration, "
             "and should decide within 90 days of the reference.",
     "used_for": "where the case goes (now filed through the MSME ODR portal)",
     "keys": "council facilitation msefc reference dispute conciliation arbitration 90 days odr samadhaan file case"},
    {"id": "19", "title": "Application for setting aside award",
     "text": "A buyer who challenges a Council award, decree or order in court must first deposit 75% of the "
             "amount awarded.",
     "used_for": "why awards are hard to stall", "keys": "set aside award challenge appeal deposit 75 percent court"},
    {"id": "22", "title": "Requirement to specify unpaid amount with interest in annual statement",
     "text": "A buyer who must have its accounts audited has to disclose, in its annual accounts, the unpaid "
             "principal and interest owed to micro and small suppliers.",
     "used_for": "pressure point for audited buyers", "keys": "annual accounts audit disclose disclosure statement unpaid"},
    {"id": "23", "title": "Interest not to be allowed as deduction from income",
     "text": "Interest the buyer pays or owes under this Act is not allowed as a deduction when computing "
             "the buyer's taxable income.",
     "used_for": "pressure point: the interest costs the buyer after tax too",
     "keys": "tax deduction income tax disallowed deduct interest not allowed"},
    {"id": "24", "title": "Overriding effect",
     "text": "Sections 15 to 23 have effect notwithstanding anything inconsistent in any other law.",
     "used_for": "contract terms can't waive the interest", "keys": "override overriding notwithstanding contract waive"},
    # ---- Added by later law (summaries from published commentary; confirm commencement before relying) ----
    {"id": "18(3A)", "cite": "s.18(3A) (MSMED Amendment Act, 2026)", "title": "90-day limit for mediation",
     "text": "Inserted by the MSMED (Amendment) Act, 2026: mediation of a reference made to the Facilitation "
             "Council has to be completed within 90 days from the date of reference.",
     "used_for": "deadline to track after filing on the MSME ODR portal",
     "keys": "mediation 90 days deadline amendment 2026 timeline filed file filing after long take reference odr track"},
    {"id": "TReDS", "cite": "TReDS mandate (MSMED Amendment Act, 2026)", "title": "CPSE buyers settle through TReDS",
     "text": "Central Public Sector Enterprises must settle invoices of micro and small enterprises through an "
             "RBI-authorised Trade Receivables Discounting System (TReDS) platform (Ministry notification of "
             "30 June 2026, written into the Act by the 2026 amendment once commenced).",
     "used_for": "CPSE buyers: ask for settlement on TReDS; the supplier can get paid early",
     "keys": "treds cpse psu public sector discounting rxil m1xchange invoicemart"},
    {"id": "IT37", "cite": "s.37(2)(g) Income-tax Act, 2025 (earlier s.43B(h), 1961 Act)",
     "title": "Late payments to micro/small enterprises deductible only when paid",
     "text": "A buyer that pays a micro or small enterprise later than the MSMED Act time limit (45 days with a "
             "written agreement, 15 days without) can deduct that expense only in the year it actually pays, not "
             "the year it was incurred. In force under the Income-tax Act, 2025 from 1 April 2026.",
     "used_for": "pressure point: paying late raises the buyer's tax for the year",
     "keys": "43b 43bh 37 2 g income-tax act 2025 disallowed until paid 45 day rule expense"},
]

_BY_ID = {s["id"]: s for s in SECTIONS}
STAGE_SECTIONS = {1: [], 2: ["15", "16", "IT37"], 3: ["15", "16", "17", "18"], 4: ["15", "16", "17", "18", "18(3A)", "19"]}


def section(sec_id: str) -> dict:
    key = sec_id.strip().removeprefix("s.").removeprefix("section").strip()
    return _BY_ID.get(key) or _BY_ID[key.lower()]


def search(question: str, k: int = 3) -> list[dict]:
    """Rank sections by keyword overlap with the question. A section number in the question wins."""
    q = question.lower()
    hits = {m for m in re.findall(r"(?:s\.|section)\s*(\d+(?:\(\w+\))?)", q) if m in _BY_ID}
    words = set(re.findall(r"[a-z0-9]+", q))
    scored = []
    for s in SECTIONS:
        score = 10 if s["id"] in hits else 0
        score += len(words & set((s["keys"] + " " + s["title"].lower()).split()))
        if score:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    return [_public(s) for _, s in scored[:k]]


def for_stage(stage: int) -> list[dict]:
    return [_public(_BY_ID[i]) for i in STAGE_SECTIONS.get(int(stage), [])]


def _public(s: dict) -> dict:
    return {"section": s.get("cite", f"s.{s['id']}"), "title": s["title"], "says": s["text"], "used_for": s["used_for"]}
