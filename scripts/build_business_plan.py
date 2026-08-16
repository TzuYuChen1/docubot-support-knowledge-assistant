from __future__ import annotations

import csv
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "DocuBot_Business_Plan.docx"
RESULTS = ROOT / "acceptance" / "results_with_generation.csv"
FONT = "Times New Roman"
BLACK = RGBColor(0, 0, 0)
USABLE_DXA = 9360


def set_run(run, size=11, bold=False, italic=False):
    run.font.name = FONT
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), FONT)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), FONT)
    run.font.size = Pt(size)
    run.font.color.rgb = BLACK
    run.bold = bold
    run.italic = italic
    return run


def set_repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    marker = OxmlElement("w:tblHeader")
    marker.set(qn("w:val"), "true")
    tr_pr.append(marker)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    tbl_w.set(qn("w:w"), str(sum(widths_dxa)))
    tbl_w.set(qn("w:type"), "dxa")
    indent = tbl_pr.first_child_found_in("w:tblInd")
    if indent is None:
        indent = OxmlElement("w:tblInd")
        tbl_pr.append(indent)
    indent.set(qn("w:w"), "120")
    indent.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for cell, width in zip(row.cells, widths_dxa):
            cell.width = Inches(width / 1440)
            tc_w = cell._tc.get_or_add_tcPr().first_child_found_in("w:tcW")
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)


def add_table(doc, headers, rows, widths_dxa):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for index, value in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.paragraph_format.space_after = Pt(0)
        set_run(paragraph.add_run(str(value)), bold=True)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_repeat_header(table.rows[0])
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = ""
            paragraph = cells[index].paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            set_run(paragraph.add_run(str(value)))
            cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_table_geometry(table, widths_dxa)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)
    return table


def add_paragraph(doc, text, bold_lead=None, italic=False):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.keep_together = True
    if bold_lead and text.startswith(bold_lead):
        set_run(paragraph.add_run(bold_lead), bold=True)
        set_run(paragraph.add_run(text[len(bold_lead):]), italic=italic)
    else:
        set_run(paragraph.add_run(text), italic=italic)
    return paragraph


def add_bullets(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style="List Bullet")
        set_run(paragraph.add_run(item))


def add_numbered(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style="List Number")
        set_run(paragraph.add_run(item))


def add_heading(doc, text, level=1):
    paragraph = doc.add_heading(text, level=level)
    for run in paragraph.runs:
        set_run(run, size={1: 16, 2: 13, 3: 12}[level], bold=True)
    return paragraph


def add_page_number(paragraph):
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def configure_document(doc):
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
    normal.font.size = Pt(11)
    normal.font.color.rgb = BLACK
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.2
    for name, size, before, after in (
        ("Heading 1", 16, 18, 8),
        ("Heading 2", 13, 12, 6),
        ("Heading 3", 12, 8, 4),
    ):
        style = styles[name]
        style.font.name = FONT
        style._element.rPr.rFonts.set(qn("w:ascii"), FONT)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = BLACK
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
    for name in ("List Bullet", "List Number"):
        style = styles[name]
        style.font.name = FONT
        style._element.rPr.rFonts.set(qn("w:ascii"), FONT)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
        style.font.size = Pt(11)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.line_spacing = 1.2

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run(header.add_run("DOCUBOT BUSINESS PLAN"), size=11, bold=True)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_run(footer.add_run("DocuBot | MSBA 6461 Course Project | Page "), size=11)
    add_page_number(footer)


def metrics():
    with RESULTS.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    answerable = [row for row in rows if row["answerable"] == "True"]
    return {
        "questions": len(rows),
        "source_recall": sum(row["retrieved_expected_at_k"] == "True" for row in answerable),
        "answerable": len(answerable),
        "routing": sum(row["escalation_correct"] == "True" for row in rows),
        "citations": sum(row["citation_valid"] == "True" for row in rows),
    }


