"""Reset demo state: python -m vasooli.reset_demo

Clears what Vasooli wrote while running (memory incl. payments and holds, audit log, outbox, case packs,
daily reports).
Never touches the ledger.
"""

import shutil

from .config import DATA_DIR


def main() -> None:
    for name in ("state.json", "audit_log.jsonl"):
        (DATA_DIR / name).unlink(missing_ok=True)
    for name in ("outbox", "casepacks", "reports"):
        shutil.rmtree(DATA_DIR / name, ignore_errors=True)
    print("Demo state cleared: memory (sent, payments, holds), audit log, outbox, case packs, reports.")


if __name__ == "__main__":
    main()
