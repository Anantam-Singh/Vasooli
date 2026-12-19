"""Spoken IVR in Hindi, Odia and English, for owners who can't or don't want to read.

Pillars 02 (Inclusive access) and 03 (Low-bandwidth & offline).

How it speaks: like a telephone IVR, it plays short pre-recorded clips one after another, phrases plus
number words ("ikattis" "lakh" "unhattar" "hazaar" "rupaye"). The clips are generated once by
`tools/make_ivr_audio.py` and live in `assets/ivr/<lang>/`. So during a call:
  - nothing is sent to any speech service, and no internet is needed;
  - what is spoken never contains buyer names or phone numbers, only bill numbers, amounts and codes.

Keys on the call:
  1  total owed and interest        2  decisions waiting, each with a 4-digit code
  3  approve a decision: enter its code, then 1 = send, 2 = cancel
  0  help                           9  main menu
A legal notice can't be approved by keypad: it needs the buyer's name, typed by SMS or on the dashboard.
Approvals go through the same path as SMS (`sms.handle`), so only the owner's phone can approve, and every
decision lands in the audit log.
"""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path

from . import approvals, consent, sms
from .config import get_settings

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "ivr"
LANGS = ("hi", "or", "en")
# Telephone audio: 8 kHz mono WAV, silence trimmed, for every language. See tools/make_ivr_audio.py.
EXT = {"hi": "wav", "en": "wav", "or": "wav"}

