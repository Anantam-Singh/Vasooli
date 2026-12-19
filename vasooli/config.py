"""Settings loaded from environment variables (or a .env file next to app.py)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date, datetime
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
    # Model access. Preferred: TrueFoundry AI Gateway (TFY_*), which adds budgets, rate limits, traces,
    # guardrails and model fallback. VASOOLI_LLM_* is a plain OpenAI-compatible override.
    llm_base_url: str = os.getenv("VASOOLI_LLM_BASE_URL") or os.getenv("TFY_GATEWAY_BASE_URL", "")
    llm_api_key: str = os.getenv("VASOOLI_LLM_API_KEY") or os.getenv("TFY_API_KEY", "")
    # Comma-separated: first is primary, the rest are fallbacks tried in order (e.g. an Indic model last).
    llm_models_csv: str = os.getenv("VASOOLI_LLM_MODEL") or os.getenv("TFY_GATEWAY_MODELS", "")
    # Optional UPI ID: every reminder carries a one-tap UPI payment link for the exact amount due.
    upi_id: str = os.getenv("VASOOLI_UPI_ID", "")
    # Past RBI bank-rate changes, "YYYY-MM-DD:rate,..." (each rate applies from its date). Empty = single rate.
    bank_rate_history: str = os.getenv("VASOOLI_BANK_RATE_HISTORY", "")
    # Sending: "simulate" (default, .eml in data/outbox) or "smtp" (real email; credentials in .env only).
    send_mode: str = os.getenv("VASOOLI_SEND_MODE", "simulate").lower()
    smtp_host: str = os.getenv("VASOOLI_SMTP_HOST", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("VASOOLI_SMTP_PORT", "587"))
    smtp_user: str = os.getenv("VASOOLI_SMTP_USER", "")
    smtp_password: str = os.getenv("VASOOLI_SMTP_PASSWORD", "")
    # Demo safety: deliver every real email to this inbox instead of the buyer (original recipient in the
    # subject). Leave empty only for real use, and then only addresses in the allowlist get mail.
    redirect_to: str = os.getenv("VASOOLI_REDIRECT_TO", "")
    email_allowlist_csv: str = os.getenv("VASOOLI_EMAIL_ALLOWLIST", "")
    # Basic-phone channel (AI for Bharat). Synthetic demo numbers; set real ones in .env.
    owner_phone: str = os.getenv("VASOOLI_OWNER_PHONE", "9000000001")
    sahayak_phone: str = os.getenv("VASOOLI_SAHAYAK_PHONE", "9000000002")
    sms_lang: str = os.getenv("VASOOLI_SMS_LANG", "hi")
    ui_lang: str = os.getenv("VASOOLI_UI_LANG", "en")   # dashboard and phone-call language: en, hi or or
    # Reading replies: IMAP if configured, else .eml files dropped in data/inbox/.
    imap_host: str = os.getenv("VASOOLI_IMAP_HOST", "imap.gmail.com")
    # Allow stage-1 gentle reminders to go without approval.
    auto_send_gentle: bool = os.getenv("VASOOLI_AUTO_SEND_GENTLE", "false").lower() == "true"

    @property
    def statutory_rate_pct(self) -> float:
        return 3 * self.bank_rate_pct

    @property
    def covered_by_msmed(self) -> bool:
        return self.supplier_type.lower() in {"micro", "small"} and self.udyam_format_ok

    @property
    def llm_models(self) -> list[str]:
        return [m.strip() for m in self.llm_models_csv.split(",") if m.strip()]

    @property
    def llm_model(self) -> str:
        return self.llm_models[0] if self.llm_models else ""

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_models)

    @property
    def via_truefoundry(self) -> bool:
        return "truefoundry" in self.llm_base_url or bool(os.getenv("TFY_GATEWAY_BASE_URL"))

    @property
    def email_allowlist(self) -> set[str]:
        return {e.strip().lower() for e in self.email_allowlist_csv.split(",") if e.strip()}

    @property
    def udyam_format_ok(self) -> bool:
        """UDYAM-<state 2 letters>-<district 2 digits>-<7 digits>. Format only; not a portal lookup."""
        return bool(re.fullmatch(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", self.supplier_udyam.strip().upper()))

    @property
    def rate_schedule(self) -> list[tuple[date, float]]:
        """[(effective_from, bank_rate_pct), ...] sorted; empty when no history is configured."""
        out = []
        for part in self.bank_rate_history.split(","):
            if ":" in part:
                d, r = part.split(":", 1)
                out.append((datetime.strptime(d.strip(), "%Y-%m-%d").date(), float(r)))
        return sorted(out)


def get_settings() -> Settings:
    return Settings()
