"""Register the vasooli MCP server and the vasooli agent on a local TrueForge via its HTTP API.

Usage: python trueforge/register.py [model]   (default google-gemini/gemini-3-5-flash-lite)
Needs: TrueForge on :8790 with a model provider configured, MCP server on :8765.
Re-runnable: replaces the MCP server and updates the agent if it exists.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8790/api/v1"
MCP_URL = "http://127.0.0.1:8765/mcp"
MODEL = sys.argv[1] if len(sys.argv) > 1 else "google-gemini/gemini-3-5-flash-lite"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from vasooli.config import get_settings  # noqa: E402  (reads VASOOLI_AUTO_SEND_GENTLE from .env)

AUTO_SEND_GENTLE = get_settings().auto_send_gentle


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    mcp = {"manifest": {"type": "remote", "name": "vasooli", "url": MCP_URL,
                        "description": "Vasooli: MSMED Act delayed-payment recovery tools (ledger, interest, drafts, gated sends)."}}
    st, res = call("PUT", "/settings/mcp-servers", mcp)
    print("mcp server:", st, res.get("error", ""))
    st, tools = call("GET", "/mcp-servers/vasooli/tools")
    print("tools:", st, [t.get("name") for t in tools.get("data", [])] if st == 200 else tools)

    manifest = {
        "model": {"type": "fixed", "name": MODEL, "params": {"temperature": 0.2}},
        "instructions": (ROOT / "agent_instructions.md").read_text(encoding="utf-8"),
        "mcp_servers": [{
            "name": "vasooli",
            "enable_tools": ["@all"],
            "preload": True,
            # Named explicitly, so the gate holds even if annotations are ignored. The firm reminder and the
            # legal notice always pause; the gentle reminder pauses unless the owner turned on auto-send.
            "require_approval_for_tools": ["@destructive", "send_reminder", "send_legal_notice"]
                                          + ([] if AUTO_SEND_GENTLE else ["send_gentle_reminder"]),
        }],
        "config": {"dynamic_sub_agents": {"enabled": True},
                   "context_management": {"compaction": {"enabled": True}, "large_tool_response": {"enabled": True}},
                   "generative_ui": {"enabled": True}},
    }
    body = {"name": "vasooli", "description": "Recovers delayed MSME payments under the MSMED Act; asks before any send.",
            "manifest": manifest}
    st, res = call("POST", "/agents", body)
    if st == 409:
        _, agents = call("GET", "/agents?agent_name=vasooli")
        aid = next(a["id"] for a in agents["data"] if a["name"] == "vasooli")
        st, res = call("PUT", f"/agents/{aid}", {"description": body["description"], "manifest": manifest})
    print("agent:", st, res.get("data", {}).get("id", res))


if __name__ == "__main__":
    main()
