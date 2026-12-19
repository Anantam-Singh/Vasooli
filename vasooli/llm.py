"""OpenAI-compatible client, meant to sit behind TrueFoundry AI Gateway.

- Tries each configured model in order (primary, then fallbacks), so a 429 or outage on one provider
  doesn't stop drafting.
- Tags every request with `x-tfy-metadata` so the gateway's traces, budgets and rate-limit rules can be
  sliced by app, purpose and stage.
- Returns None whenever nothing is configured or every model fails, so callers fall back to the fixed
  legal templates and the demo never breaks.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from .config import get_settings

LAST_CALL: dict = {}   # model that answered and any errors on the way; shown in the UI and audit log


def complete(system: str, user: str, max_tokens: int = 600, purpose: str = "draft",
             metadata: dict | None = None) -> str | None:
    s = get_settings()
    LAST_CALL.clear()
    if not s.llm_enabled:
        return None
    tags = {"app": "vasooli", "purpose": purpose, **{k: str(v) for k, v in (metadata or {}).items()}}
    errors = []
    for model in s.llm_models:
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        req = urllib.request.Request(
            s.llm_base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {s.llm_api_key}",
                     "x-tfy-metadata": json.dumps(tags)},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                body = json.loads(resp.read())
            text = (body["choices"][0]["message"]["content"] or "").strip()
            if text:
                LAST_CALL.update(model=model, fallbacks_used=len(errors), errors=errors)
                return text
            errors.append(f"{model}: empty reply")
        except urllib.error.HTTPError as e:
            errors.append(f"{model}: HTTP {e.code}")
        except Exception as e:  # noqa: BLE001  (timeout, DNS, bad JSON)
            errors.append(f"{model}: {type(e).__name__}")
    LAST_CALL.update(model=None, errors=errors)
    return None
