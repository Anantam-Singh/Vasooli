"""Tests for the MCP tools. Sends go to a temp outbox; nothing leaves the machine."""

import json

import pytest

from vasooli import approvals
from vasooli import mcp_server as m

AS_OF = "2026-12-12"


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(approvals, "OUTBOX", tmp_path / "outbox")
    monkeypatch.setattr(approvals, "AUDIT_LOG", tmp_path / "audit.jsonl")
    monkeypatch.setattr(m, "CASEPACK_DIR", tmp_path / "casepacks")
    yield tmp_path


def _first(stage):
    acts = [a for a in m.plan_actions(AS_OF)["actions"] if a["stage"] == stage and a["channel_ok"]]
    if not acts:
        pytest.skip(f"no stage-{stage} invoice in sample data")
    return acts[0]


def test_scan_finds_overdue():
    r = m.scan_ledger(AS_OF)
    assert r["ok"] and r["totals"]["overdue"] == 7
    assert r["totals"]["interest_accrued"] == pytest.approx(96000.48)


def test_bad_ledger_returns_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("foo,bar\n1,2\n")
    r = m.scan_ledger(AS_OF, str(bad))
    assert r["ok"] is False and "missing" in r["error"]


def test_plan_maps_each_stage_to_its_tool():
    for a in m.plan_actions(AS_OF)["actions"]:
        assert a["tool"] == m.SEND_TOOL[a["stage"]]
        assert a["needs_owner_approval"] or a["stage"] == 1


def test_firm_send_then_cooldown_then_one_stage_up(tmp_data):
    a = _first(2)
    d = m.draft_message(a["invoice_no"], 2, "en", AS_OF)
    r = m.send_reminder(a["invoice_no"], d["subject"], d["body"], AS_OF)
    assert r["sent"] and any((tmp_data / "outbox").iterdir())
    # Memory: nothing more for this invoice until the cooldown passes...
    plan = m.plan_actions(AS_OF)
    assert not [x for x in plan["actions"] if x["invoice_no"] == a["invoice_no"]]
    assert any(x["invoice_no"] == a["invoice_no"] for x in plan["skipped"])
    # ...and the send tool itself refuses inside the window, even if asked directly.
    assert m.send_legal_notice(a["invoice_no"], "s", "b", a["buyer"], AS_OF)["sent"] is False
    # After 7+ days, exactly one stage up.
    st = json.loads((tmp_data / "state.json").read_text())
    st["sent"][a["invoice_no"]]["at"] = "2026-12-01T10:00:00"
    (tmp_data / "state.json").write_text(json.dumps(st))
    later = [x for x in m.plan_actions(AS_OF)["actions"] if x["invoice_no"] == a["invoice_no"]]
    assert later and later[0]["stage"] == 3


def test_same_stage_not_sent_twice():
    a = _first(2)
    assert m.send_reminder(a["invoice_no"], "s", "b", AS_OF)["sent"]
    assert m.send_reminder(a["invoice_no"], "s", "b", AS_OF)["sent"] is False


def test_legal_notice_needs_exact_buyer_name():
    a = _first(3)
    assert m.send_legal_notice(a["invoice_no"], "s", "b", "Wrong Buyer", AS_OF)["sent"] is False
    assert m.send_legal_notice(a["invoice_no"], "s", "b", a["buyer"], AS_OF)["sent"] is True


def test_stage_skip_refused():
    a = _first(1)
    assert m.send_reminder(a["invoice_no"], "s", "b", AS_OF)["sent"] is False
    assert m.send_gentle_reminder(a["invoice_no"], "s", "b", AS_OF)["sent"] is True


def test_dashboard_and_agent_share_memory():
    a = _first(2)
    approvals.record_sent(a["invoice_no"], 2)  # as the dashboard does after "Approve & send"
    assert not [x for x in m.plan_actions(AS_OF)["actions"] if x["invoice_no"] == a["invoice_no"]]


def test_report_renders_and_lists_waiting():
    a = _first(2)
    m.send_reminder(a["invoice_no"], "s", "b", AS_OF)
    txt = m.recovery_report(AS_OF)
    assert "Needs your decision" in txt and "Waiting" in txt and a["invoice_no"] in txt


def test_casepack_history_oldest_first(tmp_data):
    a = _first(2)
    approvals.log_event("note", buyer=a["buyer"], invoice_no="first")
    approvals.log_event("note", buyer=a["buyer"], invoice_no="second")
    r = m.prepare_case_pack(a["buyer"], AS_OF)
    md = (tmp_data / "casepacks" / r["files"][0].split("/")[-1]).read_text(encoding="utf-8")
    assert md.index("(first)") < md.index("(second)")
