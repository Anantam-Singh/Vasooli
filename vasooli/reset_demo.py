"""Reset demo state: python -m vasooli.reset_demo

Clears what Vasooli wrote while running (memory, audit log, outbox, case packs).
Never touches the ledger.
"""

import shutil

from .config import DATA_DIR


def main() -> None:
    for name in ("state.json", "audit_log.jsonl"):
        (DATA_DIR / name).unlink(missing_ok=True)
    for name in ("outbox", "casepacks"):
        shutil.rmtree(DATA_DIR / name, ignore_errors=True)
    print("Demo state cleared: memory, audit log, outbox and case packs.")


if __name__ == "__main__":
    main()