PHRASES: dict[str, dict[str, str]] = {
    "menu": {
        "en": "Welcome to Vasooli. Press 1 to hear what you are owed. Press 2 to hear decisions waiting for you. "
              "Press 3 to approve a decision. Press 0 for help.",
        "hi": "वसूली में आपका स्वागत है। कुल बकाया सुनने के लिए एक दबाएँ। आपके फ़ैसले सुनने के लिए दो दबाएँ। "
              "किसी फ़ैसले को मंज़ूरी देने के लिए तीन दबाएँ। मदद के लिए शून्य दबाएँ।",
        "or": "ବସୁଲିକୁ ସ୍ୱାଗତ। ମୋଟ ବକେୟା ଶୁଣିବାକୁ ଏକ ଦବାନ୍ତୁ। ଆପଣଙ୍କ ନିଷ୍ପତ୍ତି ଶୁଣିବାକୁ ଦୁଇ ଦବାନ୍ତୁ। "
              "କୌଣସି ନିଷ୍ପତ୍ତିକୁ ମଞ୍ଜୁରି ଦେବାକୁ ତିନି ଦବାନ୍ତୁ। ସାହାଯ୍ୟ ପାଇଁ ଶୂନ୍ୟ ଦବାନ୍ତୁ।",
    },
    "menu_short": {"en": "Press 9 for the main menu.", "hi": "मुख्य मेनू के लिए नौ दबाएँ।",
                   "or": "ମୁଖ୍ୟ ମେନୁ ପାଇଁ ନଅ ଦବାନ୍ତୁ।"},
    "help": {
        "en": "Vasooli keeps track of the money your buyers owe you and the interest the law allows. "
              "Nothing is sent to a buyer without your approval.",
        "hi": "वसूली आपके खरीदारों पर बकाया पैसे और क़ानूनी ब्याज का हिसाब रखती है। "
              "आपकी मंज़ूरी के बिना खरीदार को कुछ नहीं भेजा जाता।",
        "or": "ବସୁଲି ଆପଣଙ୍କ କ୍ରେତାଙ୍କ ବକେୟା ଟଙ୍କା ଓ ଆଇନଗତ ସୁଧର ହିସାବ ରଖେ। "
              "ଆପଣଙ୍କ ମଞ୍ଜୁରି ବିନା କ୍ରେତାଙ୍କୁ କିଛି ପଠାଯାଏ ନାହିଁ।",
    },
    "invalid": {"en": "Sorry, that key is not valid.", "hi": "माफ़ कीजिए, यह बटन सही नहीं है।",
                "or": "କ୍ଷମା କରନ୍ତୁ, ଏହି ବଟନ୍ ଠିକ୍ ନୁହେଁ।"},
    "pending_pre": {"en": "You have", "hi": "आपके", "or": "ଆପଣଙ୍କର"},
    "pending_post": {"en": "bills overdue.", "hi": "बिल बकाया हैं।", "or": "ଟି ବିଲ୍ ବକେୟା ଅଛି।"},
    "total": {"en": "In total you are owed", "hi": "कुल बकाया", "or": "ମୋଟ ବକେୟା"},
    "interest": {"en": "including interest of", "hi": "जिसमें ब्याज", "or": "ଯେଉଁଥିରେ ସୁଧ"},
    "rupees": {"en": "rupees.", "hi": "रुपये।", "or": "ଟଙ୍କା।"},
    "no_decisions": {"en": "Nothing is waiting for your decision.", "hi": "अभी आपके फ़ैसले के लिए कुछ नहीं है।",
                     "or": "ବର୍ତ୍ତମାନ ଆପଣଙ୍କ ନିଷ୍ପତ୍ତି ପାଇଁ କିଛି ନାହିଁ।"},
    "bill": {"en": "Bill", "hi": "बिल", "or": "ବିଲ୍"},
    "stage1": {"en": "gentle reminder", "hi": "विनम्र याद-दहानी", "or": "ନମ୍ର ସ୍ମାରକ"},
    "stage2": {"en": "firm reminder with interest", "hi": "ब्याज के साथ सख़्त याद-दहानी", "or": "ସୁଧ ସହିତ କଡ଼ା ସ୍ମାରକ"},
    "stage3": {"en": "legal notice", "hi": "क़ानूनी नोटिस", "or": "ଆଇନଗତ ନୋଟିସ୍"},
    "code": {"en": "code", "hi": "कोड", "or": "କୋଡ୍"},
    "approve_hint": {"en": "To approve one, press 3 and then its code.",
                     "hi": "मंज़ूरी देने के लिए तीन दबाएँ, फिर उसका कोड।",
                     "or": "ମଞ୍ଜୁରି ଦେବାକୁ ତିନି ଦବାନ୍ତୁ, ତା'ପରେ ତାହାର କୋଡ୍।"},
    "enter_code": {"en": "Enter the four digit code.", "hi": "चार अंकों का कोड दबाएँ।",
                   "or": "ଚାରି ଅଙ୍କର କୋଡ୍ ଦବାନ୍ତୁ।"},
    "confirm": {"en": "Press 1 to send it. Press 2 to cancel.", "hi": "भेजने के लिए एक दबाएँ। रद्द करने के लिए दो दबाएँ।",
                "or": "ପଠାଇବାକୁ ଏକ ଦବାନ୍ତୁ। ବାତିଲ୍ କରିବାକୁ ଦୁଇ ଦବାନ୍ତୁ।"},
    "sent": {"en": "Done. It has been sent.", "hi": "हो गया। भेज दिया गया है।", "or": "ହୋଇଗଲା। ପଠାଇ ଦିଆଗଲା।"},
    "not_sent": {"en": "It was not sent. Please check the dashboard.", "hi": "यह नहीं भेजा गया। कृपया डैशबोर्ड देखें।",
                 "or": "ଏହା ପଠାଯାଇ ନାହିଁ। ଦୟାକରି ଡ୍ୟାସବୋର୍ଡ ଦେଖନ୍ତୁ।"},
    "cancelled": {"en": "Cancelled. Nothing was sent.", "hi": "रद्द किया गया। कुछ नहीं भेजा गया।",
                  "or": "ବାତିଲ୍ ହେଲା। କିଛି ପଠାଯାଇ ନାହିଁ।"},
    "code_bad": {"en": "That code was not found or has expired.", "hi": "यह कोड नहीं मिला या उसकी अवधि ख़त्म हो गई।",
                 "or": "ଏହି କୋଡ୍ ମିଳିଲା ନାହିଁ କିମ୍ବା ତାହାର ସମୟ ସରିଗଲା।"},
    "legal_sms": {"en": "A legal notice needs the buyer's name as a second check. Please approve it by SMS "
                        "or on the dashboard.",
                  "hi": "क़ानूनी नोटिस के लिए दूसरी जाँच के तौर पर खरीदार का नाम चाहिए। कृपया SMS या डैशबोर्ड से मंज़ूरी दें।",
                  "or": "ଆଇନଗତ ନୋଟିସ୍ ପାଇଁ ଦ୍ୱିତୀୟ ଯାଞ୍ଚ ଭାବେ କ୍ରେତାଙ୍କ ନାମ ଦରକାର। ଦୟାକରି ଏସଏମଏସ କିମ୍ବା "
                        "ଡ୍ୟାସବୋର୍ଡରୁ ମଞ୍ଜୁରି ଦିଅନ୍ତୁ।"},
    "owner_only": {"en": "Approval can only come from the owner's phone.",
                   "hi": "मंज़ूरी सिर्फ़ मालिक के फ़ोन से दी जा सकती है।",
                   "or": "ମଞ୍ଜୁରି କେବଳ ମାଲିକଙ୍କ ଫୋନରୁ ଦିଆଯାଇପାରିବ।"},
    "unknown_caller": {"en": "This service is only for registered businesses. Thank you.",
                       "hi": "यह सेवा सिर्फ़ पंजीकृत व्यवसायों के लिए है। धन्यवाद।",
                       "or": "ଏହି ସେବା କେବଳ ପଞ୍ଜୀକୃତ ବ୍ୟବସାୟ ପାଇଁ। ଧନ୍ୟବାଦ।"},
    "no_consent": {"en": "Please first allow Vasooli to read your ledger, from the dashboard or by SMS.",
                   "hi": "पहले वसूली को बही-खाता पढ़ने की सहमति दें, डैशबोर्ड से या SMS से।",
                   "or": "ପ୍ରଥମେ ଡ୍ୟାସବୋର୍ଡରୁ ବସୁଲିକୁ ଖାତା ପଢିବାର ସମ୍ମତି ଦିଅନ୍ତୁ।"},
    "hundred": {"en": "hundred", "hi": "सौ", "or": "ଶହ"},
    "thousand": {"en": "thousand", "hi": "हज़ार", "or": "ହଜାର"},
    "lakh": {"en": "lakh", "hi": "लाख", "or": "ଲକ୍ଷ"},
    "crore": {"en": "crore", "hi": "करोड़", "or": "କୋଟି"},
}

