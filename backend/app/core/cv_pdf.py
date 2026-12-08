"""Build a one-column PDF CV from the student's saved profile. No AI: only what they typed."""
import io
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate

INK = HexColor("#111827")
ACCENT = HexColor("#1d4ed8")

NAME = ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=20, leading=24, alignment=TA_CENTER, textColor=INK)
CONTACT = ParagraphStyle("contact", fontName="Helvetica", fontSize=9, leading=13, alignment=TA_CENTER, textColor=INK)
SECTION = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=10, textColor=ACCENT)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK)
ITEM = ParagraphStyle("item", parent=BODY, spaceBefore=4)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=12, bulletIndent=2)


def _text(value) -> str:
    """Make user text safe for reportlab and its built-in fonts."""
    s = str(value or "").replace("₹", "Rs. ").strip()
    s = s.encode("cp1252", errors="replace").decode("cp1252")
    return escape(s).replace("\n", "<br/>")


def _section(title: str, entries: list[list]) -> list:
    """entries: one list of paragraphs per job, project or line."""
    if not entries:
        return []
    head = [Paragraph(title, SECTION), HRFlowable(width="100%", thickness=0.7, color=ACCENT, spaceAfter=3)]
    # Keep a heading on the same page as its first entry
    # (nesting KeepTogether inside another forces page breaks, so each is built flat)
    return [KeepTogether(head + entries[0]), *(KeepTogether(e) for e in entries[1:])]


def build_cv_pdf(profile: dict) -> bytes:
    p = profile
    story = [Paragraph(_text(p.get("full_name")) or "Your Name", NAME)]

    contact = [p.get(k) for k in ("email", "phone", "linkedin_url", "github_url")]
    story.append(Paragraph("  |  ".join(_text(c) for c in contact if c), CONTACT))

    education = []
    degree = " in ".join(_text(x) for x in (p.get("degree"), p.get("branch")) if x)
    if degree:
        education.append(Paragraph(f"<b>{degree}</b>", BODY))
    details = [
        _text(p.get("college")),
        f"CGPA: {_text(p['cgpa'])}" if p.get("cgpa") else "",
        f"Graduating: {_text(p['graduation_year'])}" if p.get("graduation_year") else "",
    ]
    if any(details):
        education.append(Paragraph("  |  ".join(d for d in details if d), BODY))
    story += _section("EDUCATION", [education] if education else [])

    skills = ", ".join(_text(s) for s in p.get("skills") or [])
    story += _section("SKILLS", [[Paragraph(skills, BODY)]] if skills else [])

    experience = []
    for job in p.get("internships") or []:
        title = " - ".join(_text(x) for x in (job.get("role"), job.get("company")) if x)
        if not title:
            continue
        duration = f"  |  {_text(job['duration'])}" if job.get("duration") else ""
        block = [Paragraph(f"<b>{title}</b>{duration}", ITEM)]
        if job.get("description"):
            block.append(Paragraph(_text(job["description"]), BODY))
        experience.append(block)
    story += _section("EXPERIENCE", experience)

    projects = []
    for project in p.get("projects") or []:
        if not project.get("title"):
            continue
        tech = f"  <i>({_text(project['tech'])})</i>" if project.get("tech") else ""
        block = [Paragraph(f"<b>{_text(project['title'])}</b>{tech}", ITEM)]
        for key in ("description", "link"):
            if project.get(key):
                block.append(Paragraph(_text(project[key]), BODY))
        projects.append(block)
    story += _section("PROJECTS", projects)

    achievements = [[Paragraph(_text(a), BULLET, bulletText="•")] for a in p.get("achievements") or [] if a]
    story += _section("ACHIEVEMENTS & CERTIFICATIONS", achievements)

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, title=f"{p.get('full_name', '')} CV",
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
    ).build(story)
    return buffer.getvalue()
