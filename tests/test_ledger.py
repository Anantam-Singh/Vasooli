from datetime import date

from vasooli.config import DATA_DIR, get_settings
from vasooli.escalation import Stage, draft, next_stage
from vasooli.ledger import assess, load_ledger

AS_OF = date(2026, 12, 12)


def _df():
    return assess(load_ledger(DATA_DIR / "sample_ledger.csv"), AS_OF, 6.25)


def test_sample_loads_and_flags_overdue():
    df = _df()
    assert len(df) == 12
    assert (df["status"] == "overdue").sum() >= 5
    assert df.loc[df["invoice_no"] == "SSF/26-27/137", "status"].item() == "paid"
    assert df.loc[df["invoice_no"] == "SSF/26-27/149", "status"].item() == "not due"


def test_partial_payment_reduces_principal():
    df = _df()
    assert df.loc[df["invoice_no"] == "SSF/26-27/108", "outstanding"].item() == 212500


def test_long_credit_terms_are_capped():
    df = _df()
    assert bool(df.loc[df["invoice_no"] == "SSF/26-27/115", "credit_capped"].item())


def test_ladder_never_skips_a_stage():
    assert next_stage(90, 0) == Stage.GENTLE
    assert next_stage(90, 2) == Stage.LEGAL_NOTICE
    assert next_stage(5, 1) == Stage.NONE


def test_template_draft_contains_facts():
    df = _df()
    row = df[df["invoice_no"] == "SSF/26-27/101"].iloc[0]
    subject, body, source = draft(row, Stage.FIRM, get_settings(), "en")
    assert source == "template"
    assert "SSF/26-27/101" in subject and "MSMED" in body and "₹4,85,000.00" in body
