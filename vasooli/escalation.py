"""Escalation ladder, approval-gate policy and message drafting."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from urllib.parse import quote, urlencode

from . import consent, llm, privacy
from .config import Settings


class Stage(IntEnum):
    NONE = 0
    GENTLE = 1        # polite reminder
    FIRM = 2          # cites MSMED Act and the interest owed
    LEGAL_NOTICE = 3  # formal notice before ODR filing
    ODR_PACK = 4      # agent prepares the case; the owner files it


STAGE_LABEL = {
    Stage.GENTLE: "Gentle reminder",
    Stage.FIRM: "Firm reminder (interest claim)",
    Stage.LEGAL_NOTICE: "Legal notice",
    Stage.ODR_PACK: "ODR / Samadhaan case pack",
}

# Days overdue at which each stage becomes due.
THRESHOLDS = [(1, Stage.GENTLE), (15, Stage.FIRM), (30, Stage.LEGAL_NOTICE), (45, Stage.ODR_PACK)]
# Minimum gap between two reminders on one invoice, so the buyer has time to respond.
COOLDOWN_DAYS = 7


@dataclass(frozen=True)
class Gate:
    needs_approval: bool
    needs_typed_confirm: bool
    agent_may_execute: bool
    reason: str


def gate_for(stage: Stage, s: Settings) -> Gate:
    if stage == Stage.GENTLE:
        return Gate(not s.auto_send_gentle, False, True,
                    "Low-risk nudge. Sent automatically only if the owner turned on auto-send.")
    if stage == Stage.FIRM:
        return Gate(True, False, True, "Puts a money claim in writing to a customer.")
    if stage == Stage.LEGAL_NOTICE:
        return Gate(True, True, True, "Can end the business relationship. Owner must type the buyer's name.")
    return Gate(True, True, False, "Legal proceeding under the owner's login. Vasooli only prepares the pack.")


def next_stage(days_late: int, last_sent: int) -> Stage:
    target = Stage.NONE
    for days, stage in THRESHOLDS:
        if days_late >= days:
            target = stage
    # Never skip a step: escalate at most one stage beyond what was last sent.
    return Stage(min(target, last_sent + 1)) if target > last_sent else Stage.NONE


def _inr(x: float) -> str:
    """Indian digit grouping: 12,34,567.89"""
    neg = x < 0
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{'-' if neg else ''}₹{whole}.{frac}"


def upi_link(row, s: Settings, with_interest: bool = True) -> str:
    """upi://pay link for the exact amount asked; opens any UPI app with payee, amount and invoice filled in.

    The gentle reminder asks only for the principal, so its link does too.
    """
    if not s.upi_id:
        return ""
    amount = float(row["total_claim"] if with_interest else row["outstanding"])
    q = {"pa": s.upi_id, "pn": s.supplier_name, "am": f"{amount:.2f}", "cu": "INR",
         "tn": f"Invoice {row['invoice_no']}"[:50]}
    return "upi://pay?" + urlencode(q, quote_via=quote)


def _facts(row, s: Settings) -> dict:
    return {
        "supplier": s.supplier_name,
        "udyam": s.supplier_udyam,
        "buyer": row["buyer_name"],
        "invoice": row["invoice_no"],
        "invoice_date": row["invoice_date"].strftime("%d %b %Y"),
        "due_date": row["due_date"].strftime("%d %b %Y"),
        "days_late": int(row["days_late"]),
        "outstanding": _inr(row["outstanding"]),
        "interest": _inr(row["interest"]),
        "total": _inr(row["total_claim"]),
        "rate": f"{s.statutory_rate_pct:.2f}%",
    }


TEMPLATES = {
    ("en", Stage.GENTLE): (
        "Payment reminder: Invoice {invoice}",
        "Dear {buyer},\n\nA friendly reminder that invoice {invoice} dated {invoice_date} for {outstanding} "
        "was due on {due_date} and is now {days_late} days overdue.\n\nWe'd be grateful if you could arrange "
        "payment at the earliest. Please ignore this if already paid.\n\nRegards,\n{supplier}",
    ),
    ("en", Stage.FIRM): (
        "Overdue payment and statutory interest: Invoice {invoice}",
        "Dear {buyer},\n\nInvoice {invoice} ({outstanding}) was due on {due_date} and remains unpaid "
        "after {days_late} days.\n\n{supplier} is a registered micro/small enterprise ({udyam}). Under "
        "Sections 15 and 16 of the MSMED Act, 2006, payments delayed beyond the agreed period (maximum "
        "45 days) attract compound interest with monthly rests at three times the RBI bank rate, "
        "which is {rate} p.a. at present. Interest accrued so far is {interest}, making the amount due {total}.\n\n"
        "Please also note that under section 37(2)(g) of the Income-tax Act, 2025 (earlier section 43B(h)), a "
        "payment to a micro or small enterprise made after this time limit can be deducted only in the year it "
        "is actually paid.\n\n"
        "Please clear the dues within 7 days to avoid further escalation.\n\nRegards,\n{supplier}",
    ),
    ("en", Stage.LEGAL_NOTICE): (
        "Legal notice under the MSMED Act, 2006: Invoice {invoice}",
        "To,\n{buyer}\n\nSubject: Notice for recovery of {total} under Sections 15-18 of the MSMED Act, 2006\n\n"
        "1. We, {supplier} (Udyam {udyam}), supplied goods/services against invoice {invoice} "
        "dated {invoice_date}.\n2. Payment of {outstanding} fell due on {due_date} and is unpaid for "
        "{days_late} days despite reminders.\n3. Statutory compound interest at {rate} p.a. with monthly rests "
        "amounts to {interest} as of today.\n4. You are called upon to pay {total} within 15 days of this "
        "notice, failing which a reference will be filed before the Micro and Small Enterprises Facilitation "
        "Council through the MSME ODR portal, without further notice.\n\n{supplier}",
    ),
    ("hi", Stage.GENTLE): (
        "भुगतान अनुस्मारक: बिल {invoice}",
        "प्रिय {buyer},\n\nविनम्र अनुस्मारक: {invoice_date} का बिल {invoice} ({outstanding}) {due_date} को देय था "
        "और अब {days_late} दिन से बकाया है।\n\nकृपया जल्द से जल्द भुगतान की व्यवस्था करें। यदि भुगतान हो चुका है तो "
        "इस संदेश को अनदेखा करें।\n\nधन्यवाद,\n{supplier}",
    ),
    ("hi", Stage.FIRM): (
        "बकाया भुगतान एवं वैधानिक ब्याज: बिल {invoice}",
        "प्रिय {buyer},\n\nबिल {invoice} ({outstanding}) {due_date} को देय था और {days_late} दिन बाद भी बकाया है।\n\n"
        "{supplier} एक पंजीकृत सूक्ष्म/लघु उद्यम ({udyam}) है। MSMED अधिनियम, 2006 की धारा 15 और 16 के अनुसार, "
        "तय अवधि (अधिकतम 45 दिन) के बाद भुगतान पर RBI बैंक दर के तीन गुना (अभी {rate} वार्षिक) पर मासिक "
        "चक्रवृद्धि ब्याज देय होता है। अब तक का ब्याज {interest} है, कुल देय राशि {total}।\n\n"
        "कृपया ध्यान दें: आयकर अधिनियम, 2025 की धारा 37(2)(g) (पहले धारा 43B(h)) के अनुसार, सूक्ष्म/लघु उद्यम को इस "
        "समय-सीमा के बाद किया गया भुगतान उसी वर्ष घटाया जा सकता है जिसमें वह वास्तव में चुकाया जाए।\n\n"
        "कृपया 7 दिनों के भीतर भुगतान करें।\n\nधन्यवाद,\n{supplier}",
    ),
    # Odia (Odisha pilot). Drafted for the prototype; have a native speaker review before real use.
    ("or", Stage.GENTLE): (
        "ଦେୟ ସ୍ମାରକ: ବିଲ୍ {invoice}",
        "ପ୍ରିୟ {buyer},\n\n{invoice_date} ତାରିଖର ବିଲ୍ {invoice} ({outstanding}) {due_date} ସୁଦ୍ଧା ଦେୟ ଥିଲା ଏବଂ "
        "ଏବେ {days_late} ଦିନ ହେଲା ବକେୟା ଅଛି।\n\nଦୟାକରି ଶୀଘ୍ର ଦେୟ ପ୍ରଦାନର ବ୍ୟବସ୍ଥା କରନ୍ତୁ। ଯଦି ଦେୟ ହୋଇସାରିଛି, "
        "ଏହି ସନ୍ଦେଶକୁ ଅଣଦେଖା କରନ୍ତୁ।\n\nଧନ୍ୟବାଦ,\n{supplier}",
    ),
    ("or", Stage.FIRM): (
        "ବକେୟା ଦେୟ ଓ ବୈଧାନିକ ସୁଧ: ବିଲ୍ {invoice}",
        "ପ୍ରିୟ {buyer},\n\nବିଲ୍ {invoice} ({outstanding}) {due_date} ସୁଦ୍ଧା ଦେୟ ଥିଲା ଏବଂ {days_late} ଦିନ ପରେ ମଧ୍ୟ "
        "ବକେୟା ଅଛି।\n\n{supplier} ଏକ ପଞ୍ଜୀକୃତ ଅତିକ୍ଷୁଦ୍ର/କ୍ଷୁଦ୍ର ଉଦ୍ୟୋଗ ({udyam})। MSMED ଅଧିନିୟମ, 2006ର ଧାରା 15 ଓ 16 "
        "ଅନୁସାରେ, ସ୍ଥିର ଅବଧି (ସର୍ବାଧିକ 45 ଦିନ) ପରେ ଦେୟ ଉପରେ RBI ବ୍ୟାଙ୍କ ହାରର ତିନି ଗୁଣ (ବର୍ତ୍ତମାନ ବାର୍ଷିକ {rate}) "
        "ହାରରେ ମାସିକ ଚକ୍ରବୃଦ୍ଧି ସୁଧ ଦେୟ। ଏପର୍ଯ୍ୟନ୍ତ ସୁଧ {interest}, ମୋଟ ଦେୟ {total}।\n\n"
        "ଦୟାକରି ଧ୍ୟାନ ଦିଅନ୍ତୁ: ଆୟକର ଅଧିନିୟମ, 2025ର ଧାରା 37(2)(g) (ପୂର୍ବରୁ ଧାରା 43B(h)) ଅନୁସାରେ, ଏହି ସମୟସୀମା ପରେ "
        "ଅତିକ୍ଷୁଦ୍ର/କ୍ଷୁଦ୍ର ଉଦ୍ୟୋଗକୁ ଦିଆଯାଇଥିବା ଦେୟ କେବଳ ସେହି ବର୍ଷରେ କଟାଯାଇପାରିବ ଯେଉଁ ବର୍ଷ ତାହା ପ୍ରକୃତରେ ଦିଆଯାଏ।\n\n"
        "ଦୟାକରି 7 ଦିନ ମଧ୍ୟରେ ଦେୟ ପ୍ରଦାନ କରନ୍ତୁ।\n\nଧନ୍ୟବାଦ,\n{supplier}",
    ),
}


TREDS_LINE = {
    "en": "As a Central Public Sector Enterprise, you are required to settle invoices of micro and small "
          "enterprises through an RBI-authorised TReDS platform. We are ready to accept settlement there.",
    "hi": "केंद्रीय सार्वजनिक क्षेत्र उद्यम होने के नाते, आपको सूक्ष्म और लघु उद्यमों के बिल RBI-अधिकृत TReDS प्लेटफ़ॉर्म "
          "से चुकाने होते हैं। हम वहाँ भुगतान स्वीकार करने को तैयार हैं।",
    "or": "କେନ୍ଦ୍ରୀୟ ସାର୍ବଜନୀନ କ୍ଷେତ୍ର ଉଦ୍ୟୋଗ ଭାବେ, ଆପଣଙ୍କୁ ଅତିକ୍ଷୁଦ୍ର ଓ କ୍ଷୁଦ୍ର ଉଦ୍ୟୋଗର ବିଲ୍ RBI-ଅନୁମୋଦିତ TReDS "
          "ପ୍ଲାଟଫର୍ମ ମାଧ୍ୟମରେ ପଇଠ କରିବାକୁ ପଡିବ। ଆମେ ସେଠାରେ ଦେୟ ଗ୍ରହଣ କରିବାକୁ ପ୍ରସ୍ତୁତ।",
}

LANG_NAME = {"en": "English", "hi": "Hindi (Devanagari)", "or": "Odia (Odia script)"}

SYSTEM_PROMPT = (
    "You draft payment-recovery messages for an Indian micro/small business. Use only the facts given; "
    "never invent amounts, dates or legal sections. Keep it short, professional and firm in proportion to "
    "the stage. Output the subject on the first line prefixed 'Subject: ', then a blank line, then the body."
)


def draft(row, stage: Stage, s: Settings, lang: str = "en") -> tuple[str, str, str]:
    """Return (subject, body, source) where source is 'llm' or 'template'."""
    facts = _facts(row, s)
    key = (lang, stage) if (lang, stage) in TEMPLATES else ("en", stage)
    if key not in TEMPLATES:
        raise ValueError(f"No message for stage {stage}; use casepack for ODR.")
    subj_t, body_t = TEMPLATES[key]
    subject, body = subj_t.format(**facts), body_t.format(**facts)

    language = LANG_NAME.get(lang, "English")
    prompt = (
        f"Stage: {STAGE_LABEL[stage]}. Language: {language}.\nFacts: {facts}\n"
        f"Reference draft (improve wording, keep every fact and every [TOKEN] identical):\nSubject: {subject}\n\n{body}"
    )
    # Privacy: only with the owner's ai_drafting consent, and only with names/contacts/IDs replaced by tokens.
    out, mapping = None, {}
    if consent.has("ai_drafting"):
        safe_prompt, mapping = privacy.redact(prompt, [facts["buyer"], facts["supplier"]])
        try:   # any failure on the AI side means the fixed legal template, never a crash
            out = llm.complete(SYSTEM_PROMPT, safe_prompt, purpose="draft",
                               metadata={"stage": int(stage), "lang": lang})
        except Exception as e:  # noqa: BLE001
            llm.LAST_CALL.update(model=None, errors=[f"{type(e).__name__}: {e}"[:200]])
            out = None
    source = "template"
    if out and out.startswith("Subject:"):
        out = privacy.restore(out, mapping)
        first, _, rest = out.partition("\n")
        new_subject, new_body = first.removeprefix("Subject:").strip(), rest.strip()
        # Guard: the model may reword but must keep every figure. Otherwise use the template.
        must_keep = ("outstanding", "interest", "total") if stage > Stage.GENTLE else ("outstanding",)
        if all(facts[k] in new_body for k in must_keep):
            subject, body, source = new_subject, new_body, f"llm:{llm.LAST_CALL.get('model')}"
    if str(row.get("buyer_type", "")).lower() == "cpse":
        body += "\n\n" + TREDS_LINE.get(lang, TREDS_LINE["en"])
    link = upi_link(row, s, with_interest=stage > Stage.GENTLE)
    if link:
        pay = {"hi": "UPI से तुरंत भुगतान करें", "or": "UPI ରେ ତୁରନ୍ତ ଦେୟ ଦିଅନ୍ତୁ"}.get(lang, "Pay now by UPI")
        body += f"\n\n{pay} ({facts['total'] if stage > Stage.GENTLE else facts['outstanding']}): {link}"
    return subject, body, source
