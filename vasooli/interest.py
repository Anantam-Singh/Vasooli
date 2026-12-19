"""MSMED Act ss.15-16: due dates and statutory interest. Pure functions, no I/O.

Prototype encoding of the rules — not legal advice. Verify against the MSMED (Amendment) Act, 2026 before relying on it.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

MAX_AGREED_DAYS = 45      # s.15 proviso: agreed period may not exceed 45 days
DEFAULT_DAYS = 15         # s.2(b) appointed day: 15 days from acceptance when nothing agreed


def due_date(acceptance: date, agreed_days: int | None) -> date:
    """Last day the buyer may pay without interest (s.15)."""
    if agreed_days is None or agreed_days <= 0:
        return acceptance + timedelta(days=DEFAULT_DAYS)
    return acceptance + timedelta(days=min(agreed_days, MAX_AGREED_DAYS))


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


@dataclass(frozen=True)
class InterestResult:
    principal: float
    days_late: int
    full_months: int
    extra_days: int
    annual_rate_pct: float
    interest: float

    @property
    def total_claim(self) -> float:
        return round(self.principal + self.interest, 2)


RateSchedule = list[tuple[date, float]]   # [(effective_from, bank_rate_pct), ...]


def bank_rate_on(d: date, default_pct: float, schedule: RateSchedule | None = None) -> float:
    """Bank rate in force on day d: the latest schedule entry on or before d, else the default."""
    rate = None
    for start, pct in sorted(schedule or []):
        if start <= d:
            rate = pct
    return default_pct if rate is None else rate


def statutory_interest(
    principal: float,
    due: date,
    as_of: date,
    bank_rate_pct: float,
    schedule: RateSchedule | None = None,
) -> InterestResult:
    """Compound interest with monthly rests at 3x bank rate from the day after `due` to `as_of`.

    Whole months compound at (rate/12); leftover days accrue simple interest on the
    compounded balance (actual/365). With a `schedule` of past RBI bank-rate changes, each month uses
    the rate in force on its first day (and the leftover days the rate on their first day); without one,
    `bank_rate_pct` applies throughout. `schedule` dates before the first entry use `bank_rate_pct`.
    """
    start = due + timedelta(days=1)
    annual = 3 * bank_rate_on(as_of, bank_rate_pct, schedule)
    if principal <= 0 or as_of < start:
        return InterestResult(round(max(principal, 0), 2), 0, 0, 0, annual, 0.0)

    days_late = (as_of - start).days + 1
    months = 0
    while _add_months(start, months + 1) <= as_of + timedelta(days=1):
        months += 1
    anchor = _add_months(start, months)
    extra_days = (as_of - anchor).days + 1 if as_of >= anchor else 0

    balance = principal
    for i in range(months):
        balance *= 1 + 3 * bank_rate_on(_add_months(start, i), bank_rate_pct, schedule) / 100 / 12
    balance *= 1 + 3 * bank_rate_on(anchor, bank_rate_pct, schedule) / 100 * extra_days / 365
    interest = round(balance - principal, 2)
    return InterestResult(round(principal, 2), days_late, months, extra_days, annual, interest)
