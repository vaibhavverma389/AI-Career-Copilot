import io
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app.core.errors import AppError
from app.schemas.resume import ExtractedResumeData


def extract_text_from_pdf(content: bytes) -> str:
    """Extract plain text from uploaded PDF bytes safely."""
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise AppError("encrypted_pdf", "Encrypted PDF files cannot be processed. Upload an unlocked PDF.", 400)
        if len(reader.pages) > 15:
            raise AppError("pdf_too_many_pages", "PDF résumés must be 15 pages or fewer.", 400)
        pages_text: list[str] = []
        for page in reader.pages:
            extracted = page.extract_text() or ""
            if extracted.strip():
                pages_text.append(extracted)
        combined = "\n\n".join(pages_text).strip()
        if not combined:
            raise AppError(
                "empty_pdf_text",
                "No extractable text found in the PDF. Scanned image PDFs are not supported; paste text instead.",
                400,
            )
        return combined[:60000]
    except AppError:
        raise
    except Exception as exc:
        raise AppError("pdf_parse_failed", "Could not parse the uploaded PDF document.", 400) from exc


def generate_resume_pdf(
    *,
    full_name: str,
    email: str,
    headline: str,
    resume_data: ExtractedResumeData,
    summary_override: str | None = None,
    accepted_bullet_overrides: dict[str, str] | None = None,
    links: list[str] | None = None,
) -> bytes:
    """Generate a clean, ATS-friendly PDF résumé reflecting ONLY verified/accepted content."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "Name", parent=styles["Heading1"], fontSize=18, textColor=HexColor("#111827"), spaceAfter=2
    )
    sub_style = ParagraphStyle(
        "Sub", parent=styles["Normal"], fontSize=9.5, textColor=HexColor("#4B5563"), spaceAfter=8
    )
    sec_style = ParagraphStyle(
        "Sec",
        parent=styles["Heading2"],
        fontSize=10.5,
        textColor=HexColor("#1E3A8A"),
        spaceBefore=10,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=HexColor("#1F2937"), spaceAfter=3
    )
    bullet_style = ParagraphStyle(
        "Bullet",
        parent=styles["Normal"],
        fontSize=9.2,
        leading=12.5,
        leftIndent=14,
        textColor=HexColor("#1F2937"),
        spaceAfter=2,
    )
    bold_item = ParagraphStyle(
        "BoldItem", parent=styles["Normal"], fontSize=9.7, leading=13, textColor=HexColor("#111827"), spaceBefore=4, spaceAfter=1
    )

    overrides = accepted_bullet_overrides or {}
    story: list[object] = []

    story.append(Paragraph(escape(full_name or "Candidate Résumé"), name_style))
    meta_parts = [p for p in [email, headline, *(links or [])] if p]
    if meta_parts:
        story.append(Paragraph(escape("  |  ".join(meta_parts)), sub_style))
    story.append(HRFlowable(width="100%", thickness=0.8, color=HexColor("#D1D5DB"), spaceAfter=6))

    summary_text = (summary_override or resume_data.summary or "").strip()
    if summary_text:
        story.append(Paragraph("SUMMARY", sec_style))
        story.append(Paragraph(escape(summary_text), body_style))

    if resume_data.technical_skills:
        story.append(Paragraph("TECHNICAL SKILLS", sec_style))
        if resume_data.skill_categories:
            for grp in resume_data.skill_categories:
                story.append(
                    Paragraph(
                        f"<b>{escape(grp.category)}:</b> {escape(', '.join(grp.skills))}",
                        body_style,
                    )
                )
        else:
            story.append(Paragraph(escape(", ".join(resume_data.technical_skills)), body_style))

    all_exp = [*resume_data.work_experience, *resume_data.internships]
    if all_exp:
        story.append(Paragraph("EXPERIENCE &amp; INTERNSHIPS", sec_style))
        for exp in all_exp:
            header = f"<b>{escape(exp.role)}</b>"
            if exp.company:
                header += f" — {escape(exp.company)}"
            if exp.start_date or exp.end_date:
                dt = " – ".join(p for p in (exp.start_date, exp.end_date) if p)
                header += f"  <font color='#6B7280'>({escape(dt)})</font>"
            story.append(Paragraph(header, bold_item))
            for bullet in exp.bullets:
                final_b = overrides.get(bullet, bullet)
                story.append(Paragraph(f"• {escape(final_b)}", bullet_style))

    if resume_data.projects:
        story.append(Paragraph("PROJECTS", sec_style))
        for proj in resume_data.projects:
            p_head = f"<b>{escape(proj.name)}</b>"
            if proj.tech_stack:
                p_head += f"  <font color='#4B5563'>({escape(', '.join(proj.tech_stack[:8]))})</font>"
            story.append(Paragraph(p_head, bold_item))
            if proj.summary:
                story.append(Paragraph(escape(proj.summary), body_style))
            for bullet in proj.bullets:
                final_b = overrides.get(bullet, bullet)
                story.append(Paragraph(f"• {escape(final_b)}", bullet_style))

    if resume_data.education:
        story.append(Paragraph("EDUCATION", sec_style))
        for edu in resume_data.education:
            line = f"<b>{escape(edu.institution)}</b>"
            if edu.degree and edu.degree != "Unknown":
                line += f" — {escape(edu.degree)}"
            if edu.graduation_year:
                line += f" ({edu.graduation_year})"
            if edu.gpa:
                line += f" | GPA: {escape(edu.gpa)}"
            story.append(Paragraph(line, body_style))

    if resume_data.certifications:
        story.append(Paragraph("CERTIFICATIONS", sec_style))
        for cert in resume_data.certifications:
            c_line = cert.name + (f" — {cert.issuer}" if cert.issuer else "") + (f" ({cert.year})" if cert.year else "")
            story.append(Paragraph(f"• {escape(c_line)}", bullet_style))

    if resume_data.achievements:
        story.append(Paragraph("ACHIEVEMENTS", sec_style))
        for ach in resume_data.achievements:
            story.append(Paragraph(f"• {escape(ach)}", bullet_style))

    story.append(Spacer(1, 8))
    doc.build(story)  # type: ignore[arg-type]
    return buffer.getvalue()
