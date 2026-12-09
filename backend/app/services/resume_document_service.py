import shutil
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID

import docx
from docx.shared import Inches, Pt

from app.core.config import get_settings


class ResumeDocumentService:
    @staticmethod
    def _storage_root() -> Path:
        root = get_settings().file_storage_path.resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def resolve_path(storage_key: str) -> Path:
        return ResumeDocumentService._storage_root() / storage_key

    @staticmethod
    def generate_documents(
        *,
        user_id: UUID,
        resume_id: UUID,
        version: int,
        header: dict[str, Any],
        content: dict[str, Any],
    ) -> tuple[str, str | None]:
        rel_dir = f"{user_id}/tailored"
        out_dir = ResumeDocumentService._storage_root() / rel_dir
        out_dir.mkdir(parents=True, exist_ok=True)

        base_name = f"{resume_id}_v{version}"
        docx_rel_key = f"{rel_dir}/{base_name}.docx"
        docx_path = ResumeDocumentService._storage_root() / docx_rel_key

        ResumeDocumentService._build_ats_docx(docx_path, header=header, content=content)

        pdf_rel_key = ResumeDocumentService._try_convert_to_pdf(
            docx_path=docx_path, out_dir=out_dir, rel_dir=rel_dir, base_name=base_name
        )
        return docx_rel_key, pdf_rel_key

    @staticmethod
    def _build_ats_docx(
        output_path: Path,
        *,
        header: dict[str, Any],
        content: dict[str, Any],
    ) -> None:
        doc = docx.Document()
        for section in doc.sections:
            section.top_margin = Inches(0.6)
            section.bottom_margin = Inches(0.6)
            section.left_margin = Inches(0.7)
            section.right_margin = Inches(0.7)

        normal_style = doc.styles["Normal"]
        normal_style.font.name = "Calibri"
        normal_style.font.size = Pt(10.5)

        # Header
        name_p = doc.add_paragraph()
        name_run = name_p.add_run(header.get("full_name") or "Candidate")
        name_run.bold = True
        name_run.font.size = Pt(16)

        contact_parts = [
            p
            for p in [
                header.get("email", ""),
                header.get("phone", ""),
                header.get("location", ""),
                header.get("linkedin", ""),
                header.get("github", ""),
            ]
            if p
        ]
        if contact_parts:
            contact_p = doc.add_paragraph(" | ".join(contact_parts))
            contact_p.paragraph_format.space_after = Pt(8)

        def _add_section_heading(title: str) -> None:
            h = doc.add_paragraph()
            h.paragraph_format.space_before = Pt(8)
            h.paragraph_format.space_after = Pt(3)
            run = h.add_run(title.upper())
            run.bold = True
            run.font.size = Pt(11)

        if content.get("summary"):
            _add_section_heading("Summary")
            doc.add_paragraph(str(content["summary"]))

        skills = content.get("skills") or []
        if skills:
            _add_section_heading("Skills")
            skill_names = [s.get("name", "") for s in skills if s.get("name")]
            if skill_names:
                doc.add_paragraph(", ".join(skill_names))

        experiences = content.get("experiences") or []
        if experiences:
            _add_section_heading("Experience")
            for exp in experiences:
                title_p = doc.add_paragraph()
                title_p.paragraph_format.space_after = Pt(2)
                role_run = title_p.add_run(
                    f"{exp.get('role', '')} — {exp.get('organization', '')}".strip(" —")
                )
                role_run.bold = True
                dates = " - ".join(
                    d for d in [exp.get("start_date", ""), exp.get("end_date", "")] if d
                )
                if dates:
                    title_p.add_run(f" ({dates})")
                for b in exp.get("bullets") or []:
                    if b.get("text"):
                        doc.add_paragraph(str(b["text"]), style="List Bullet")

        projects = content.get("projects") or []
        if projects:
            _add_section_heading("Projects")
            for proj in projects:
                proj_p = doc.add_paragraph()
                proj_p.paragraph_format.space_after = Pt(2)
                pr = proj_p.add_run(str(proj.get("name", "")))
                pr.bold = True
                if proj.get("description"):
                    proj_p.add_run(f": {proj['description']}")
                for b in proj.get("bullets") or []:
                    if b.get("text"):
                        doc.add_paragraph(str(b["text"]), style="List Bullet")

        education = content.get("education") or []
        if education:
            _add_section_heading("Education")
            for edu in education:
                line = " — ".join(
                    p
                    for p in [
                        edu.get("institution", ""),
                        f"{edu.get('degree', '')} {edu.get('field_of_study', '')}".strip(),
                        edu.get("graduation_date", ""),
                    ]
                    if p
                )
                if line:
                    doc.add_paragraph(line)

        certifications = content.get("certifications") or []
        if certifications:
            _add_section_heading("Certifications")
            for cert in certifications:
                line = " — ".join(
                    p
                    for p in [
                        cert.get("name", ""),
                        cert.get("issuer", ""),
                        cert.get("issue_date", ""),
                    ]
                    if p
                )
                if line:
                    doc.add_paragraph(line)

        doc.save(str(output_path))

    @staticmethod
    def _try_convert_to_pdf(
        *,
        docx_path: Path,
        out_dir: Path,
        rel_dir: str,
        base_name: str,
    ) -> str | None:
        soffice = shutil.which("soffice")
        if not soffice:
            return None
        try:
            proc = subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(out_dir),
                    str(docx_path),
                ],
                capture_output=True,
                timeout=30,
                check=False,
            )
            pdf_path = out_dir / f"{base_name}.pdf"
            if proc.returncode == 0 and pdf_path.exists():
                return f"{rel_dir}/{base_name}.pdf"
        except Exception:
            return None
        return None