def build():
    doc = Document()
    configure_document(doc)
    measured = metrics()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(90)
    title.paragraph_format.space_after = Pt(12)
    set_run(title.add_run("DocuBot"), size=28, bold=True)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(32)
    set_run(subtitle.add_run("Business and Productization Plan"), size=16, bold=True)
    add_paragraph(
        doc,
        "An internal knowledge and documentation-operations assistant for SaaS support teams",
        italic=True,
    ).alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_paragraph(doc, "MSBA 6461 Course Project | August 2026").alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_paragraph(doc, "Prototype status: complete local vertical slice").alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()

    add_heading(doc, "Executive Summary")
    add_paragraph(
        doc,
        "DocuBot is an internal knowledge assistant for support agents at small and mid-sized SaaS companies. When an agent is uncertain about a policy, product behavior, or support procedure, the agent asks DocuBot before replying to the customer. DocuBot retrieves evidence from approved internal documents, produces a cited answer only when evidence is adequate, and routes unsupported questions to the appropriate internal team."
    )
    add_paragraph(
        doc,
        "The product is designed to complement systems such as Zendesk, Intercom, and Freshdesk rather than replace them. Those platforms remain the systems of record for customer conversations and tickets; DocuBot adds an inspectable knowledge layer, documentation-gap analysis, and a lower-cost local deployment option."
    )
    add_heading(doc, "Business Thesis", level=2)
    add_bullets(doc, [
        "Support agents lose time searching long or fragmented internal documents.",
        "Generic AI assistants can answer confidently without sufficient evidence, creating policy, financial, and trust risks.",
        "Support data reveals repeated operational problems, but documentation teams often lack a direct way to prioritize fixes.",
        "A focused internal assistant can reduce search time while preserving human review and escalation.",
    ])
    add_heading(doc, "Proposed Outcome", level=2)
    add_paragraph(
        doc,
        "DocuBot aims to shorten internal knowledge lookup time, improve answer consistency, and turn unresolved questions and support-case patterns into a prioritized documentation improvement backlog."
    )

    doc.add_page_break()
    add_heading(doc, "Problem and Customer")
    add_heading(doc, "Problem to Be Solved", level=2)
    add_paragraph(
        doc,
        "Support teams work across product documentation, policy PDFs, internal runbooks, and historical knowledge. Agents may spend several minutes locating the correct passage, ask a senior colleague, or provide an inconsistent answer. The cost is not limited to response time: inaccurate guidance can produce refunds, escalations, poor customer satisfaction, and repeated internal interruptions."
    )
    add_heading(doc, "Ideal Customer Profile", level=2)
    add_table(doc, ["Dimension", "Target profile"], [
        ["Company", "B2B SaaS company with approximately 20–200 employees"],
        ["Support operation", "A support team handling repeat product, billing, integration, or policy questions"],
        ["Knowledge environment", "Internal PDFs, Markdown, text documents, runbooks, and product documentation"],
        ["Current tools", "May already use Zendesk, Intercom, Freshdesk, Slack, Notion, or GitHub"],
        ["Economic buyer", "Head of Support, Customer Experience leader, or Support Operations manager"],
        ["Daily users", "Support agents, team leads, and documentation or enablement owners"],
    ], [2200, 7160])
    add_heading(doc, "Jobs to Be Done", level=2)
    add_bullets(doc, [
        "Agent: verify an internal policy or procedure before replying to a customer.",
        "Support lead: identify categories with high handling time, low satisfaction, or frequent escalation.",
        "Documentation owner: determine which content should be added, clarified, or reviewed first.",
        "Buyer: estimate whether saved agent time can justify the subscription cost.",
    ])

    doc.add_page_break()
    add_heading(doc, "Product and User Workflow")
    add_heading(doc, "Primary Workflow", level=2)
    add_numbered(doc, [
        "An administrator uploads approved internal documentation and assigns source metadata.",
        "A support agent receives a customer question in the existing help desk.",
        "The agent asks DocuBot about the relevant policy, procedure, or product behavior.",
        "DocuBot retrieves the most relevant passages and labels the evidence Strong, Limited, or Insufficient.",
        "For adequate evidence, DocuBot provides a cited draft that the agent verifies before replying.",
        "For insufficient evidence, DocuBot refuses to guess and creates an internal escalation request or mock ticket.",
        "Usage and uploaded support data are analyzed to identify operational and documentation gaps.",
    ])
    add_heading(doc, "Implemented Prototype Functions", level=2)
    add_table(doc, ["Module", "Current capability"], [
        ["Internal knowledge assistant", "Agent-facing chat for questions about approved internal documentation"],
        ["Document ingestion", "PDF, Markdown, and text upload with document, section, page, category, and source metadata"],
        ["Retrieval", "Local sentence-transformer embeddings and FAISS vector search"],
        ["Answer policy", "Strong, Limited, and Insufficient evidence behavior with pre-generation refusal"],
        ["Citations", "Visible source labels and validation that generated citation IDs refer to retrieved passages"],
        ["Escalation", "Configurable category routing and a structured internal escalation request"],
        ["Mock Zendesk workflow", "Create a local SQLite ticket with ID, Open status, category, and assigned team"],
        ["Support analytics", "Analyze CSV or Excel exports by category or tags, handling time, CSAT, and escalation"],
        ["Documentation gaps", "Combine unresolved DocuBot questions with support-case text when available"],
        ["ROI calculator", "Estimate agent hours and labor cost saved through faster documentation lookup"],
    ], [2500, 6860])

    add_heading(doc, "Support Data Analytics", level=2)
    add_paragraph(
        doc,
        "Customers are not expected to manually create a special dataset. The prototype accepts CSV or Excel exports from an existing support system. A question column is not required: category or tags can drive operational grouping, while optional summary or description text enables more specific documentation-gap matching."
    )
    add_table(doc, ["Input field", "Purpose", "Required?"], [
        ["category or tags", "Group recurring case types", "At least one topic field"],
        ["created_at and resolved_at", "Calculate handling or resolution time", "Optional"],
        ["handling_minutes", "Use an existing duration directly", "Optional alternative"],
        ["csat or satisfaction", "Compare customer satisfaction by category", "Optional"],
        ["escalated or transferred", "Measure handoff rate", "Optional"],
        ["summary or description", "Connect recurring issues to documentation gaps", "Optional"],
    ], [2200, 5360, 1800])

    doc.add_page_break()
    add_heading(doc, "Value Proposition and Competitive Position")
    add_heading(doc, "Value Proposition", level=2)
    add_paragraph(
        doc,
        "DocuBot gives support teams a safer way to use internal knowledge: every answer is tied to retrievable evidence, low-confidence requests are handled cautiously, and unresolved demand becomes a signal for documentation improvement. The product sells reduced search friction and better knowledge operations, not merely a chatbot interface."
    )
    add_heading(doc, "Relationship to Existing Help Desks", level=2)
    add_table(doc, ["Capability", "Zendesk / Intercom / Freshdesk", "DocuBot focus"], [
        ["Customer channels", "Receive email, chat, voice, or social messages", "Not intended to replace these channels"],
        ["Ticket system of record", "Own ticket lifecycle, assignment, SLA, and customer history", "Creates a local mock workflow for demonstration"],
        ["Internal knowledge lookup", "Available within broader platform suites", "Focused, cited, evidence-tiered agent workflow"],
        ["Documentation improvement", "Varies by platform and plan", "Links unresolved questions and support patterns to content gaps"],
        ["Deployment", "Vendor-hosted platform", "Local prototype; potential private deployment"],
        ["Platform dependence", "Native to one vendor ecosystem", "Long-term goal is a platform-neutral knowledge layer"],
    ], [2100, 3500, 3760])
    add_heading(doc, "Defensible Differentiation", level=2)
    add_bullets(doc, [
        "Evidence visibility: document, section, page, and similarity information are inspectable.",
        "Responsible behavior: insufficient evidence triggers refusal and escalation rather than unsupported completion.",
        "Knowledge-operations loop: agent questions and support data inform the documentation backlog.",
        "Platform-neutral direction: the product can sit beside multiple help desks rather than require replacement.",
        "Accessible pilot: a small team can test locally without purchasing or migrating a full customer-service suite.",
    ])
    add_paragraph(
        doc,
        "Competitive limitation: major help-desk vendors already offer AI, knowledge management, and reporting. DocuBot therefore cannot claim these capabilities are unique. Its commercial case depends on superior transparency, a narrower internal-agent workflow, cross-platform support, and a price that is attractive to smaller SaaS teams."
    )

    add_heading(doc, "Business Model and Pricing")
    add_heading(doc, "Revenue Model", level=2)
    add_paragraph(
        doc,
        "The proposed model is a business-to-business software subscription. Pricing is an assumption for validation, not a claim of proven willingness to pay. A pilot should test both value and purchasing friction before commercial launch."
    )
    add_table(doc, ["Plan", "Illustrative price", "Illustrative scope"], [
        ["Starter", "$299 per month", "One support team, limited corpus and usage, core analytics, local or managed pilot"],
        ["Growth", "$899 per month", "Higher usage, multiple teams, scheduled synchronization, integrations, and governance"],
        ["Pilot", "$0–$500 fixed", "Time-boxed evaluation using one product area and an agreed question set"],
    ], [1700, 1900, 5760])
    add_heading(doc, "Illustrative First-Year Scenario", level=2)
    add_paragraph(
        doc,
        "A planning scenario of ten Starter customers and five Growth customers would produce monthly recurring revenue of $7,485 and annual recurring revenue of $89,820. This is arithmetic, not a forecast. The plan does not yet include evidence for conversion rate, churn, support cost, hosting cost, or sales-cycle length."
    )
    add_heading(doc, "Go-to-Market Approach", level=2)
    add_numbered(doc, [
        "Recruit three to five design partners from small SaaS support teams.",
        "Run a two-week internal-agent pilot using approved documents and anonymized historical questions.",
        "Measure search time before and after DocuBot, evidence quality, unsafe non-refusals, and agent adoption.",
        "Use the results to refine pricing, integrations, and the minimum governance controls required for purchase.",
        "Sell through support-operations communities and integration marketplaces only after pilot evidence is credible.",
    ])

    doc.add_page_break()
    add_heading(doc, "ROI Model")
    add_heading(doc, "Purpose and Formula", level=2)
    add_paragraph(
        doc,
        "The ROI calculator estimates saved agent time rather than asking a buyer to guess an abstract ticket-deflection percentage. Inputs should come from help-desk reporting, a short time study, payroll assumptions, or pilot observations."
    )
    add_paragraph(
        doc,
        "Monthly gross savings = monthly documentation-lookup tickets × minutes saved per lookup ÷ 60 × fully loaded agent cost per hour.",
        bold_lead="Monthly gross savings = "
    )
    add_paragraph(
        doc,
        "Monthly net savings = monthly gross savings − DocuBot monthly price.",
        bold_lead="Monthly net savings = "
    )
    add_table(doc, ["Input", "Illustrative value", "How a buyer can estimate it"], [
        ["Monthly support tickets", "1,000", "Help-desk report"],
        ["Tickets requiring documentation lookup", "300", "Tag, survey, or sample of recent cases"],
        ["Current lookup time", "10 minutes", "Agent observation or time study"],
        ["Lookup time with DocuBot", "3 minutes", "Measured during pilot"],
        ["Fully loaded agent cost", "$25 per hour", "Salary, benefits, payroll burden, and related overhead"],
        ["Starter subscription", "$299 per month", "Illustrative product price"],
    ], [3000, 1800, 4560])
    add_paragraph(
        doc,
        "Illustrative result: 300 lookup tickets × 7 minutes saved ÷ 60 × $25 = $875 gross monthly savings. After a $299 subscription, estimated net monthly savings are $576 and 35 agent hours are recovered. The calculator clearly labels this as an assumption-based estimate until pilot data are available."
    )

    add_heading(doc, "Technical Architecture and Data Handling")
    add_numbered(doc, [
        "Ingestion extracts text and metadata from approved PDF, Markdown, and text files.",
        "Chunking preserves document, section, page, category, source URL, and content-hash metadata.",
        "A local sentence-transformer creates embeddings; FAISS stores and searches vectors locally.",
        "The evidence policy selects Strong, Limited, or Insufficient behavior before generation.",
        "When generation is allowed, only retrieved excerpts and the agent question are sent to the configured OpenAI model.",
        "Interactions, feedback, and mock tickets are stored in local SQLite; support CSV or Excel analysis runs locally.",
    ])
    add_heading(doc, "Privacy Boundary", level=2)
    add_paragraph(
        doc,
        "The current prototype is local-first but not entirely offline. Embeddings, indexes, uploaded support files, interactions, and mock tickets remain on the laptop. Retrieved document excerpts are sent to OpenAI when an answer is generated. A production deployment would require authentication, access controls, retention rules, encryption, audit logs, customer-specific data-processing terms, and redaction of sensitive support data."
    )

    add_heading(doc, "Prototype Validation")
    add_heading(doc, "Acceptance Results", level=2)
    add_paragraph(
        doc,
        "The bundled acceptance set is a small engineering check, not a statistically representative customer evaluation. It verifies retrieval, citation behavior, and refusal routing across direct, difficult, and deliberately unanswerable questions."
    )
    add_table(doc, ["Measure", "Observed result", "Interpretation"], [
        ["Acceptance questions", str(measured["questions"]), "Small curated test set"],
        ["Expected source retrieved", f"{measured['source_recall']} / {measured['answerable']}", "Checks source retrieval for answerable questions"],
        ["Correct answer / escalation routing", f"{measured['routing']} / {measured['questions']}", "Checks evidence-policy behavior"],
        ["Valid citation behavior", f"{measured['citations']} / {measured['questions']}", "Checks citation labels or safe refusal"],
        ["Automated unit tests", "28 passing", "Covers ingestion, chunking, retrieval, escalation, database, and analytics"],
    ], [2700, 2100, 4560])
    add_heading(doc, "Pilot Success Metrics", level=2)
    add_bullets(doc, [
        "Median documentation lookup time before and after DocuBot.",
        "Agent-rated helpfulness and percentage of answers accepted after source review.",
        "Unsafe non-refusal rate on an agreed high-risk question set; target is zero.",
        "False-refusal rate, escalation volume, and time to internal resolution.",
        "Repeat-question volume and documentation-gap closure over time.",
        "Weekly active agents and repeat usage after the initial novelty period.",
    ])

    add_heading(doc, "Risks, Limitations, and Controls")
    add_table(doc, ["Risk or limitation", "Current control", "Production requirement"], [
        ["Unsupported answer", "Evidence thresholds, refusal, and citation validation", "Customer-specific evaluations and monitoring"],
        ["Outdated documents", "Manual replace/delete and content hashes", "Automated synchronization, versioning, freshness alerts"],
        ["Sensitive data exposure", "Local storage for most data", "Authentication, authorization, redaction, encryption, retention policy"],
        ["Incorrect escalation route", "Editable route table and structured request", "Directory integration, ownership review, audit trail"],
        ["Weak business assumptions", "ROI inputs are visible and editable", "Pilot-measured lookup time, adoption, and willingness to pay"],
        ["Incumbent competition", "Narrow internal-agent and evidence-first scope", "Cross-platform integrations and proven workflow advantage"],
    ], [2500, 3000, 3860])

    add_heading(doc, "Product Roadmap")
    add_table(doc, ["Priority", "Development", "Business purpose"], [
        ["Completed", "Mock help-desk ticket stored in local SQLite", "Demonstrate a complete escalation workflow without third-party cost"],
        ["Completed", "CSV and Excel support-operations analytics", "Quantify handling time, satisfaction, escalation, and recurring categories"],
        ["Next", "Website, Notion, or GitHub document synchronization and version management", "Reduce stale answers and manual index maintenance"],
        ["Next", "Read-only Zendesk, Intercom, or Freshdesk integration", "Remove manual exports and validate platform-neutral positioning"],
        ["Later", "Authentication, role-based access, redaction, audit logs, and evaluation monitoring", "Meet minimum production governance requirements"],
    ], [1500, 4300, 3560])
    add_heading(doc, "Recommended Next Experiment", level=2)
    add_paragraph(
        doc,
        "Run one controlled pilot with a support team and one product category. Index only approved documents, measure lookup time on a fixed set of historical cases, require agents to inspect citations, and record every incorrect answer or refusal. The project should not claim commercial readiness until it demonstrates safe behavior and measurable time savings on customer-specific data."
    )

    add_heading(doc, "Conclusion")
    add_paragraph(
        doc,
        "DocuBot is best understood as an internal knowledge and documentation-operations assistant, not a replacement for a customer-service platform. Its strongest proposition is a focused workflow: help support agents verify internal answers, refuse unsupported requests, route uncertainty, and use operational data to improve the knowledge base. The prototype provides a tangible demonstration of that loop. Commercial viability remains a hypothesis to be tested through design partners, pilot measurements, and willingness-to-pay interviews."
    )
    add_heading(doc, "Selected Product Sources", level=2)
    add_bullets(doc, [
        "Zendesk for Customer Service: https://www.zendesk.com/service/",
        "Intercom product overview: https://www.intercom.com/help/en/articles/591233-our-products-explained",
        "Freshdesk feature overview: https://www.freshworks.com/freshdesk/features/",
        "OpenAI API data controls and product documentation: https://platform.openai.com/docs/",
    ])

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
