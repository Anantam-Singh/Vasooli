"""Thin OpenAI-compatible client. Point it at TrueFoundry AI Gateway via .env.

Returns None whenever the LLM isn't configured or the call fails, so callers can
fall back to templates and the demo never breaks.
"""

from __future__ import annotations

import json
import urllib.request

from .config import get_settings


def complete(system: str, user: str, max_tokens: int = 600) -> str | None:
    s = get_settings()
    if not s.llm_enabled:
        return None
    payload = {
        "model": s.llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        s.llm_base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {s.llm_api_key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = json.loads(resp.read())
        return body["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
