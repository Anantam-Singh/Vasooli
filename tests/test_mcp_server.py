"""Smoke tests for the MCP tools. Sends go to a temp outbox; nothing leaves the machine."""

import pytest

from vasooli import approvals
from vasooli import mcp_server as m

AS_OF = "2026-12-12"


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(m, "CASEPACK_DIR", tmp_path / "casepacks")
    monkeypatch.setattr(approvals, "OUTBOX", tmp_path / "outbox")
    monkeypatch.setattr(approvals, "AUDIT_LOG", tmp_path / "audit.jsonl")
    yield tmp_path


def test_scan_finds_overdue():
    r = m.scan_ledger(AS_OF)
    assert r["ok"] and r["totals"]["overdue"] > 0
    assert r["totals"]["interest_accrued"] > 0


def test_bad_ledger_returns_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("foo,bar\n1,2\n")
    r = m.scan_ledger(AS_OF, str(bad))
    assert r["ok"] is False and "missing" in r["error"]


def test_plan_never_skips_and_flags_gates():
    acts = m.plan_actions(AS_OF)["actions"]
    assert acts
    for a in acts:
        assert a["needs_owner_approval"] or a["stage"] == 1


def test_firm_send_then_memory_advances(tmp_data):
    acts = [a for a in m.plan_actions(AS_OF)["actions"] if a["stage"] == 2 and a["channel_ok"]]
    a = acts[0]
    d = m.draft_message(a["invoice_no"], 2, "en", AS_OF)
    r = m.send_reminder(a["invoice_no"], 2, d["subject"], d["body"], AS_OF)
    assert r["sent"] and (tmp_data / "outbox").exists()
    # Memory: nothing more for this invoice until the cooldown passes, then exactly one stage up.
    plan = m.plan_actions(AS_OF)
    assert not [x for x in plan["actions"] if x["invoice_no"] == a["invoice_no"]]
    assert any(x["invoice_no"] == a["invoice_no"] for x in plan["skipped"])
    import json
    st = json.loads((tmp_data / "state.json").read_text())
    st["sent"][a["invoice_no"]]["at"] = "2026-12-01T10:00:00"
    (tmp_data / "state.json").write_text(json.dumps(st))
    later = [x for x in m.plan_actions(AS_OF)["actions"] if x["invoice_no"] == a["invoice_no"]]
    assert later and later[0]["stage"] == 3


def test_legal_notice_needs_exact_buyer_name():
    acts = [a for a in m.plan_actions(AS_OF)["actions"] if a["stage"] == 3]
    if not acts:
        pytest.skip("no stage-3 invoice in sample data")
    a = acts[0]
    r = m.send_legal_notice(a["invoice_no"], "s", "b", "Wrong Buyer", AS_OF)
    assert r["sent"] is False


def test_stage_skip_refused():
    acts = [a for a in m.plan_actions(AS_OF)["actions"] if a["stage"] == 1 and a["channel_ok"]]
    if not acts:
        pytest.skip("no stage-1 invoice")
    r = m.send_reminder(acts[0]["invoice_no"], 2, "s", "b", AS_OF)
    assert r["sent"] is False


def test_report_renders():
    txt = m.recovery_report(AS_OF)
    assert "Needs your decision" in txt
