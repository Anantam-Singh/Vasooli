---
name: msmed-recovery
description: Rules for recovering delayed payments owed to Indian micro/small enterprises under the MSMED Act, 2006 (ss.15-18) — who is covered, due dates, statutory interest, escalation ladder and what the agent may never do. Load before computing interest or drafting any reminder.
---

# MSMED delayed-payment recovery

## Coverage
- Supplier must be a **micro or small** enterprise with Udyam registration. Medium enterprises are
  not covered by ss.15-16: no statutory interest claim, gentle reminders only.
- Buyer can be any business or PSU.

## Due date (s.15)
- Agreed credit period, capped at **45 days** from acceptance (or deemed acceptance).
- No agreement: **15 days** from acceptance.

## Interest (s.16)
- Compound interest with **monthly rests** at **3x the RBI bank rate**, from the day after the due date.
- Vasooli method: full months compound at rate/12; leftover days simple interest actual/365 on
  the compounded balance. Partial payments reduce principal.
- Check any figure in the sandbox before quoting it:

```python
from datetime import date, timedelta
import calendar
def add_months(d, m):
    m0 = d.month - 1 + m; y = d.year + m0 // 12; mo = m0 % 12 + 1
    return date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))
def interest(p, due, as_of, bank_rate):
    a = 3 * bank_rate; start = due + timedelta(days=1)
    if p <= 0 or as_of < start: return 0.0
    n = 0
    while add_months(start, n + 1) <= as_of + timedelta(days=1): n += 1
    extra = (as_of - add_months(start, n)).days + 1
    bal = p * (1 + a/1200) ** n * (1 + a/100 * extra/365)
    return round(bal - p, 2)
```

## Escalation ladder
| Stage | Days late | Action | Gate |
|---|---|---|---|
| 1 | 1+ | Gentle reminder | Owner approval unless auto-send is on |
| 2 | 15+ | Firm reminder with interest claim | Owner approval |
| 3 | 30+ | Legal notice | Owner approval + owner types buyer name |
| 4 | 45+ | ODR / Samadhaan case pack | Agent prepares; **owner files** |

Never skip a stage, and wait at least 7 days after a reminder before escalating that invoice.
Never file on the ODR portal. Never invent amounts, dates or sections.

## Citing
Firm reminder: "Sections 15 and 16 of the MSMED Act, 2006". Legal notice: "Sections 15-18" and the
MSE Facilitation Council reference via the MSME ODR portal.
