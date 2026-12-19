"""Independent MSMED s.16 interest check, written separately from vasooli/interest.py on purpose.

The agent runs this in the TrueForge sandbox and compares the result with scan_ledger. Two separate
implementations agreeing to the rupee is the evidence; a gap of more than Rs 1 means hold that invoice.
Standard library only.

    python check_interest.py <principal> <due YYYY-MM-DD> <as_of YYYY-MM-DD> <bank_rate_pct> [YYYY-MM-DD:rate ...]
    python check_interest.py 1240000 2026-10-09 2026-12-12 6.25
"""

import calendar
import json
import sys
from datetime import date, timedelta


def parse(d):
    return date.fromisoformat(d)


def month_after(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def rate_on(day, default, changes):
    r = default
    for start, pct in sorted(changes):
        if start <= day:
            r = pct
    return r


def interest(principal, due, as_of, bank_rate, changes=()):
    first = due + timedelta(days=1)                 # interest runs from the day after the due date
    if principal <= 0 or as_of < first:
        return {"days_late": 0, "months": 0, "days": 0, "interest": 0.0}
    n = 0
    while month_after(first, n + 1) <= as_of + timedelta(days=1):   # count whole months elapsed
        n += 1
    bal = principal
    for i in range(n):                                               # monthly rests, 3x bank rate
        bal += bal * 3 * rate_on(month_after(first, i), bank_rate, changes) / 1200
    tail_start = month_after(first, n)
    days = (as_of - tail_start).days + 1
    bal += bal * 3 * rate_on(tail_start, bank_rate, changes) / 100 * days / 365
    return {"days_late": (as_of - first).days + 1, "months": n, "days": days,
            "interest": round(bal - principal, 2)}


if __name__ == "__main__":
    p, due, as_of, rate, *rest = sys.argv[1:]
    changes = [(parse(c.split(":")[0]), float(c.split(":")[1])) for c in rest]
    print(json.dumps(interest(float(p), parse(due), parse(as_of), float(rate), changes)))
