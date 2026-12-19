"""Set up Vasooli on a local TrueForge through its HTTP API. Re-runnable.

Usage: python trueforge/register.py [model]

What it configures, depending on what .env has:
- TFY_GATEWAY_BASE_URL + TFY_API_KEY + TFY_GATEWAY_MODELS -> a `truefoundry` model provider, so every
  agent call goes through TrueFoundry AI Gateway (budgets, rate limits, traces, guardrails). The agent
  runs on the first gateway model. With 3+ models, VASOOLI_AUTO_ROUTE=true lets TrueForge route each
  turn to the cheapest suitable one.
- DAYTONA_API_KEY -> a Daytona sandbox, the msmed-recovery skill (pulled from this repo on GitHub)
  and sandbox on for the agent, so it re-checks interest by running code it writes itself.
- Always: the vasooli MCP server, approval gates on every send tool and on record_payment, and
  dynamic sub-agents.
Without the gateway variables it falls back to the model named on the command line
(default google-gemini/gemini-3-5-flash-lite, set up in the TrueForge UI).
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from vasooli.config import get_settings  # noqa: E402  (also loads .env into os.environ)

BASE = os.getenv("TRUEFORGE_URL", "http://localhost:8790") + "/api/v1"
MCP_URL = "http://127.0.0.1:8765/mcp"
REPO_URL = os.getenv("VASOOLI_REPO_URL", "https://github.com/Anantam-Singh/Vasooli")
S = get_settings()


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _short(res):
    return res.get("error") or res.get("message") or ""


def model_name(model_id: str) -> str:
    """Gateway ids look like 'google-main/gemini-3-5-flash'; TrueForge names must be [a-z0-9-]."""
    n = re.sub(r"[^a-z0-9]+", "-", model_id.lower()).strip("-")
    return (n if n[:1].isalpha() else "m-" + n)[:64]


def setup_gateway() -> list[str]:
    url, key = os.getenv("TFY_GATEWAY_BASE_URL", ""), os.getenv("TFY_API_KEY", "")
    models = [m.strip() for m in os.getenv("TFY_GATEWAY_MODELS", "").split(",") if m.strip()]
    if not (url and key and models):
        print("gateway: skipped (set TFY_GATEWAY_BASE_URL, TFY_API_KEY, TFY_GATEWAY_MODELS in .env)")
        return []
    manifest = {"type": "truefoundry", "base_url": url, "auth": {"api_key": key},
                "models": [{"model_id": m, "name": model_name(m), "properties": {}} for m in models]}
    st, res = call("PUT", "/settings/model-providers", {"manifest": manifest})
    print("gateway provider:", st, _short(res))
    return [f"truefoundry/{model_name(m)}" for m in models] if st in (200, 201) else []


def setup_sandbox() -> bool:
    key = os.getenv("DAYTONA_API_KEY", "")
    if not key:
        print("sandbox: skipped (set DAYTONA_API_KEY in .env to let the agent run code)")
        return False
    st, res = call("PUT", "/settings/sandbox-providers", {"manifest": {
        "type": "daytona", "auth": {"api_key": key}, "exec_timeout_ms": 60000,
        "auto_stop_interval_in_minutes": 15, "auto_archive_interval_in_minutes": 60,
        "auto_delete_interval_in_minutes": 120}})
    print("sandbox provider:", st, _short(res))
    if st not in (200, 201):
        return False
    skill = {"type": "git", "name": "msmed-recovery", "url": REPO_URL, "path": "skills/msmed-recovery",
             "ref": os.getenv("VASOOLI_REPO_REF", "main"),
             "description": "MSMED Act recovery rules and an independent s.16 interest checker to run in the sandbox."}
    st, res = call("POST", "/settings/skills", {"manifest": skill})
    if st == 409:
        st, res = call("PUT", "/settings/skills/msmed-recovery", {"manifest": skill})
    print("skill msmed-recovery:", st, _short(res))
    return st in (200, 201)


def main():
    st, res = call("PUT", "/settings/mcp-servers", {"manifest": {
        "type": "remote", "name": "vasooli", "url": MCP_URL,
        "description": "Vasooli: MSMED Act delayed-payment recovery tools (ledger, interest, law, inbox, gated sends)."}})
    print("mcp server:", st, _short(res))
    st, tools = call("GET", "/mcp-servers/vasooli/tools")
    print("tools:", st, [t.get("name") for t in tools.get("data", [])] if st == 200 else tools)

    gateway_models = setup_gateway()
    sandbox = setup_sandbox()

    if gateway_models and len(gateway_models) >= 3 and os.getenv("VASOOLI_AUTO_ROUTE", "").lower() == "true":
        model = {"type": "auto", "candidate_models": gateway_models[:10]}
    elif gateway_models:
        model = {"type": "fixed", "name": gateway_models[0], "params": {"temperature": 0.2}}
    else:
        model = {"type": "fixed", "name": sys.argv[1] if len(sys.argv) > 1 else "google-gemini/gemini-3-5-flash-lite",
                 "params": {"temperature": 0.2}}
    print("model:", model.get("name") or model["candidate_models"])

    # Named explicitly, so the gates hold even if tool annotations are ignored.
    gated = ["@destructive", "send_reminder", "send_legal_notice", "record_payment"]
    if not S.auto_send_gentle:
        gated.append("send_gentle_reminder")

    manifest = {
        "model": model,
        "instructions": (ROOT / "agent_instructions.md").read_text(encoding="utf-8"),
        "mcp_servers": [{"name": "vasooli", "enable_tools": ["@all"], "preload": True,
                         "require_approval_for_tools": gated}],
        "config": {
            "dynamic_sub_agents": {"enabled": True},
            "sandbox": {"enabled": sandbox, "file_downloads": True},
            "context_management": {"compaction": {"enabled": True}, "large_tool_response": {"enabled": True}},
            "generative_ui": {"enabled": True},
            "ask_user_questions": {"enabled": True},
        },
    }
    if sandbox:
        manifest["skills"] = [{"name": "msmed-recovery", "preload": False}]

    body = {"name": "vasooli", "description": "Recovers delayed MSME payments under the MSMED Act; asks before any send.",
            "manifest": manifest}
    st, res = call("POST", "/agents", body)
    if st == 409:
        _, agents = call("GET", "/agents?agent_name=vasooli")
        aid = next(a["id"] for a in agents["data"] if a["name"] == "vasooli")
        st, res = call("PUT", f"/agents/{aid}", {"description": body["description"], "manifest": manifest})
    print("agent:", st, res.get("data", {}).get("id", res))
    print("approval required for:", ", ".join(gated))


if __name__ == "__main__":
    main()
