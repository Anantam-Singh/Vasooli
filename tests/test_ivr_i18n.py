"""Spoken IVR (Hindi, Odia, English) and one-language-per-screen dashboard."""

import re
from pathlib import Path

import pytest

from vasooli import approvals, i18n, ivr, sms
from vasooli import mcp_server as m

AS_OF = "2026-12-19"
OWNER, SAHAYAK = "9000000001", "9000000002"
ROOT = Path(__file__).resolve().parent.parent
DEVANAGARI = re.compile(r"[\u0900-\u0963\u0966-\u097F]")   # danda (U+0964/5) is shared with Odia
ODIA = re.compile(r"[\u0B00-\u0B7F]")


@pytest.fixture(autouse=True)
def _tmp_state(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(approvals, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(approvals, "OUTBOX", tmp_path / "outbox", raising=False)
    monkeypatch.setattr(sms, "SMS_LOG", tmp_path / "sms_log.jsonl")
    monkeypatch.setattr(sms, "SMS_OUTBOX", tmp_path / "sms_outbox")


# ---------- numbers ----------

def test_indian_number_words():
    assert ivr.number_clips(7) == ["n7"]
    assert ivr.number_clips(101) == ["n1", "hundred", "n1"]
    assert ivr.number_clips(3169465) == ["n31", "lakh", "n69", "thousand", "n4", "hundred", "n65"]
    assert ivr.number_clips(125000000) == ["n12", "crore", "n50", "lakh"]
    assert ivr.amount_clips(3169465.74) == ["n31", "lakh", "n69", "thousand", "rupees"]   # nearest thousand
    assert ivr.digit_clips("4896") == ["n4", "n8", "n9", "n6"]
    assert ivr.transcript(ivr.amount_clips(3169465), "hi") == "इकतीस लाख उनहत्तर हज़ार रुपये।"
    assert ivr.transcript(ivr.amount_clips(3169465), "or") == "ଏକତିରିଶି ଲକ୍ଷ ଅଣସ୍ତରି ହଜାର ଟଙ୍କା।"


# ---------- the call ----------

def call(caller=OWNER):
    c = ivr.new_call(caller)
    return c, ivr.start(c)


def test_menu_dues_and_unknown_caller():
    c, first = call()
    assert first == ["menu"]
    said = ivr.transcript(ivr.press(c, "1", AS_OF), "hi")
    assert "कुल बकाया" in said and "ब्याज" in said and "रुपये" in said
    c2, first2 = call("9999999999")
    assert first2 == ["unknown_caller"] and c2["ended"] and ivr.press(c2, "1") == []


def test_decisions_never_speak_buyer_names():
    c, _ = call()
    clips = ivr.press(c, "2", AS_OF)
    df, _ = m._assessed(m._as_of(AS_OF))
    for lang in ivr.LANGS:
        said = ivr.transcript(clips, lang)
        for name in df["buyer_name"].unique():
            assert name.split()[0] not in said
    assert "code" in clips and "approve_hint" in clips


def test_owner_approves_firm_reminder_by_keypad():
    c, _ = call()
    ivr.press(c, "2", AS_OF)
    code = sms._code_for("SSF/26-27/115", 2)
    assert ivr.press(c, "3", AS_OF) == ["enter_code"]
    for d in code[:3]:
        assert ivr.press(c, d, AS_OF) == []
    out = ivr.press(c, code[3], AS_OF)
    assert out[-1] == "confirm" and "stage2" in out
    assert ivr.press(c, "1", AS_OF)[0] == "sent"
    assert approvals.load_state()["sent"]["SSF/26-27/115"]["stage"] == 2
    assert any(e["event"] == "ivr_approval" and e["sent"] for e in approvals.read_log(50))


def test_cancel_sahayak_and_legal_notice_rules():
    c, _ = call()
    ivr.press(c, "2", AS_OF)
    code2 = sms._code_for("SSF/26-27/115", 2)
    ivr.press(c, "3", AS_OF)
    for d in code2:
        ivr.press(c, d, AS_OF)
    assert ivr.press(c, "2", AS_OF)[0] == "cancelled"
    assert approvals.load_state()["sent"] == {}

    code3 = sms._code_for("SSF/26-27/101", 3)
    ivr.press(c, "2", AS_OF)
    ivr.press(c, "3", AS_OF)
    out = [ivr.press(c, d, AS_OF) for d in code3][-1]
    assert out[0] == "legal_sms"                       # legal notice needs the typed name: not by keypad

    s, _ = call(SAHAYAK)
    ivr.press(s, "2", AS_OF)
    code = sms._code_for("SSF/26-27/108", 2)   # one of the 3 codes read out
    ivr.press(s, "3", AS_OF)
    out = [ivr.press(s, d, AS_OF) for d in code][-1]
    assert out[0] == "owner_only" and approvals.load_state()["sent"] == {}


def test_bad_code_and_bad_key():
    c, _ = call()
    ivr.press(c, "3", AS_OF)
    out = [ivr.press(c, d, AS_OF) for d in "0000"][-1]
    assert out[0] == "code_bad"
    assert ivr.press(c, "7", AS_OF)[0] == "invalid"


def test_no_consent_no_reading(monkeypatch):
    from vasooli import consent
    consent.withdraw("process_ledger")
    c, _ = call()
    assert ivr.press(c, "1", AS_OF) == ["no_consent"]


def test_clips_exist_and_join_into_audio():
    for lang in ivr.LANGS:
        if ivr.missing_clips(lang):
            pytest.skip(f"{lang} clips not generated")
        a = ivr.audio(["menu", "n31", "lakh", "rupees"], lang)
        assert a and len(a[0]) > 1000
        mf = ivr.manifest(lang)
        assert all(mf[n]["text"] == t for n, t in ivr.clip_texts(lang).items()), f"{lang} clips are stale"


# ---------- one language on screen ----------

def test_every_string_has_three_languages():
    assert i18n.check() == []
    for k, (en, hi, od) in i18n.S.items():
        assert not DEVANAGARI.search(en) and not ODIA.search(en), k
        assert not ODIA.search(hi), k
        assert not DEVANAGARI.search(od), k
        assert set(re.findall(r"{(\w+)}", en)) == set(re.findall(r"{(\w+)}", hi)) == set(re.findall(r"{(\w+)}", od)), k


def test_pages_have_no_hardcoded_indian_language_text():
    for f in list((ROOT / "views").glob("*.py")) + [ROOT / "app.py"]:
        src = f.read_text(encoding="utf-8")
        assert not DEVANAGARI.search(src) and not ODIA.search(src), f.name


@pytest.mark.parametrize("lang,other", [("hi", ODIA), ("or", DEVANAGARI)])
def test_rendered_pages_show_only_the_chosen_language(lang, other):
    from streamlit.testing.v1 import AppTest
    for page in ("views/home.py", "views/consent_privacy.py", "views/basic_phone.py", "views/bank_records.py",
                 "views/district.py", "views/drills.py"):
        at = AppTest.from_file(str(ROOT / page), default_timeout=30)
        at.session_state["ui_lang"] = lang
        at.run()
        assert not at.exception, (page, at.exception)
        texts = [e.value for e in at.markdown] + [e.value for e in at.title] + [e.value for e in at.caption] \
            + [e.value for e in at.subheader] + [e.label for e in at.button]
        joined = " ".join(str(x) for x in texts)
        assert not other.search(joined), (page, lang)
        own = DEVANAGARI if lang == "hi" else ODIA
        assert own.search(joined), (page, lang)


# ---------- retries, drills, district ----------

def test_mail_server_down_queues_then_delivers_on_retry():
    from unittest import mock
    with mock.patch.object(approvals, "deliver", side_effect=ConnectionRefusedError("down")):
        r = m.send_reminder("SSF/26-27/115", "S", "B", AS_OF)
    assert r["queued"] and not r["sent"] and approvals.load_state()["sent"] == {}
    item = approvals.retry_items()[0]
    assert item["attempts"] == 1 and item["next_try"]
    assert m.retry_deliveries(AS_OF)["tried"] == []                # not due yet
    out = m.retry_deliveries(AS_OF, force=True)
    assert out["tried"][0]["sent"] and approvals.retry_items() == []
    assert approvals.load_state()["sent"]["SSF/26-27/115"]["stage"] == 2


def test_retry_gives_up_after_backoff_schedule():
    for _ in range(len(approvals.RETRY_BACKOFF_MIN) + 1):
        item = approvals.queue_retry("SSF/26-27/115", 2, "S", "B", "timeout")
    assert item["status"] == "failed" and item["next_try"] is None


def test_retry_is_dropped_when_no_longer_right():
    from unittest import mock
    with mock.patch.object(approvals, "deliver", side_effect=TimeoutError()):
        m.send_reminder("SSF/26-27/115", "S", "B", AS_OF)
    m.hold_invoice("SSF/26-27/115", "buyer disputes", None, AS_OF)
    m.retry_deliveries(AS_OF, force=True)
    assert approvals.retry_items() == [] and approvals.load_state()["sent"] == {}


def test_all_failure_drills_pass_and_leave_real_data_alone():
    from vasooli import drills
    before = approvals.STATE_FILE
    res = drills.run_all()
    assert [r["key"] for r in res if not r["passed"]] == []
    assert approvals.STATE_FILE == before and not before.exists()
    for r in res:
        assert i18n.t("dr_" + r["key"], "or") and i18n.t(f"dr_{r['key']}_r", "hi")


def test_district_totals_hide_small_groups_and_name_no_one():
    from datetime import date
    from vasooli import district
    ents = district.generate(40, date(2026, 12, 19))
    r = district.assess_portfolio(ents, date(2026, 12, 19), 6.25)
    assert r["enterprises"] == 40 and r["principal"] > 0 and r["invoices_per_sec"] > 0
    assert (r["blocks"]["enterprises"] >= district.K_MIN).all()
    assert (r["buyer_types"]["enterprises"] >= district.K_MIN).all()
    assert not any(c in r["blocks"].columns for c in ("buyer_name", "invoice_no", "id"))
    assert district.generate(5, seed=1) == district.generate(5, seed=1)
    c = district.monthly_cost(200)
    assert 5 < c["per_enterprise_low"] < c["per_enterprise_high"] < 20


def test_today_listen_matches_screen_numbers():
    clips = ivr.dues_clips(8, 3169465.74, 108965.74)
    said = ivr.transcript(clips, "en")
    assert "eight" in said and "thirty one lakh sixty nine thousand" in said and "one lakh nine thousand" in said
