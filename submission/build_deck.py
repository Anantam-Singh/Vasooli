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
    "repo": "github.com/Anantam-Singh/Vasooli", "video": "youtu.be/xWVytZcyUB8",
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


def url_of(v):
    return v if v.startswith("http") else "https://" + v


def link_button(slide, x, y, w, h, title, sub, url, fill, color=WHITE, line=None, size=13):
    b = box(slide, x, y, w, h, fill=fill, line=line, radius=0.5)
    b.click_action.hyperlink.address = url
    paras = [{"text": title, "bold": True, "size": size, "color": color}]
    if sub:
        paras.append({"text": sub, "size": size - 2.5, "color": color})
    t = text(slide, x, y, w, h, paras, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
    t.click_action.hyperlink.address = url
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
    if TEAM.get("video") and not TEAM["video"].startswith("["):
        link_button(s, 0.7, 6.72, 3.7, 0.58, "▶  Watch the working demo", TEAM["video"], url_of(TEAM["video"]), CRIMSON)
    link_button(s, 4.6, 6.72, 2.65, 0.58, "GitHub code", TEAM["repo"].replace("github.com/", ""), url_of(TEAM["repo"]),
                WHITE, color=NAVY, line=NAVY)


def arrow(slide, x, y, w, h, kind=MSO_SHAPE.RIGHT_ARROW, color=GREY):
    a = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    a.fill.solid(); a.fill.fore_color.rgb = rgb(color); a.line.fill.background()
    a.shadow.inherit = False
    return a


def node(slide, x, y, w, h, title, sub, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    box(slide, x, y, w, h, fill=fill, line=None, shape=shape, radius=0.12)
    paras = [{"text": title, "bold": True, "size": 14, "color": WHITE}]
    if sub:
        paras.append({"text": sub, "size": 11.5, "color": WHITE})
    text(slide, x + 0.08, y, w - 0.16, h, paras, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=2)


def tag(slide, x, y, built):
    pill(slide, x, y, 1.05, 0.28, "BUILT" if built else "ROUND 2", GREEN if built else GREY, size=10)


def legend(slide, x, y):
    for i, (col, t) in enumerate([(NAVY, "Agent does it automatically"), (CRIMSON, "Owner decides")]):
        xx = x + i * 3.0
        box(slide, xx, y + 0.05, 0.22, 0.22, fill=col, line=None, radius=0.2)
        text(slide, xx + 0.32, y, 2.6, 0.32, [{"text": t, "size": 12, "color": INK}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)


def question(slide, q):
    """The template's grey guiding question under the title."""
    text(slide, 0.6, 2.28, 12.1, 0.4, [{"text": q, "size": 16, "color": GREY}], spacing=0)


def prompt_block(slide, x, y, w, head, body, size=13.5):
    label(slide, x, y, w, head, color=CRIMSON, size=11)
    return text(slide, x, y + 0.32, w, 1.0, body if isinstance(body, list) else [body], size=size, spacing=3)


def s_problem(prs):
    s = content_slide(prs, "01", "PROBLEM STATEMENT")
    question(s, "What problem are you looking to solve?")
    prompt_block(s, 0.6, 2.8, 6.3, "The problem", [
        [("Small suppliers are owed money by law, but never claim it. ", {"bold": True, "color": NAVY}),
         ("A buyer must pay a micro/small supplier within 45 days (15 if nothing was agreed). If late, the buyer "
          "owes compound interest at 3× the RBI bank rate: 18.75% a year today.", {})]])
    prompt_block(s, 0.6, 4.1, 6.3, "Who faces it, and how often",
                 "India's Udyam-registered micro and small enterprises, every time a buyer pays late.")
    prompt_block(s, 0.6, 5.3, 6.3, "Why it matters",
                 "₹8.1 lakh crore is stuck. Owners don't claim the interest: no lawyer, no time, and fear of "
                 "losing the customer.")
    stats = [("₹8.1 lakh cr", "stuck in delayed payments to MSMEs", CRIMSON),
             ("45 days", "legal limit for paying a small supplier", NAVY),
             ("18.75%", "yearly interest owed on late payment", NAVY),
             ("2.57 lakh", "delayed-payment cases already filed", CRIMSON)]
    for i, (big, small, col) in enumerate(stats):
        x, y = 7.3 + (i % 2) * 2.75, 2.8 + (i // 2) * 1.75
        box(s, x, y, 2.55, 1.58)
        text(s, x + 0.2, y + 0.2, 2.2, 0.65, [{"text": big, "size": 27, "bold": True, "color": col}], spacing=0)
        text(s, x + 0.2, y + 0.85, 2.2, 0.65, [{"text": small, "size": 12.5}], spacing=0)
    text(s, 7.3, 6.33, 5.4, 0.3, [{"text": "Sources: Economic Survey 2025-26; PIB (Jun 2026); RBI Bank Rate 6.25% (4 Dec 2026) × 3.",
                                    "size": 10, "color": GREY}], spacing=0)


def s_product(prs):
    s = content_slide(prs, "02", "PRODUCT IDEA")
    question(s, "How does your product solve the problem?")
    label(s, 0.6, 2.75, 3.0, "In one line", color=CRIMSON, size=11)
    text(s, 2.25, 2.68, 10.4, 0.4, [[("Vasooli is an AI agent that chases late payments step by step, ", {"bold": True, "color": NAVY}),
                                     ("and sends nothing until the owner approves.", {})]], size=15, spacing=0)
    label(s, 0.6, 3.22, 4.0, "How a user uses it", color=CRIMSON, size=11)
    legend(s, 6.75, 3.15)
    steps = [("1. Upload ledger", "Tally / Excel export", CRIMSON),
             ("2. Read & check", "overdue invoices, legal interest", NAVY),
             ("3. Plan next step", "one stage at a time", NAVY),
             ("4. Draft email", "English or Hindi", NAVY),
             (None, None, CRIMSON),
             ("6. Send & report", "logged; 2-minute report", NAVY)]
    w, gap, y, h = 1.62, 0.474, 3.65, 1.08
    for i, (t, sub, col) in enumerate(steps):
        x = 0.6 + i * (w + gap)
        if t is None:
            box(s, x - 0.08, y - 0.12, w + 0.16, h + 0.24, fill=col, line=None, shape=MSO_SHAPE.DIAMOND)
            text(s, x, y, w, h, [{"text": "5. Owner", "bold": True, "size": 13, "color": WHITE},
                                 {"text": "approves?", "bold": True, "size": 13, "color": WHITE}],
                 align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
            dx = x
        else:
            node(s, x, y, w, h, t, sub, col)
        if i < len(steps) - 1:
            arrow(s, x + w + 0.09, y + h / 2 - 0.12, gap - 0.18, 0.24)
    text(s, dx + w + 0.02, y + 0.06, 0.5, 0.3, [{"text": "Yes", "bold": True, "size": 12, "color": GREEN}],
         align=PP_ALIGN.CENTER, spacing=0)
    arrow(s, dx + w / 2 - 0.12, y + h + 0.13, 0.24, 0.28, kind=MSO_SHAPE.DOWN_ARROW)
    text(s, dx + w / 2 + 0.18, y + h + 0.11, 0.5, 0.3, [{"text": "No", "bold": True, "size": 12, "color": CRIMSON}], spacing=0)
    box(s, dx - 0.15, y + h + 0.45, w + 0.3, 0.38, fill=BG, line=SAND, radius=0.3)
    text(s, dx - 0.15, y + h + 0.45, w + 0.3, 0.38, [{"text": "Not sent · logged", "size": 12, "bold": True}],
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
    label(s, 0.6, 5.62, 4.0, "Main features", color=CRIMSON, size=11)
    feats = [("Legal interest calculator", "s.15 due date + s.16 interest"),
             ("Reminders that escalate", "gentle → firm → legal notice"),
             ("Owner approves every send", "nothing leaves without OK"),
             ("Ready ODR case pack", "owner just files it")]
    for i, (a, b) in enumerate(feats):
        x = 0.6 + i * 3.06
        box(s, x, 5.95, 2.9, 0.6, fill=WHITE, line=SAND, radius=0.2)
        text(s, x + 0.12, 5.95, 2.66, 0.6, [{"text": a, "bold": True, "size": 12.5, "color": NAVY},
                                            {"text": b, "size": 11, "color": GREY}],
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)


def s_unique(prs):
    s = content_slide(prs, "03", "HOW UNIQUE IS IT?")
    question(s, "What makes your idea different?")
    label(s, 0.6, 2.8, 5.6, "What already exists, and where it falls short", color=GREY, size=11)
    label(s, 7.05, 2.8, 5.6, "What we do differently or better", color=CRIMSON, size=11)
    exist = [("Reminder apps (Tally, Khatabook, Vyapar)", "Polite nudges only. No legal interest, no escalation."),
             ("Lawyers and collection agencies", "Too costly for a ₹50,000 invoice."),
             ("MSME Samadhaan / ODR portal", "The remedy exists, but the owner must build the case alone.")]
    better = [("Applies the law exactly", "Calculates s.15 due dates and s.16 interest to the paisa, tested."),
              ("Follows up on its own", "One step at a time, a week apart; the owner approves every claim."),
              ("Ends with a ready case", "If the buyer still doesn't pay, the ODR case pack is ready to file.")]
    y = 3.15
    for (a1, b1), (a2, b2) in zip(exist, better):
        box(s, 0.6, y, 5.65, 0.95, fill=BG, line=SAND)
        text(s, 0.8, y, 5.3, 0.95, [{"text": a1, "bold": True, "size": 13.5}, {"text": b1, "size": 12.5, "color": GREY}],
             anchor=MSO_ANCHOR.MIDDLE, spacing=2)
        arrow(s, 6.38, y + 0.36, 0.5, 0.24, color=CRIMSON)
        box(s, 7.05, y, 5.65, 0.95, fill=WHITE, line=CRIMSON)
        text(s, 7.25, y, 5.3, 0.95, [{"text": a2, "bold": True, "size": 13.5, "color": CRIMSON}, {"text": b2, "size": 12.5}],
             anchor=MSO_ANCHOR.MIDDLE, spacing=2)
        y += 1.12


def s_techstack(prs):
    s = content_slide(prs, "04", "TECH STACK")
    question(s, "What will you build it with?")
    layers = [("OWNER", "TrueForge chat in a browser", CRIMSON, "chat"),
              ("TRUEFORGE AGENT", "Gemini plans and calls tools; pauses for approval", NAVY, "MCP over HTTP"),
              ("VASOOLI MCP SERVER", "Python · 9 tools (3 send tools, each gated)", "4A5A80", "reads / writes"),
              ("DATA", "Ledger · memory · audit log · outbox", GREY, None)]
    y = 2.85
    for name, desc, col, link in layers:
        box(s, 0.6, y, 6.0, 0.6, fill=col, line=None, radius=0.14)
        text(s, 0.78, y, 2.1, 0.6, [{"text": name, "bold": True, "size": 12, "color": WHITE}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        text(s, 2.85, y, 3.7, 0.6, [{"text": desc, "size": 12, "color": WHITE}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        if link:
            arrow(s, 3.5, y + 0.63, 0.22, 0.27, kind=MSO_SHAPE.DOWN_ARROW)
            text(s, 3.85, y + 0.62, 2.7, 0.3, [{"text": link, "size": 11, "color": GREY, "bold": True}], spacing=0)
        y += 0.92
    blocks = [("Frontend, backend and database", [
                  [("Frontend: ", {"bold": True}), ("TrueForge chat UI; Streamlit owner dashboard", {})],
                  [("Backend: ", {"bold": True}), ("Python MCP server + TrueForge agent harness", {})],
                  [("Database: ", {"bold": True}), ("ledger CSV/Excel, memory JSON, audit log", {})]]),
              ("AI / ML, APIs and tools", [
                  [("AI: ", {"bold": True}), ("Gemini 3.5 Flash-Lite as the agent's brain (free tier)", {})],
                  [("Exact maths: ", {"bold": True}), ("Python + pandas, 22 tests (never the AI)", {})],
                  [("Round 2: ", {"bold": True}), ("TrueFoundry AI Gateway, Gmail / WhatsApp APIs", {})]]),
              ("Where we'll deploy it", [
                  [("Today: ", {"bold": True}), ("runs locally (TrueForge via npx + Python)", {})],
                  [("Pilot: ", {"bold": True}), ("TrueForge hosted mode (Docker + Postgres) on a cloud server", {})]])]
    y = 2.85
    for head, body in blocks:
        h = 0.36 + 0.26 * len(body) + 0.1
        box(s, 7.0, y, 5.7, h, fill=WHITE, line=SAND)
        label(s, 7.2, y + 0.1, 5.3, head, color=CRIMSON, size=11)
        text(s, 7.2, y + 0.36, 5.35, h - 0.36, body, size=12, spacing=1)
        y += h + 0.11




def s_gates(prs):
    s = content_slide(prs, "05", "HUMAN APPROVAL GATES")
    text(s, 0.6, 2.25, 12.1, 0.4, [{"text": "The agent pauses before anything that can't be undone. These are the exact stop points.",
                                    "size": 15, "color": NAVY, "bold": True}], spacing=0)
    heads = [(0.6, "Action"), (4.35, "Who decides"), (7.05, "Where the agent stops")]
    for x, h in heads:
        label(s, x + 0.15, 2.8, 3.5, h, color=GREY, size=11)
    rows = [("Read ledger, calculate, plan, draft", "Agent alone", "Doesn't stop: nothing leaves the system", GREEN),
            ("Gentle reminder (day 1+)", "Owner*", "Before send_gentle_reminder", PINK),
            ("Firm reminder with interest (day 15+)", "Owner", "Before send_reminder: owner sees the full email", CRIMSON),
            ("Legal notice (day 30+)", "Owner + typed name", "Before send_legal_notice: owner types the buyer's name", CRIMSON),
            ("File the case on MSME ODR (day 45+)", "Owner only", "Agent can't file: it only prepares the case pack", MAROON)]
    y = 3.12
    for i, (a, who, where, col) in enumerate(rows):
        box(s, 0.6, y, 12.1, 0.5, fill=WHITE if i % 2 == 0 else BG, line=SAND, radius=0.15)
        text(s, 0.75, y, 3.6, 0.5, [{"text": a, "size": 13.5, "bold": True}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        pill(s, 4.45, y + 0.08, 2.35, 0.34, who, col, size=11.5)
        text(s, 7.2, y, 5.4, 0.5, [{"text": where, "size": 13.5}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        y += 0.56
    text(s, 0.6, y + 0.05, 12.1, 0.62, [
        [("Second check after approval: ", {"bold": True, "color": NAVY}),
         ("the send tool re-reads the ledger and refuses if the invoice was paid, the step was already sent, "
          "the last reminder was under 7 days ago, or the typed name is wrong. Every send and refusal is logged.", {})],
        {"text": "* Gentle reminders can go automatically only if the owner switches on auto-send.", "size": 11, "color": GREY}],
        size=12.5, spacing=3)


def s_capabilities(prs):
    s = content_slide(prs, "06", "TRUEFORGE CAPABILITY MAP")
    caps = [
        ("Tool Approval", True, "Pauses before every send; the owner sees the email and clicks Approve.",
         "A claim or legal notice can't be unsent."),
        ("MCP Tools & Skills", True, "Vasooli MCP server: 9 tools (6 read-only, 3 send). Skill: msmed-recovery rules.",
         "The agent can't read the ledger or send anything."),
        ("Memory", True, "Remembers what was sent and when; enforces one stage at a time and a 7-day wait.",
         "It would re-send the same reminder or skip a step."),
        ("Context Engineering", True, "Tools return only overdue rows, not the whole ledger; compaction and large-result handling are on.",
         "A big Tally export would flood the model."),
        ("Sub-Agents", False, "One sub-agent per buyer for large ledgers. Today: the 7 interest checks run in parallel.",
         "One long context mixes up buyers and figures."),
        ("Sandboxed Code", False, "Re-run the interest formula in a Daytona sandbox. Today: the verify_interest tool does this check.",
         "An AI-typed number could reach a legal claim."),
    ]
    w, h = 3.9, 1.98
    for i, (name, built, what, fail) in enumerate(caps):
        x, y = 0.6 + (i % 3) * (w + 0.215), 2.3 + (i // 3) * (h + 0.15)
        box(s, x, y, w, h, fill=WHITE, line=CRIMSON if i == 0 else SAND)
        text(s, x + 0.18, y + 0.14, w - 1.4, 0.35, [{"text": name, "bold": True, "size": 15, "color": NAVY}], spacing=0)
        tag(s, x + w - 1.2, y + 0.17, built)
        text(s, x + 0.18, y + 0.58, w - 0.36, 1.4, [
            [("What: ", {"bold": True}), (what, {})],
            [("Without it: ", {"bold": True, "color": CRIMSON}), (fail, {})]], size=12, spacing=5)


def s_failure(prs):
    s = content_slide(prs, "07", "FAILURE DRILL")
    heads = [(0.6, "What goes wrong"), (4.75, "What the agent does"), (8.75, "How the owner knows")]
    for x, h in heads:
        label(s, x + 0.15, 2.3, 3.8, h, color=GREY, size=11)
    rows = [("Broken ledger file", "a column is missing or renamed",
             "Stops, names the missing column, asks for a corrected file. Sends nothing.", "Message in the chat (shown in our demo)"),
            ("Buyer paid before approval", "the plan is out of date",
             "The send tool re-reads the ledger and refuses to send.", "\"Blocked\" section in the report"),
            ("AI model down or wrong number", "outage, or a figure doesn't match",
             "Falls back to the fixed legal template; holds any figure that doesn't match.", "Held items listed in the report")]
    y = 2.65
    for i, (t, sub, does, knows) in enumerate(rows):
        box(s, 0.6, y, 12.1, 0.98, fill=WHITE, line=SAND, radius=0.1)
        pill(s, 0.75, y + 0.31, 0.42, 0.36, str(i + 1), CRIMSON, size=13)
        text(s, 1.3, y + 0.1, 3.3, 0.8, [{"text": t, "bold": True, "size": 14, "color": NAVY},
                                         {"text": sub, "size": 11.5, "color": GREY}], anchor=MSO_ANCHOR.MIDDLE, spacing=1)
        arrow(s, 4.45, y + 0.39, 0.22, 0.2)
        text(s, 4.8, y + 0.1, 3.55, 0.8, [{"text": does, "size": 13}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        arrow(s, 8.5, y + 0.39, 0.22, 0.2)
        text(s, 8.85, y + 0.1, 3.75, 0.8, [{"text": knows, "size": 13}], anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        y += 1.1
    box(s, 0.6, 6.0, 12.1, 0.5, fill=NAVY, line=None, radius=0.2)
    text(s, 0.85, 6.0, 11.6, 0.5, [[("Rule: ", {"bold": True}),
                                    ("when unsure, the agent stops and tells the owner. It never guesses an amount.", {})]],
         size=13.5, color=WHITE, anchor=MSO_ANCHOR.MIDDLE, spacing=0)


def s_feasibility(prs):
    s = content_slide(prs, "08", "FEASIBILITY, RISKS & COST")
    cols = [(0.6, "Built and tested today", GREEN, "✓", [
                "Interest + due-date engine, 22 tests",
                "Vasooli MCP server, 9 tools",
                "TrueForge agent with live approval",
                "Memory: one step at a time, 7-day wait",
                "Case pack + owner dashboard"]),
            (4.72, "Round 2 plan (30 hours)", NAVY, "→", [
                "0-8 h: real Gmail + WhatsApp sending",
                "8-16 h: sub-agents + sandbox check",
                "16-22 h: remember promises, daily run",
                "22-28 h: Hindi model, cite the Act",
                "28-30 h: failure tests, final demo"]),
            (8.84, "Risks and cost", CRIMSON, "•", [
                "Legal: one tested rules module",
                "Every pack says \"not legal advice\"",
                "Customers: polite first, owner approves",
                "Privacy: runs locally, synthetic data",
                "Cost: ₹0 on free tier, 30-80 s a run"])]
    for x, head, col, mark, items in cols:
        box(s, x, 2.3, 3.88, 3.25, fill=WHITE, line=col)
        label(s, x + 0.2, 2.45, 3.5, head, color=col)
        text(s, x + 0.2, 2.9, 3.55, 2.6, [[(mark + "  ", {"bold": True, "color": col}), (it, {})] for it in items],
             size=13, spacing=8)
    box(s, 0.6, 5.72, 12.1, 0.8, fill=NAVY, line=None, radius=0.18)
    text(s, 0.85, 5.72, 5.9, 0.8, [{"text": "Working prototype today", "bold": True, "size": 14.5},
                                   {"text": "TrueForge agent + live approval + failure handling", "size": 12, "color": "D6DCEA"}],
         color=WHITE, anchor=MSO_ANCHOR.MIDDLE, spacing=1)
    if TEAM.get("video") and not TEAM["video"].startswith("["):
        link_button(s, 6.75, 5.82, 3.15, 0.6, "▶  Watch demo (1:39)", TEAM["video"], url_of(TEAM["video"]), CRIMSON, size=12.5)
    link_button(s, 10.05, 5.82, 2.5, 0.6, "GitHub code", TEAM["repo"].replace("github.com/", ""), url_of(TEAM["repo"]),
                WHITE, color=NAVY, size=12.5)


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
        for r in paras[0].runs:  # "MEMBER 2 (OPTIONAL)" -> "MEMBER 2": the slot is filled
            r.text = r.text.replace(" (OPTIONAL)", "").replace("(OPTIONAL)", "")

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
    for f in (s_problem, s_product, s_unique, s_techstack, s_gates, s_capabilities, s_failure, s_feasibility):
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
