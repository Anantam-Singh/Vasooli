"""Build the Round 1 pitch deck on the official Code Relay 5.0 template.

Usage: python build_deck.py <template.pptx> <out.pptx> [team.json]
team.json (optional): {"team_name": ..., "college": ..., "members": [{"role","name","email","phone","year"}],
                       "repo": ..., "video": ...}
"""

import json
import sys
from copy import deepcopy

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

CRIMSON, NAVY, MAROON, PINK = "A3122A", "30436B", "6B0F25", "C0466A"
GREY, SAND, BG, INK, WHITE = "7C8091", "E4DCD1", "F7F2EC", "1C2238", "FFFFFF"
GREEN = "2E7D4F"
FONT = "Calibri"

TEAM = {
    "team_name": "[TEAM NAME]", "college": "BIT Mesra",
    "members": [{"role": "TEAM LEAD", "name": "Prakhar", "email": "", "phone": "", "year": "3rd"}],
    "repo": "github.com/Anantam-Singh/Vasooli", "video": "[demo video link]",
}


def rgb(h):
    return RGBColor.from_string(h)


def box(slide, x, y, w, h, fill=WHITE, line=SAND, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if fill:
        s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if name:
        s.name = name
    s.text_frame.text = ""
    return s


def text(slide, x, y, w, h, paras, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=4, margin=0.0):
    """paras: list of str | list of runs [(text, {opts})] | dict(text/runs, size, color, bold, bullet)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(spacing)
        if isinstance(p, str):
            p = {"runs": [(p, {})]}
        elif isinstance(p, list):
            p = {"runs": p}
        elif "text" in p:
            p = {**p, "runs": [(p["text"], {})]}
        for t, o in p["runs"]:
            r = para.add_run()
            r.text = t
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("size", p.get("size", size)))
            f.bold = o.get("bold", p.get("bold", bold))
            f.italic = o.get("italic", False)
            f.color.rgb = rgb(o.get("color", p.get("color", color)))
    return tb


def label(slide, x, y, w, t, color=CRIMSON, size=12):
    tb = text(slide, x, y, w, 0.3, [{"text": t.upper(), "bold": True, "color": color, "size": size}])
    for r in tb.text_frame.paragraphs[0].runs:
        r.font._rPr.set("spc", "150")
    return tb


def pill(slide, x, y, w, h, t, fill, color=WHITE, size=12, bold=True):
    b = box(slide, x, y, w, h, fill=fill, line=None, radius=0.5)
    text(slide, x, y, w, h, [{"text": t, "bold": bold, "color": color, "size": size}],
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
    return b


def content_slide(prs, num, title):
    layout = next(l for l in prs.slide_layouts if l.name == "CR Content")
    s = prs.slides.add_slide(layout)
    phs = sorted(s.placeholders, key=lambda p: p.top)
    phs[0].text_frame.text = num
    phs[1].text_frame.text = title
    for ph in phs[:2]:
        for r in ph.text_frame.paragraphs[0].runs:
            r.font.name = "Segoe UI"; r.font.bold = False
    text(s, 11.73, 6.7, 1.0, 0.5, [{"text": str(len(prs.slides._sldIdLst) - 6), "size": 24, "color": CRIMSON}],
         align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
    for p in phs[2:]:
        if "Number" not in p.name and not p.text_frame.text:
            p._element.getparent().remove(p._element)
    return s


def set_runs(shape, lines):
    """Replace the text of each paragraph in a template text box, keeping its formatting."""
    paras = shape.text_frame.paragraphs
    for para, new in zip(paras, lines):
        if new is None:
            continue
        runs = para.runs
        runs[0].text = new
        for r in runs[1:]:
            r.text = ""


# ---------------------------------------------------------------- slides

def s_title(s):
    sh = {x.name: x for x in s.shapes}
    set_runs(sh["Idea title"], ["Vasooli"])
    for r in sh["Idea title"].text_frame.paragraphs[0].runs:
        r.font.size = Pt(34)
    tf = sh["Idea title"].text_frame
    p = tf.add_paragraph()
    r = p.add_run(); r.text = "The payment-recovery agent for India's small suppliers"
    r.font.size = Pt(14); r.font.color.rgb = rgb(GREY); r.font.name = FONT
    team_box = next(v for k, v in sh.items() if k.startswith("TEAM NAME"))
    set_runs(team_box, [None, TEAM["team_name"]])
    set_runs(sh["DOMAIN field"], [None, "FinTech · MSME delayed payments"])
    set_runs(sh["TRACK field"], [None, "Web2 · Agentic AI x TrueFoundry"])


def s_problem(prs):
    s = content_slide(prs, "01", "PROBLEM STATEMENT")
    text(s, 0.6, 2.35, 6.3, 4.2, [
        {"text": "Small suppliers wait months to get paid, and the law that protects them goes unused.",
         "size": 18, "bold": True, "color": NAVY},
        "Under the MSMED Act, 2006, a buyer must pay a micro or small supplier within 45 days. "
        "After that, compound interest at 3× the RBI bank rate is owed by law.",
        "Almost nobody claims it. A fabricator in Cuttack or a printer in Ranchi has no lawyer, no time, "
        "and fears losing the customer. Invoices just age in Tally.",
        [("Who: ", {"bold": True}), ("India's micro and small enterprises (Udyam-registered), "
                                     "on every invoice they raise, every month.", {})],
        [("What they lose: ", {"bold": True}), ("working capital, the interest they're owed, and "
                                                "eventually the claim itself.", {})],
    ], size=15, spacing=9)
    stats = [("₹8.1 lakh cr", "stuck in delayed payments to MSMEs*", CRIMSON),
             ("45 days", "legal maximum credit period (s.15)", NAVY),
             ("18.75% p.a.", "statutory interest, compounded monthly (s.16)**", NAVY),
             ("2.57 lakh", "Samadhaan applications, ₹55,244 cr claimed*", CRIMSON)]
    for i, (big, small, col) in enumerate(stats):
        x, y = 7.3 + (i % 2) * 2.75, 2.4 + (i // 2) * 1.95
        box(s, x, y, 2.55, 1.75)
        text(s, x + 0.2, y + 0.2, 2.2, 0.7, [{"text": big, "size": 26, "bold": True, "color": col}], spacing=0)
        text(s, x + 0.2, y + 0.9, 2.2, 0.8, [{"text": small, "size": 12, "color": INK}], spacing=0)
    text(s, 7.3, 6.3, 5.4, 0.35, [{"text": "* Economic Survey 2025-26; PIB. ** 3 × RBI bank rate of 6.25%.",
                                    "size": 10, "color": GREY}], spacing=0)


def s_workflow(prs):
    s = content_slide(prs, "02", "PRODUCT IDEA")
    text(s, 0.6, 2.3, 12.1, 0.5, [[("Vasooli is a recovery clerk that never forgets: ", {"bold": True, "color": NAVY}),
                                   ("it reads the ledger, works out what the law says is owed, escalates politely → firmly → "
                                    "legally, and stops for the owner before anything leaves.", {})]], size=15)
    steps = [("TRIGGER", "Daily schedule or owner uploads the Tally export", MAROON),
             ("1 · SCAN", "Read ledger, flag overdue invoices", NAVY),
             ("2 · VERIFY", "Recompute s.16 interest in sandbox", NAVY),
             ("3 · PLAN", "Pick next stage per invoice, never skip one", NAVY),
             ("4 · DRAFT", "Reminder in English or Hindi", NAVY),
             ("5 · APPROVE", "Agent pauses. Owner allows or denies", CRIMSON),
             ("6 · SEND + REPORT", "Send, log, update memory, 2-min report", GREEN)]
    w, gap, y = 1.5, 0.272, 3.1
    for i, (h, d, col) in enumerate(steps):
        x = 0.6 + i * (w + gap)
        box(s, x, y, w, 1.75, fill=WHITE, line=col if col != NAVY else SAND)
        pill(s, x + 0.1, y + 0.12, w - 0.2, 0.36, h, col, size=11)
        text(s, x + 0.12, y + 0.6, w - 0.24, 1.1, [{"text": d, "size": 13}], spacing=0)
        if i < len(steps) - 1:
            a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + w + 0.04), Inches(y + 0.78),
                                   Inches(0.19), Inches(0.2))
            a.fill.solid(); a.fill.fore_color.rgb = rgb(GREY); a.line.fill.background()
    label(s, 0.6, 5.15, 6, "Escalation ladder (days overdue)", color=NAVY)
    ladder = [("Day 1+  Gentle reminder", "auto only if owner enabled it", NAVY),
              ("Day 15+  Firm reminder + interest", "owner approves", PINK),
              ("Day 30+  Legal notice", "owner approves + types buyer name", CRIMSON),
              ("Day 45+  ODR case pack", "agent prepares, owner files", MAROON)]
    for i, (a, b, col) in enumerate(ladder):
        x = 0.6 + i * 3.06
        pill(s, x, 5.55, 2.9, 0.42, a, col, size=12)
        text(s, x, 6.02, 2.9, 0.3, [{"text": b, "size": 12, "color": GREY}], align=PP_ALIGN.CENTER, spacing=0)


def s_gates(prs):
    s = content_slide(prs, "03", "HUMAN APPROVAL GATES")
    text(s, 0.6, 2.25, 12.1, 0.45, [{"text": "Tool Approval (compulsory): every irreversible action and the exact point the agent pauses.",
                                     "size": 15, "color": NAVY, "bold": True}])
    cols = [(0.6, 3.3, "Action"), (3.95, 2.15, "Agent alone?"), (6.15, 6.55, "Exact pause point")]
    rows = [
        ("Read ledger, compute interest, plan", "Yes", "Read-only tools; no pause", GREEN),
        ("Draft reminder / case pack", "Yes", "Nothing leaves the system", GREEN),
        ("Send gentle reminder (stage 1)", "If owner opted in", "Before send_reminder, unless auto-send is on", PINK),
        ("Send firm reminder + interest claim", "No", "Before send_reminder (write tool): owner sees draft → Allow / Deny", CRIMSON),
        ("Send legal notice", "No", "Before send_legal_notice (destructive): Allow + owner types buyer name", CRIMSON),
        ("File on MSME ODR / Samadhaan", "Never", "No tool exists. Agent hands over the case pack; owner files", MAROON),
    ]
    y = 2.72
    for x, w, h in cols:
        label(s, x + 0.15, y, w, h, color=GREY, size=11)
    y += 0.32
    for i, (a, g, p, col) in enumerate(rows):
        box(s, 0.6, y, 12.1, 0.46, fill=WHITE if i % 2 == 0 else BG, line=SAND, radius=0.15)
        text(s, 0.75, y, 3.2, 0.46, [{"text": a, "size": 13, "bold": True}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        pill(s, 4.05, y + 0.07, 1.85, 0.32, g, col, size=11)
        text(s, 6.3, y, 6.3, 0.46, [{"text": p, "size": 13}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        y += 0.5
    text(s, 0.6, y + 0.05, 12.1, 0.3, [[("Defence in depth: ", {"bold": True, "color": NAVY}),
                                        ("send tools re-check the live ledger after approval (paid? stage skipped? name typed right?). "
                                         "Every allow, deny and refusal goes to the audit log.", {})]],
         size=12, color=GREY, spacing=0)


def s_capabilities(prs):
    s = content_slide(prs, "04", "TRUEFORGE CAPABILITY MAP")
    caps = [
        ("Tool Approval", "COMPULSORY", "Pause before send_reminder and send_legal_notice (see slide 03).",
         "A wrong or stale message goes out. A legal notice can't be unsent."),
        ("Sub-Agents", "", "Ledger agent → overdue list · Interest auditor → verified figures · Comms agent → EN/HI drafts · "
                           "Case-pack agent → ODR pack.",
         "One context juggles 500 invoices, the law and tone; figures and drafts get mixed up."),
        ("Memory", "", "Stage last sent per invoice, buyer promises (\"paying on 20th\"), language preference, invoices on hold.",
         "Next run re-sends the same reminder or skips straight to a notice. It escalates wrongly."),
        ("Context Engineering", "", "Large Tool Results + Code Mode: a 5,000-row Tally export is summarised in the tool; "
                                    "only overdue rows reach the model. Deferred tools keep Gmail/Sheets schemas out until needed.",
         "The ledger floods the context window; the agent loses track of figures."),
        ("MCP Tools & Skills", "", "Custom vasooli MCP server (8 tools) · Gmail MCP · Google Sheets MCP · "
                                   "SKILL.md msmed-recovery (ss.15-18 rules + formula).",
         "No way to read the ledger or send. If Gmail fails, drafts wait in the outbox and the report says so."),
        ("Sandboxed Code Execution", "", "Interest auditor re-runs the s.16 formula from the skill in a Daytona sandbox and "
                                         "compares with scan_ledger. Off by more than ₹1 → hold that invoice.",
         "An LLM-typed number ends up in a legal claim. One wrong rupee loses credibility."),
    ]
    w, h = 3.9, 2.0
    for i, (name, tag, where, fail) in enumerate(caps):
        x, y = 0.6 + (i % 3) * (w + 0.215), 2.3 + (i // 3) * (h + 0.15)
        box(s, x, y, w, h, fill=WHITE, line=CRIMSON if tag else SAND)
        text(s, x + 0.18, y + 0.12, w - 0.36, 0.35, [[(name, {"bold": True, "size": 15, "color": NAVY}),
                                                      (f"   {tag}" if tag else "", {"bold": True, "size": 10, "color": CRIMSON})]],
             spacing=0)
        text(s, x + 0.18, y + 0.5, w - 0.36, 1.5, [
            [("Where: ", {"bold": True}), (where, {})],
            [("Fails without: ", {"bold": True, "color": CRIMSON}), (fail, {})]], size=11.5, spacing=4)


def s_arch(prs):
    s = content_slide(prs, "05", "ARCHITECTURE & TECH STACK")
    layers = [
        ("INTERFACE", "TrueForge chat UI for the owner: approvals, Generative UI report cards · Round 2: WhatsApp", MAROON),
        ("TRUEFORGE HARNESS", "Agent loop · sub-agents · memory · tool approval · compaction · scheduler (daily run)", CRIMSON),
        ("MODELS", "Via TrueFoundry AI Gateway (OpenAI-compatible): free-tier model in Round 1; Indic model for Hindi; budgets + traces", PINK),
        ("TOOLS & SKILLS", "vasooli MCP (Python) · Gmail MCP · Sheets MCP · SKILL.md msmed-recovery · Daytona sandbox", NAVY),
        ("DATA", "Ledger CSV/XLSX (Tally export) · state.json memory · audit_log.jsonl · outbox · case packs", "4A5A80"),
    ]
    y = 2.35
    for name, desc, col in layers:
        box(s, 0.6, y, 7.6, 0.74, fill=col, line=None, radius=0.12)
        text(s, 0.8, y, 1.9, 0.74, [{"text": name, "bold": True, "color": WHITE, "size": 12}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        text(s, 2.75, y, 5.35, 0.74, [{"text": desc, "color": WHITE, "size": 12}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        y += 0.83
    box(s, 8.5, 2.35, 4.2, 4.06)
    label(s, 8.75, 2.5, 3.8, "Declared")
    text(s, 8.75, 2.88, 3.75, 3.5, [
        [("Model: ", {"bold": True}), ("free-tier OpenAI-compatible model (e.g. Gemini Flash / Llama 3.3 on Groq). "
                                       "Cheap and fast; figures never come from the model.", {})],
        [("Core logic: ", {"bold": True}), ("Python 3, pandas, pytest (19 tests): deterministic s.15/s.16 engine.", {})],
        [("Interface: ", {"bold": True}), ("TrueForge chat UI; Streamlit owner dashboard.", {})],
        [("Data: ", {"bold": True}), ("synthetic ledger only (12 invoices, 7 buyers).", {})],
        [("Deploy: ", {"bold": True}), ("local npx TrueForge now; hosted mode (Postgres) for pilots.", {})],
    ], size=12, spacing=7)


def s_failure(prs):
    s = content_slide(prs, "06", "FAILURE DRILL")
    fails = [
        ("Messy or wrong ledger",
         "Tally export has renamed or missing columns, or bad dates.",
         "scan_ledger returns ok=false naming the missing fields. Agent stops before planning. Never guesses an amount.",
         "Chat message asking for a corrected export + ledger_error in audit log."),
        ("Stale plan: buyer paid meanwhile",
         "Owner approves a firm reminder hours later, but payment came in.",
         "Send tool re-reads the live ledger after approval and refuses. No embarrassing claim goes out.",
         "Report section \"Blocked by safety checks\" with the reason."),
        ("Wrong figure or model outage",
         "LLM misstates the interest, or the model / gateway is down.",
         "Drafts are built from tool facts. Sandbox recompute ≠ figure → invoice held. LLM down → fixed legal template.",
         "Held invoices listed in the report; draft shows its source (llm/template)."),
    ]
    w = 3.9
    for i, (t, what, does, finds) in enumerate(fails):
        x = 0.6 + i * (w + 0.215)
        box(s, x, 2.35, w, 3.45)
        text(s, x + 0.2, 2.45, 0.9, 0.7, [{"text": f"0{i+1}", "size": 30, "bold": True, "color": CRIMSON}], spacing=0)
        text(s, x + 1.0, 2.58, w - 1.15, 0.7, [{"text": t, "size": 15, "bold": True, "color": NAVY}], spacing=0)
        text(s, x + 0.2, 3.35, w - 0.4, 3.0, [
            {"text": what, "size": 12, "color": GREY},
            [("Agent does: ", {"bold": True}), (does, {})],
            [("Owner finds out: ", {"bold": True, "color": CRIMSON}), (finds, {})],
        ], size=12.5, spacing=8)
    box(s, 0.6, 5.95, 12.1, 0.55, fill=NAVY, line=None, radius=0.2)
    text(s, 0.85, 5.95, 11.6, 0.55, [[("Every failure is visible: ", {"bold": True}),
                                      ("the final report lists sent, held, blocked and refused items with reasons, so the owner "
                                       "can act in under 2 minutes.", {})]], size=13, color=WHITE, anchor=MSO_ANCHOR.MIDDLE, spacing=0)


def s_unique(prs):
    s = content_slide(prs, "07", "HOW UNIQUE IS IT?")
    label(s, 0.6, 2.3, 5.8, "What exists today", color=GREY)
    exist = [("Tally / Khatabook / Vyapar reminders", "Polite nudges only. No due-date law, no interest, no escalation."),
             ("Lawyers & collection agencies", "Cost money up front; not worth it for a ₹50,000 invoice."),
             ("MSME Samadhaan / ODR portal", "The remedy exists, but the owner must build the case alone."),
             ("TReDS invoice discounting", "Covers large registered buyers; the supplier pays the discount.")]
    y = 2.7
    for a, b in exist:
        box(s, 0.6, y, 5.9, 0.82, fill=BG, line=SAND)
        text(s, 0.8, y + 0.08, 5.5, 0.7, [{"text": a, "bold": True, "size": 13}, {"text": b, "size": 12, "color": GREY}],
             spacing=2)
        y += 0.92
    label(s, 6.9, 2.3, 5.8, "What Vasooli does differently")
    diff = [("Uses the law, exactly", "Computes s.15 due dates and s.16 compound interest to the rupee, tested and sandbox-checked."),
            ("Escalates like a clerk", "Never forgets a follow-up, never skips a stage, remembers promises."),
            ("Asks before it acts", "Owner approves every money claim and notice; the agent can't file at all."),
            ("Ends with a ready case", "If the buyer ignores it all, the ODR pack is already prepared.")]
    y = 2.7
    for a, b in diff:
        box(s, 6.9, y, 5.8, 0.82, fill=WHITE, line=CRIMSON)
        text(s, 7.1, y + 0.08, 5.4, 0.7, [{"text": a, "bold": True, "size": 13, "color": CRIMSON},
                                          {"text": b, "size": 12}], spacing=2)
        y += 0.92


def s_feasibility(prs):
    s = content_slide(prs, "08", "FEASIBILITY, RISKS & COST")
    box(s, 0.6, 2.3, 3.9, 4.15, fill=WHITE, line=GREEN)
    label(s, 0.8, 2.42, 3.5, "Built and working today", color=GREEN)
    text(s, 0.8, 2.8, 3.55, 3.6, [
        "✓ s.15/s.16 engine, 19 passing tests",
        "✓ vasooli MCP server: 8 tools, approval labels",
        "✓ TrueForge agent + SKILL.md",
        "✓ EN/HI drafts, audit log, simulated outbox",
        "✓ ODR case pack (MD + JSON)",
    ], size=12.5, spacing=5)
    box(s, 0.8, 4.65, 3.5, 1.05, fill=BG, line=SAND)
    text(s, 0.95, 4.72, 3.25, 0.95, [{"text": "Final report on sample data", "bold": True, "size": 11, "color": NAVY},
                                      {"text": "7 overdue · ₹29.2 L principal · ₹96,000 interest · 6 decisions waiting, "
                                               "biggest first", "size": 11}], spacing=2)
    text(s, 0.8, 5.78, 3.55, 0.6, [{"text": f"Repo: {TEAM['repo']}", "size": 11, "color": GREY},
                                   {"text": f"Demo: {TEAM['video']}", "size": 11, "color": GREY}], spacing=1)
    box(s, 4.72, 2.3, 3.9, 4.15)
    label(s, 4.92, 2.42, 3.5, "Round 2 · 30 hours", color=NAVY)
    plan = [("0-8h", "Real Gmail + Sheets MCP, OAuth"), ("8-16h", "Sub-agents + sandbox interest audit"),
            ("16-22h", "Memory of promises + daily schedule"), ("22-28h", "Hindi via Indic model; cite Act sections"),
            ("28-30h", "Failure drills + demo")]
    y = 2.85
    for t, d in plan:
        pill(s, 4.92, y, 0.95, 0.34, t, NAVY, size=11)
        text(s, 5.97, y - 0.03, 2.55, 0.62, [{"text": d, "size": 12}], spacing=0)
        y += 0.7
    box(s, 8.84, 2.3, 3.86, 4.15)
    label(s, 9.04, 2.42, 3.5, "Risks · Cost · Rollout")
    text(s, 9.04, 2.8, 3.5, 3.6, [
        [("Legal accuracy: ", {"bold": True}), ("rules live in one tested module + versioned SKILL.md; "
                                                "\"not legal advice\" on every pack.", {})],
        [("Buyer relationship: ", {"bold": True}), ("approval gates, polite first stage.", {})],
        [("Privacy: ", {"bold": True}), ("runs locally; ledger never leaves except approved emails.", {})],
        [("Cost: ", {"bold": True}), ("~20-30 model calls per run; ₹0 on free tier, a few rupees on paid models.", {})],
        [("First users: ", {"bold": True}), ("10 Udyam suppliers in a Bhubaneswar industrial estate.", {})],
    ], size=11.5, spacing=5)


def s_team(s):
    cards = [sh for sh in s.shapes if sh.name.endswith("details")]
    cards.sort(key=lambda c: (round(c.top / 100000), c.left))
    for card, m in zip(cards, TEAM["members"] + [None] * 4):
        paras = card.text_frame.paragraphs
        if m is None:
            # Unused slot: drop the whole card (box + text), not just its text.
            prefix = card.name[:-len("details")]
            for sh in list(s.shapes):
                if sh.name.startswith(prefix):
                    sh._element.getparent().remove(sh._element)
            continue
        def put(i, txt):
            runs = paras[i].runs
            runs[-1].text = runs[-1].text + " " + txt if txt else runs[-1].text
        put(1, m.get("name", ""))
        put(2, m.get("email", ""))
        line = paras[3].runs[0].text
        phone, year = m.get("phone", ""), m.get("year", "")
        gap = max(len(line.split("Phone:")[1].split("Year:")[0]) - len(phone), 3)
        paras[3].runs[0].text = f"Phone: {phone}" + " " * gap + f"Year: {year}"


def main():
    tpl, out = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        TEAM.update(json.load(open(sys.argv[3], encoding="utf-8")))
    prs = Presentation(tpl)
    slides = list(prs.slides)
    s_title(slides[0])
    s_team(slides[5])
    sldIdLst = prs.slides._sldIdLst
    old = list(sldIdLst)
    for f in (s_problem, s_workflow, s_gates, s_capabilities, s_arch, s_failure, s_unique, s_feasibility):
        f(prs)
    # Remove guidance slides 2-5 and the organisers' contact slide 7 (after adding, so part names don't collide).
    for i in (1, 2, 3, 4, 6):
        prs.part.drop_rel(old[i].rId)
        sldIdLst.remove(old[i])
    # Move the team slide to the end.
    sldIdLst.remove(old[5])
    sldIdLst.append(old[5])
    prs.save(out)
    print("saved", out, "slides:", len(prs.slides))


if __name__ == "__main__":
    main()