_HI = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
       "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
       "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
       "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ "
       "बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर "
       "छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी "
       "नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
# Odia number words: needs a native speaker's review before real use.
_OR = ("ଶୂନ୍ୟ ଏକ ଦୁଇ ତିନି ଚାରି ପାଞ୍ଚ ଛଅ ସାତ ଆଠ ନଅ ଦଶ ଏଗାର ବାର ତେର ଚଉଦ ପନ୍ଦର ଷୋହଳ ସତର ଅଠର ଅଣେଇଶି "
       "କୋଡ଼ିଏ ଏକୋଇଶି ବାଇଶି ତେଇଶି ଚବିଶି ପଚିଶି ଛବିଶି ସତାଇଶି ଅଠାଇଶି ଅଣତିରିଶି ତିରିଶି ଏକତିରିଶି ବତିଶି "
       "ତେତିଶି ଚଉତିରିଶି ପଞ୍ଚତିରିଶି ଛତିଶି ସଇଁତିରିଶି ଅଠତିରିଶି ଅଣଚାଳିଶି ଚାଳିଶି ଏକଚାଳିଶି ବୟାଳିଶି ତେୟାଳିଶି "
       "ଚଉରାଳିଶି ପଞ୍ଚଚାଳିଶି ଛୟାଳିଶି ସତଚାଳିଶି ଅଠଚାଳିଶି ଅଣଚାଶ ପଚାଶ ଏକାବନ ବାଉନ ତେପନ ଚଉବନ ପଞ୍ଚାବନ ଛପନ "
       "ସତାବନ ଅଠାବନ ଅଣଷଠି ଷାଠିଏ ଏକଷଠି ବାଷଠି ତେଷଠି ଚଉଷଠି ପଞ୍ଚଷଠି ଛଅଷଠି ସତଷଠି ଅଠଷଠି ଅଣସ୍ତରି ସତୁରି "
       "ଏକସ୍ତରି ବାସ୍ତରି ତେସ୍ତରି ଚଉସ୍ତରି ପଞ୍ଚସ୍ତରି ଛସ୍ତରି ସତସ୍ତରି ଅଠସ୍ତରି ଅଣାଅଶୀ ଅଶୀ ଏକାଅଶୀ ବୟାଅଶୀ "
       "ତେୟାଅଶୀ ଚଉରାଅଶୀ ପଞ୍ଚାଅଶୀ ଛୟାଅଶୀ ସତାଅଶୀ ଅଠାଅଶୀ ଅଣାନବେ ନବେ ଏକାନବେ ବୟାନବେ ତେୟାନବେ ଚଉରାନବେ "
       "ପଞ୍ଚାନବେ ଛୟାନବେ ସତାନବେ ଅଠାନବେ ଅନେଶତ").split()
