# Running Vasooli on TrueForge

Two processes: the Vasooli MCP server (Python) and TrueForge (Node 22.14+).

```bash
# 1. MCP server: http://127.0.0.1:8765/mcp
.venv\Scripts\python -m vasooli.mcp_server

# 2. TrueForge: http://localhost:8790
#    TrueForge blocks private addresses by default (SSRF guard); allow only the local MCP host.
#    PowerShell:  $env:OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]'; npx @truefoundry/trueforge@0.189.0
OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]' npx @truefoundry/trueforge@0.189.0

# 3. Register the connector + agent (after adding a model key in the UI)
.venv\Scripts\python trueforge/register.py
```

## One-time setup in the TrueForge UI

1. **Model**: Settings → Models. Pick a provider with a free tier (Google Gemini via AI Studio, or Groq)
   and paste your own key. To route through TrueFoundry AI Gateway, use an OpenAI-compatible provider
   with the gateway base URL instead.
2. **Connector**: Settings → Connectors → **Add MCP Server**.
   Name `vasooli`, URL `http://127.0.0.1:8765/mcp`, no auth.
3. **Skill** (optional, needs a sandbox): Settings → Skills → Import from GitHub → this repo's
   `skills/msmed-recovery`. Sandbox: Settings → Sandbox providers → Daytona (free key).
4. **Build Agent**:
   - Instructions: paste `trueforge/agent_instructions.md`.
   - MCP Servers: `vasooli`, all tools. Check the shields: `send_reminder` and `send_legal_notice`
     must show **approval required** (they're labelled write/destructive, so this is the default).
   - Runtime: Dynamic sub-agents on, compaction on, Generative UI on.
   - Save as **vasooli**.

## Try it

> Run today's recovery for Sharma Steel. Use as_of 2026-12-12. Send the firm reminder to Utkal Power.

The agent scans, plans, drafts, then **pauses** on `send_reminder` with Allow / Deny.
Allow → an `.eml` lands in `data/outbox/`, the audit log records it, and the agent ends with
`recovery_report`.

Reset between demo runs: delete `data/state.json`, `data/audit_log.jsonl` and `data/outbox/`.
