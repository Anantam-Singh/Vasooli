"""District view for the first rollout (Khordha, Odisha): what the District Industries Centre would see.

Pillar 06 (Scale & operations) with real numbers instead of claims:
  - a synthetic portfolio of micro and small enterprises across Khordha's blocks, each with its own ledger;
  - every ledger assessed with the same code the owner uses, timed (peak-day throughput);
  - an SMS burst pushed through the real offline queue, timed;
  - running cost per enterprise per month.
Privacy (pillar 01): the officer sees totals only. No enterprise, buyer or invoice is named, and any group
with fewer than K_MIN enterprises is hidden so no single business can be picked out.
"""

from __future__ import annotations

import io
import random
import time
from datetime import date, timedelta

import pandas as pd

from .ledger import assess, load_ledger

BLOCKS = ["Bhubaneswar", "Jatni", "Khordha", "Balianta", "Balipatna", "Banapur", "Begunia", "Bolagarh",
          "Chilika", "Tangi"]
BUYER_TYPES = [("private", 0.6), ("large", 0.15), ("state_psu", 0.15), ("cpse", 0.10)]
K_MIN = 5                     # hide any group smaller than this
SMS_PER_ENTERPRISE = 30       # per month: summaries, codes, approvals, replies
SMS_COST_RS = (0.15, 0.25)    # bulk transactional SMS, per message (estimate)
SERVER_RS_MONTH = 1000        # one small cloud VM


def generate(n: int = 200, as_of: date = date(2026, 12, 19), seed: int = 7) -> list[dict]:
    """n synthetic enterprises, each with a ledger CSV. Deterministic for a given seed."""
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        good_payers = rnd.random() < 0.3          # some enterprises sell only to buyers who pay on time
        rows = ["invoice_no,buyer_name,buyer_type,invoice_date,acceptance_date,agreed_credit_days,amount,"
                "amount_paid,last_stage_sent"]
        for j in range(rnd.randint(8, 40)):
            btype = rnd.choices([b for b, _ in BUYER_TYPES], [w for _, w in BUYER_TYPES])[0]
            inv_d = as_of - timedelta(days=rnd.randint(5, 220))
            amount = round(min(1_500_000, max(15_000, rnd.lognormvariate(11.8, 0.9))), -2)
            r = rnd.random() * (0.5 if good_payers else 1.0)
            paid = amount if r < 0.55 else round(amount * rnd.uniform(0.2, 0.8), -2) if r < 0.7 else 0
            rows.append(f"E{i:03d}/{j},Buyer {rnd.randint(1, 60)},{btype},{inv_d:%d-%m-%Y},"
                        f"{inv_d + timedelta(days=rnd.randint(0, 4)):%d-%m-%Y},{rnd.choice([0, 30, 45, 60, 90])},"
                        f"{amount},{paid},0")
        out.append({"id": f"E{i:03d}", "block": rnd.choice(BLOCKS), "type": "micro" if rnd.random() < 0.8 else "small",
                    "csv": "\n".join(rows)})
    return out


def assess_portfolio(enterprises: list[dict], as_of: date, bank_rate_pct: float) -> dict:
    """Run every ledger through the owner's own code; return district totals and timing."""
    t0 = time.perf_counter()
    per, by_type = [], []
    n_invoices = 0
    for e in enterprises:
        f = io.StringIO(e["csv"])
        f.name = f"{e['id']}.csv"
        df = assess(load_ledger(f), as_of, bank_rate_pct)
        n_invoices += len(df)
        od = df[df["status"] == "overdue"]
        per.append({"block": e["block"], "type": e["type"], "has_overdue": len(od) > 0,
                    "principal": float(od["outstanding"].sum()), "interest": float(od["interest"].sum()),
                    "odr_ready": float(od[od["days_late"] > 45]["total_claim"].sum()),
                    "days_late_mean": float(od["days_late"].mean()) if len(od) else 0.0})
        for bt, g in od.groupby("buyer_type"):
            by_type.append({"buyer_type": bt, "enterprise": e["id"], "amount": float(g["total_claim"].sum()),
                            "days_late": float(g["days_late"].mean())})
    secs = time.perf_counter() - t0
    p = pd.DataFrame(per)
    blocks = (p.groupby("block").agg(enterprises=("block", "size"), with_overdue=("has_overdue", "sum"),
                                     principal=("principal", "sum"), interest=("interest", "sum"),
                                     odr_ready=("odr_ready", "sum")).reset_index())
    hidden_blocks = int((blocks["enterprises"] < K_MIN).sum())
    blocks = blocks[blocks["enterprises"] >= K_MIN].sort_values("principal", ascending=False)
    t = pd.DataFrame(by_type)
    types = (t.groupby("buyer_type").agg(enterprises=("enterprise", "nunique"), amount=("amount", "sum"),
                                         days_late=("days_late", "mean")).reset_index())
    types = types[types["enterprises"] >= K_MIN].sort_values("days_late", ascending=False)
    return {
        "enterprises": len(enterprises), "invoices": n_invoices, "with_overdue": int(p["has_overdue"].sum()),
        "principal": float(p["principal"].sum()), "interest": float(p["interest"].sum()),
        "odr_ready": float(p["odr_ready"].sum()), "seconds": secs,
        "invoices_per_sec": n_invoices / secs if secs else 0.0, "blocks": blocks, "buyer_types": types,
        "hidden_groups": hidden_blocks,
    }


def sms_burst(n: int = 300, as_of: str = "2026-12-19") -> dict:
    """Push n owner SMS through the real queue (stored first, then processed in order), timed. Sandboxed."""
    from . import sms
    from .drills import OWNER, sandbox
    cmds = ["BAKAYA", "LIST", "HAAL 115", "MADAD"]
    with sandbox():
        t0 = time.perf_counter()
        for i in range(n):
            sms.receive(OWNER, cmds[i % len(cmds)], msg_id=f"burst{i}", online=False, as_of=as_of)
        stored = time.perf_counter() - t0
        sms.process_pending(as_of)
        total = time.perf_counter() - t0
        replies = len(sms.log())
    return {"messages": n, "replies": replies, "store_ms_each": stored / n * 1000, "seconds": total,
            "per_sec": n / total if total else 0.0}


def monthly_cost(enterprises: int) -> dict:
    lo, hi = (enterprises * SMS_PER_ENTERPRISE * c for c in SMS_COST_RS)
    return {"sms_low": lo, "sms_high": hi, "server": SERVER_RS_MONTH,
            "per_enterprise_low": (lo + SERVER_RS_MONTH) / enterprises,
            "per_enterprise_high": (hi + SERVER_RS_MONTH) / enterprises}
