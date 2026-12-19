"""Reset demo state: python -m vasooli.reset_demo

Clears what Vasooli wrote while running (memory incl. payments and holds, audit log, outbox, case packs,
daily reports).
Never touches the ledger.
"""

import shutil

from .config import DATA_DIR


def main() -> None:
    for name in ("state.json", "audit_log.jsonl", "consent.json", "sms_queue.jsonl", "sms_log.jsonl", "grievances.json"):
        (DATA_DIR / name).unlink(missing_ok=True)
    for name in ("outbox", "casepacks", "reports", "sms_outbox"):
        shutil.rmtree(DATA_DIR / name, ignore_errors=True)
    print("Demo state cleared: memory, consent, audit log, outbox, case packs, reports, SMS queue and log.")


if __name__ == "__main__":
    main()