_EN_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
            "sixteen seventeen eighteen nineteen").split()
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _en(n: int) -> str:
    return _EN_ONES[n] if n < 20 else _EN_TENS[n // 10] + ("" if n % 10 == 0 else " " + _EN_ONES[n % 10])


NUMBERS = {"hi": _HI, "or": _OR, "en": [_en(i) for i in range(100)]}
assert all(len(v) == 100 for v in NUMBERS.values())


def clip_texts(lang: str) -> dict[str, str]:
    """Every clip a language needs: name -> text to record."""
    out = {k: v[lang] for k, v in PHRASES.items()}
    out.update({f"n{i}": w for i, w in enumerate(NUMBERS[lang])})
    return out


# ---------- speaking numbers (Indian system: crore, lakh, thousand, hundred) ----------

def number_clips(n: int) -> list[str]:
    n = int(round(n))
    if n < 100:
        return [f"n{n}"]
    out = []
    for unit, size in (("crore", 10_000_000), ("lakh", 100_000), ("thousand", 1000), ("hundred", 100)):
        q, n = divmod(n, size)
        if q:
            out += (number_clips(q) if q >= 100 else [f"n{q}"]) + [unit]
    if n:
        out.append(f"n{n}")
    return out


def amount_clips(rupees: float) -> list[str]:
    """Amounts are spoken to the nearest thousand above ₹1 lakh (the SMS and dashboard keep exact figures)."""
    r = float(rupees)
    return number_clips(round(r / 1000) * 1000 if r >= 100_000 else round(r)) + ["rupees"]


def digit_clips(code: str) -> list[str]:
    return [f"n{int(c)}" for c in str(code) if c.isdigit()]


def bill_no(invoice_no: str) -> int | None:
    tail = str(invoice_no).split("/")[-1]
    return int(tail) if tail.isdigit() else None


# ---------- the call ----------

def new_call(caller: str) -> dict:
    return {"caller": caller, "state": "menu", "digits": "", "pending": None, "ended": False}


def _role(caller: str) -> str | None:
    s = get_settings()
    return "owner" if caller == s.owner_phone else "sahayak" if caller == s.sahayak_phone else None


def start(call: dict) -> list[str]:
    if _role(call["caller"]) is None:
        call["ended"] = True
        return ["unknown_caller"]
    return ["menu"]


def press(call: dict, key: str, as_of: str | None = None) -> list[str]:
    """Handle one keypress; return the clip names to play."""
    if call["ended"]:
        return []
    key = str(key)
    if call["state"] == "code":
        if not key.isdigit():
            call["state"] = "menu"
            return ["invalid", "menu_short"]
        call["digits"] += key
        if len(call["digits"]) < 4:
            return []
        return _code_entered(call)
    if call["state"] == "confirm":
        return _confirm(call, key, as_of)

    if key == "9":
        return ["menu"]
    if key == "0":
        return ["help", "menu_short"]
    if key not in ("1", "2", "3"):
        return ["invalid", "menu_short"]
    if not consent.has("process_ledger"):
        return ["no_consent"]
    if key == "1":
        return _dues(as_of) + ["menu_short"]
    if key == "2":
        return _decisions(as_of) + ["menu_short"]
    call.update(state="code", digits="")
    return ["enter_code"]


def _m():
    from . import mcp_server
    return mcp_server


def _dues(as_of: str | None) -> list[str]:
    m = _m()
    scan = m.scan_ledger(m._as_of(as_of).isoformat())
    if not scan["ok"]:
        return ["not_sent"]
    t = scan["totals"]
    return dues_clips(t["overdue"], t["total_claim"], t["interest_accrued"])


def dues_clips(n_bills: int, total: float, interest: float) -> list[str]:
    """'You have N bills overdue. In total you are owed X rupees, including interest of Y rupees.'"""
    return (["pending_pre"] + number_clips(n_bills) + ["pending_post", "total"]
            + amount_clips(total) + ["interest"] + amount_clips(interest))


def _decisions(as_of: str | None) -> list[str]:
    m = _m()
    acts = [a for a in m.plan_actions(m._as_of(as_of).isoformat())["actions"]
            if a["stage"] <= 3 and a["channel_ok"]][:3]
    if not acts:
        return ["no_decisions"]
    out = []
    for code, a in sms._issue_codes(acts):
        n = bill_no(a["invoice_no"])
        out += (["bill"] + (number_clips(n) if n is not None else []) + [f"stage{a['stage']}"]
                + amount_clips(a["total_claim"]) + ["code"] + digit_clips(code))
    return out + ["approve_hint"]


def _code_entered(call: dict) -> list[str]:
    code, call["digits"] = call["digits"], ""
    rec = sms._take_code(code)
    if not rec:
        call["state"] = "menu"
        return ["code_bad", "menu_short"]
    if _role(call["caller"]) != "owner":
        call["state"] = "menu"
        approvals.log_event("refused", invoice_no=rec["invoice_no"], buyer=rec["buyer"], stage=rec["stage"],
                            reason="approval attempted by IVR from sahayak phone")
        return ["owner_only", "menu_short"]
    if rec["stage"] == 3:
        call["state"] = "menu"
        return ["legal_sms", "menu_short"]
    call.update(state="confirm", pending={"code": code, **rec})
    n = bill_no(rec["invoice_no"])
    return (["bill"] + (number_clips(n) if n is not None else []) + [f"stage{rec['stage']}"]
            + amount_clips(rec["amount"]) + ["confirm"])


def _confirm(call: dict, key: str, as_of: str | None) -> list[str]:
    p = call["pending"]
    if key not in ("1", "2"):
        return ["invalid", "confirm"]
    call.update(state="menu", pending=None)
    word = "HAAN" if key == "1" else "NA"
    before = approvals.load_state()["sent"].get(p["invoice_no"], {}).get("stage", 0)
    sms.handle(call["caller"], f"{word} {p['code']}", as_of)   # same checks and audit trail as SMS
    if key == "2":
        return ["cancelled", "menu_short"]
    after = approvals.load_state()["sent"].get(p["invoice_no"], {}).get("stage", 0)
    ok = after >= p["stage"] > before
    approvals.log_event("ivr_approval", invoice_no=p["invoice_no"], buyer=p["buyer"], stage=p["stage"],
                        sent=ok, via="ivr:owner")
    return (["sent"] if ok else ["not_sent"]) + ["menu_short"]


# ---------- turning clip names into text and audio ----------

def transcript(clips: list[str], lang: str) -> str:
    t = clip_texts(lang)
    return " ".join(t[c] for c in clips)


def clip_path(name: str, lang: str) -> Path:
    return ASSET_DIR / lang / f"{name}.{EXT[lang]}"


def missing_clips(lang: str) -> list[str]:
    return [n for n in clip_texts(lang) if not clip_path(n, lang).exists()]


def audio(clips: list[str], lang: str) -> tuple[bytes, str] | None:
    """Join the clips into one playable file. None if any clip hasn't been generated yet."""
    if not clips or any(not clip_path(c, lang).exists() for c in clips):
        return None
    buf = io.BytesIO()
    with wave.open(str(clip_path(clips[0], lang)), "rb") as w0:
        params = w0.getparams()
    gap = b"\x00\x00" * int(params.framerate * 0.12)
    with wave.open(buf, "wb") as out:
        out.setparams(params)
        for c in clips:
            with wave.open(str(clip_path(c, lang)), "rb") as w:
                out.writeframes(w.readframes(w.getnframes()) + gap)
    return buf.getvalue(), "audio/wav"


def manifest(lang: str) -> dict:
    p = ASSET_DIR / lang / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
