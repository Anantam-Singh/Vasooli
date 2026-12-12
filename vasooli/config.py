"""Settings loaded from environment variables (or a .env file next to app.py)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    # RBI Bank Rate in percent. 6.25 after the 4 Dec 2026 MPC. Verify before demo.
    bank_rate_pct: float = float(os.getenv("VASOOLI_BANK_RATE", "6.25"))
    # "micro" | "small" | "medium" — ss.15-16 MSMED Act cover micro and small only.
    supplier_type: str = os.getenv("VASOOLI_SUPPLIER_TYPE", "micro")
    supplier_name: str = os.getenv("VASOOLI_SUPPLIER_NAME", "Sharma Steel Fabricators")
    supplier_udyam: str = os.getenv("VASOOLI_SUPPLIER_UDYAM", "UDYAM-OD-19-0012345")
    supplier_email: str = os.getenv("VASOOLI_SUPPLIER_EMAIL", "accounts@sharmasteel.example")
    # OpenAI-compatible endpoint, e.g. TrueFoundry AI Gateway.
    llm_base_url: str = os.getenv("VASOOLI_LLM_BASE_URL", "")
    llm_api_key: str = os.getenv("VASOOLI_LLM_API_KEY", "")
    llm_model: str = os.getenv("VASOOLI_LLM_MODEL", "")
    # Allow stage-1 gentle reminders to go without approval.
    auto_send_gentle: bool = os.getenv("VASOOLI_AUTO_SEND_GENTLE", "false").lower() == "true"

    @property
    def statutory_rate_pct(self) -> float:
        return 3 * self.bank_rate_pct

    @property
    def covered_by_msmed(self) -> bool:
        return self.supplier_type.lower() in {"micro", "small"}

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_model)


def get_settings() -> Settings:
    return Settings()
