# Running Vasooli on TrueForge

Two processes, the Vasooli MCP server (Python) and TrueForge (Node 22.14+), then one setup script.

```bash
# 1. MCP server: http://127.0.0.1:8765/mcp
.venv\Scripts\python -m vasooli.mcp_server

# 2. TrueForge: http://localhost:8790
#    TrueForge blocks private addresses by default (SSRF guard); allow only the local MCP host.
#    PowerShell:  $env:OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]'; npx @truefoundry/trueforge@0.189.0
OUTBOUND_URL_ALLOWED_HOSTS='["127.0.0.1"]' npx @truefoundry/trueforge@0.189.0
```

## One-time setup

1. **Model** (in the TrueForge UI): Settings → Models → pick a provider with a free tier (we use
   Google Gemini with a free Google AI Studio key) and paste your own key. The free tier allows about
   20 requests per model per day; one run uses 5-8, so pass another model to register.py if you hit 429.
2. **Connector + agent** (script):
   ```bash
   .venv\Scripts\python trueforge/register.py          # default model google-gemini/gemini-3-5-flash-lite
   ```
   It registers the `vasooli` MCP server and saves the **vasooli** agent with
   `trueforge/agent_instructions.md`, sub-agents, compaction and large-tool-result handling on.
   Approval is required for `send_reminder`, `send_legal_notice` and (unless
   `VASOOLI_AUTO_SEND_GENTLE=true` in `.env`) `send_gentle_reminder`. Re-run it after changing either.
3. **Skill + sandbox** (optional, Round 2): Settings → Sandbox providers → Daytona; then Settings →
   Skills → Import from GitHub → this repo's `skills/msmed-recovery`.

## Try it

In TrueForge: **Agents → vasooli → Chat**, then:

> Run today's recovery for Sharma Steel. Use as_of 2026-12-12. Then send the firm reminder to Utkal Power.

The agent scans, checks every interest figure, plans, drafts, then **pauses** with
"Tool Approval Required for send_reminder" and the full email. **Approve once** → an `.eml` lands in
`data/outbox/`, the audit log records it, and the agent ends with `recovery_report`.

Reset between demo runs (clears memory, audit log, outbox and case packs; never the ledger):

```bash
.venv\Scripts\python -m vasooli.reset_demo
```
