"""Generate a tailored CV PDF from student profile + tailored content."""
import io
import os
from pathlib import Path
from typing import Optional

from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.db.supabase import get_supabase


TEMPLATE_PATH = Path(__file__).parent.parent.parent / "templates" / "cv_template.docx"


def build_cv_docx(profile: dict, tailored: dict) -> bytes:
    """Build a DOCX CV from profile data and AI-tailored content."""
    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    def heading(text: str, size: int = 13, bold: bool = True, color: Optional[tuple] = None):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.bold = bold
        run.font.size = Pt(size)
        if color:
            run.font.color.rgb = RGBColor(*color)
        return p

    def divider():
        p = doc.add_paragraph()
        p.add_run("─" * 80).font.size = Pt(8)

    # --- Header ---
    name_para = doc.add_paragraph()
    name_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name_para.add_run(profile.get("full_name", "").upper())
    name_run.bold = True
    name_run.font.size = Pt(18)

    contact_para = doc.add_paragraph()
    contact_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_parts = [
        profile.get("email", ""),
        profile.get("phone", ""),
        profile.get("linkedin_url", ""),
        profile.get("github_url", ""),
    ]
    contact_para.add_run(" | ".join(p for p in contact_parts if p)).font.size = Pt(9)

    divider()

    # --- Summary (tailored) ---
    if tailored.get("summary"):
        heading("PROFESSIONAL SUMMARY", 11)
        doc.add_paragraph(tailored["summary"])
        divider()

    # --- Education ---
    heading("EDUCATION", 11)
    edu_para = doc.add_paragraph()
    edu_para.add_run(f"{profile.get('degree', '')} in {profile.get('branch', '')}").bold = True
    doc.add_paragraph(
        f"{profile.get('college', '')} | CGPA: {profile.get('cgpa', '')} | Graduating: {profile.get('graduation_year', '')}"
    )
    divider()

    # --- Skills (tailored) ---
    skills = tailored.get("skills") or profile.get("skills", [])
    if skills:
        heading("SKILLS", 11)
        if isinstance(skills, list):
            doc.add_paragraph(", ".join(skills))
        else:
            doc.add_paragraph(str(skills))
        divider()

    # --- Projects (tailored) ---
    projects = tailored.get("projects") or profile.get("projects", [])
    if projects:
        heading("PROJECTS", 11)
        for proj in projects:
            if isinstance(proj, dict):
                p = doc.add_paragraph(style="List Bullet")
                run = p.add_run(proj.get("title", ""))
                run.bold = True
                tech = proj.get("tech", "")
                if tech:
                    p.add_run(f" [{tech}]").italic = True
                doc.add_paragraph(proj.get("description", ""))
            else:
                doc.add_paragraph(str(proj), style="List Bullet")
        divider()

    # --- Internships ---
    internships = profile.get("internships", [])
    if internships:
        heading("EXPERIENCE", 11)
        for intern in internships:
            if isinstance(intern, dict):
                p = doc.add_paragraph()
                p.add_run(f"{intern.get('role', '')} @ {intern.get('company', '')}").bold = True
                p.add_run(f"  |  {intern.get('duration', '')}")
                if intern.get("description"):
                    doc.add_paragraph(intern["description"])
        divider()

    # --- Achievements (tailored) ---
    achievements = tailored.get("achievements") or profile.get("achievements", [])
    if achievements:
        heading("ACHIEVEMENTS & CERTIFICATIONS", 11)
        for ach in achievements:
            doc.add_paragraph(str(ach), style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def upload_cv_to_storage(user_id: str, job_id: str, docx_bytes: bytes) -> str:
    """Upload CV DOCX to Supabase Storage and return storage path."""
    sb = get_supabase()
    path = f"{user_id}/{job_id}/cv.docx"
    sb.storage.from_("cvs").upload(path, docx_bytes, {"content-type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "upsert": "true"})
    return path


def get_cv_download_url(storage_path: str) -> str:
    sb = get_supabase()
    return sb.storage.from_("cvs").create_signed_url(storage_path, 3600)["signedURL"]
