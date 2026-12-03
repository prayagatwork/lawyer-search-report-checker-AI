from html import escape
from pathlib import Path
import re
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import reportlab

INK = colors.HexColor("#172f3a")
MUTED = colors.HexColor("#526776")
RED = colors.HexColor("#a83e32")
TEAL = colors.HexColor("#186458")
FONTS = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Review", str(FONTS / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("ReviewBold", str(FONTS / "VeraBd.ttf")))
pdfmetrics.registerFontFamily("Review", normal="Review", bold="ReviewBold", italic="Review", boldItalic="ReviewBold")


def short(text, length):
    text = " ".join(str(text).split())
    return text if len(text) <= length else text[:length-3].rstrip() + "..."


def para(text, size=9, bold=False, color=INK):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), ParagraphStyle(
        "p", fontName="ReviewBold" if bold else "Review", fontSize=size,
        leading=size*1.38, textColor=color, spaceAfter=5, splitLongWords=True))


def draw_paragraph(c, text, x, y, width, size=9, bold=False, color=INK, padding=4):
    p = para(text, size, bold, color)
    _, height = p.wrap(width, 1000)
    p.drawOn(c, x, y-height)
    return y-height-padding


def report_label(result):
    if result.get("preliminary"):
        return "PRELIMINARY FINDINGS - AI REVIEW PENDING"
    return "REVIEW INCOMPLETE - MANUAL CHECK REQUIRED" if not result["complete"] else (
        "ISSUES FLAGGED FOR REVIEW" if result["findings"] else "NO ISSUES FLAGGED - HUMAN REVIEW STILL REQUIRED")


def locations(finding):
    result = []
    for page in sorted({e["page"] for e in finding["evidence"]}):
        items,parts = set(),set()
        for ev in finding["evidence"]:
            if ev["page"] != page: continue
            number = re.match(r"\s*(\d{1,2})[.)]\s+",ev["quote"])
            if number: items.add(int(number[1]))
            part = re.search(r"PART\s+([IVX]+)\s*:",ev["quote"])
            if part: parts.add(part[1])
        details = []
        if items: details.append("item " + ", ".join(map(str,sorted(items))))
        if parts: details.append("Part " + ", ".join(sorted(parts)))
        result.append(f"p. {page}" + (" (" + "; ".join(details) + ")" if details else ""))
    return "; ".join(result)


def summary_pdf(path, job, result):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Legal Review - " + job["reference"])
    width, height = A4
    y = height-38
    y = draw_paragraph(c, "LEGAL REPORT | DISCREPANCY REVIEW", 36, y, width-72, 15, True)
    y = draw_paragraph(c, short(job["reference"] or job["filename"], 100), 36, y-3, width-72, 10, True)
    y = draw_paragraph(c, f"Source: {short(job['filename'], 95)}\nPDF pages: {result['page_count']}  |  Uploaded by: {short(job['employee'], 40)}  |  {job['created_at'][:10]}", 36, y, width-72, 8, color=MUTED)
    c.setStrokeColor(TEAL)
    c.line(36, y-3, width-36, y-3)
    y -= 16
    y = draw_paragraph(c, report_label(result), 36, y, width-72, 9, True, RED if not result["complete"] or result["findings"] else TEAL)
    all_findings = result["findings"]
    shown = 0
    for finding in all_findings:
        location = locations(finding)
        parts = [(f"{finding['id']}  {finding['severity'].upper()} | {short(finding['title'], 88)}", 8.5, True, RED),
                 ("Location: " + location + " (PDF page order)", 7, False, MUTED),
                 (short(finding["explanation"], 210), 7.6, False, INK)]
        parts.append(("Action: " + short(finding["action"], 115), 7.2, False, INK))
        required = sum(para(t, s, b, co).wrap(width-80, 1000)[1]+2 for t,s,b,co in parts)+7
        if y-required < 107:
            break
        for t, s, b, co in parts:
            y = draw_paragraph(c, t, 40, y, width-80, s, b, co, padding=2)
        y -= 3
        c.setStrokeColor(colors.HexColor("#dde5e8"))
        c.line(36, y, width-36, y)
        y -= 4
        shown += 1
    if not all_findings:
        message = ("The preliminary document checks flagged no issues. AI analysis is still pending." if result.get("preliminary") else
                   "No evidence-backed discrepancies were returned. This does not establish title validity or prove the absence of errors.")
        y = draw_paragraph(c, message, 36, y-8, width-72, 10)
    footer = f"Showing {shown} of {len(all_findings)} findings. Full evidence and actions: {job.get('details_filename', 'detailed_report.pdf')}."
    draw_paragraph(c, footer, 36, 94, width-72, 8, True)
    warnings = result.get("warnings", [])
    if warnings:
        draw_paragraph(c, "Coverage note: " + short(" ".join(warnings), 235), 36, 69, width-72, 7.3, color=RED)
    draw_paragraph(c, "AI-assisted document review; advocate verification required. Source quotations were matched to extracted text. OCR and AI can miss or misinterpret content. This report does not approve legal sign-off.", 36, 38, width-72, 6.5, color=MUTED)
    c.showPage()
    c.save()


def detail_pdf(path, job, result):
    story = [para("Legal report discrepancy review", 19, True),
             para(job["reference"] or job["filename"], 12, True),
             para(f"Original: {job['filename']}\nUploaded by: {job['employee']}\nReview ID: {job['id']}\nReviewed: {result['reviewed_at']}\nModel: {result['model']} | Pages: {result['page_count']}", 8, color=MUTED),
             Spacer(1, 10), para(report_label(result), 10, True, RED),
             para("This is an internal document-consistency review. Page references use the original PDF page order. Source matching verifies quotations, not the AI's interpretation. Supporting records and legal conclusions still require an advocate's review.", 9)]
    if result["warnings"]:
        story += [para("Coverage and limitations", 11, True)]
        for warning in result["warnings"]:
            story.append(para("- " + warning, 9, color=RED))
    if result.get("validation_note"):
        story.append(para("Validation method: " + result["validation_note"],8,color=MUTED))
    for f in result["findings"]:
        story += [Spacer(1, 10), KeepTogether([para(f"{f['id']} | {f['severity'].upper()} | {f['title']}", 11, True),
                  para(f["explanation"], 9)])]
        for e in f["evidence"]:
            story += [para(f"PDF page {e['page']}" + (" (OCR)" if e.get("ocr") else ""), 8, True, MUTED), para(e["quote"], 8.5)]
        story += [para("Action: " + f["action"], 9), para("Detection: " + f["source"].replace("_", " "), 7.5, color=MUTED)]
    if not result["findings"]:
        message = ("The preliminary document checks flagged no issues. AI analysis is still pending." if result.get("preliminary") else
                   "No issues were flagged. This is not a title clearance or confirmation that the report is error-free.")
        story.append(para(message, 10))
    def footer(c, doc):
        c.setFont("Review", 7)
        c.setFillColor(MUTED)
        c.drawString(36, 23, "Legal Review LAN | Human review required")
        c.drawRightString(A4[0]-36, 23, str(doc.page))
    SimpleDocTemplate(str(path), pagesize=A4, topMargin=36, bottomMargin=40, leftMargin=36, rightMargin=36).build(story, onFirstPage=footer, onLaterPages=footer)
