from datetime import date

import pytest

from vasooli.interest import due_date, statutory_interest


def test_due_date_caps_at_45_days():
    assert due_date(date(2026, 8, 25), 60) == date(2026, 10, 9)


def test_due_date_defaults_to_15_days():
    assert due_date(date(2026, 9, 15), None) == date(2026, 9, 30)


def test_due_date_respects_shorter_agreement():
    assert due_date(date(2026, 10, 28), 15) == date(2026, 11, 12)


def test_no_interest_before_due():
    r = statutory_interest(100000, date(2026, 12, 31), date(2026, 12, 12), 6.25)
    assert r.interest == 0 and r.days_late == 0


def test_one_full_month_compounds_at_three_x_bank_rate():
    # Due 31 Oct → interest runs 1 Nov..30 Nov = exactly one month.
    r = statutory_interest(100000, date(2026, 10, 31), date(2026, 11, 30), 6.25)
    assert r.full_months == 1 and r.extra_days == 0
    assert r.interest == pytest.approx(100000 * 0.1875 / 12, abs=0.01)


def test_two_months_compound():
    r = statutory_interest(100000, date(2026, 9, 30), date(2026, 11, 30), 6.25)
    assert r.full_months == 2
    assert r.interest == pytest.approx(100000 * ((1 + 0.1875 / 12) ** 2 - 1), abs=0.01)


def test_partial_days_simple_on_top():
    r = statutory_interest(100000, date(2026, 10, 31), date(2026, 12, 10), 6.25)
    assert r.full_months == 1 and r.extra_days == 10
    expected = 100000 * (1 + 0.1875 / 12) * (1 + 0.1875 * 10 / 365) - 100000
    assert r.interest == pytest.approx(expected, abs=0.01)
    assert r.days_late == 40
