import io
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import docx
import fitz  # PyMuPDF
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.profile import CandidateFact
from app.models.resume import MasterResume
from app.models.user import SourceType, VerificationStatus
from app.schemas.resume import (
    ExtractedSuggestionResponse,
    ExtractResumeResponse,
    MasterResumeDetailResponse,
    MasterResumeResponse,
)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(\+?\d[\d\s\-().]{7,}\d)")
URL_RE = re.compile(r"https?://[^\s)>\]]+")

SECTION_HEADERS = {
    "skills": {"skills", "technical skills", "core competencies", "technologies"},
    "experience": {"experience", "work experience", "employment", "professional experience"},
    "education": {"education", "academic background", "academics"},
    "projects": {"projects", "selected projects", "personal projects"},
    "certifications": {"certifications", "certificates", "licenses"},
}


class ResumeParserService:
    @staticmethod
    def _storage_root() -> Path:
        root = get_settings().file_storage_path.resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def _validate_and_parse_bytes(filename: str, content_type: str, data: bytes) -> tuple[str, str]:
        if not filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required.",
            )

        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file extension. Only PDF and DOCX are allowed.",
            )

        normalized_mime = (content_type or "").split(";")[0].strip().lower()
        if normalized_mime not in ALLOWED_MIME_TYPES[ext]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid MIME type '{normalized_mime}' for {ext} file.",
            )

        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        if len(data) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum size of {get_settings().max_upload_size_mb} MB.",
            )

        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Malformed PDF file (invalid header).",
                )
            text = ResumeParserService._extract_pdf_text(data)
        else:
            if not data.startswith(b"PK\x03\x04"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Malformed DOCX file (invalid ZIP header).",
                )
            text = ResumeParserService._extract_docx_text(data)

        if not text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No readable text could be extracted from the uploaded file.",
            )

        return ext, text

    @staticmethod
    def _extract_pdf_text(data: bytes) -> str:
        try:
            with fitz.open(stream=data, filetype="pdf") as doc:
                pages = [page.get_text("text") for page in doc]
            return "\n".join(pages).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to parse PDF file. The file may be corrupted.",
            ) from exc

    @staticmethod
    def _extract_docx_text(data: bytes) -> str:
        try:
            document = docx.Document(io.BytesIO(data))
            parts: list[str] = [p.text.strip() for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    row_text = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if row_text:
                        parts.append(row_text)
            return "\n".join(parts).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to parse DOCX file. The file may be corrupted.",
            ) from exc

    @staticmethod
    async def upload_resume(db: Session, user_id: UUID, file: UploadFile) -> MasterResumeResponse:
        data = await file.read()
        ext, parsed_text = ResumeParserService._validate_and_parse_bytes(
            file.filename or "",
            file.content_type or "",
            data,
        )

        storage_key = f"{user_id}/{uuid4()}{ext}"
        dest = ResumeParserService._storage_root() / storage_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

        resume = MasterResume(
            user_id=user_id,
            original_filename=Path(file.filename or "resume").name[:255],
            storage_key=storage_key,
            mime_type=(file.content_type or "").split(";")[0].strip().lower(),
            file_size=len(data),
            parsed_text_reference=f"db:{len(parsed_text)}",
            parsed_text=parsed_text,
        )
        db.add(resume)
        db.commit()
        db.refresh(resume)

        return ResumeParserService._to_response(resume)

    @staticmethod
    def list_resumes(db: Session, user_id: UUID) -> list[MasterResumeResponse]:
        rows = db.scalars(
            select(MasterResume)
            .where(MasterResume.user_id == user_id)
            .order_by(MasterResume.created_at.desc())
        )
        return [ResumeParserService._to_response(r) for r in rows]

    @staticmethod
    def get_resume(db: Session, user_id: UUID, resume_id: UUID) -> MasterResumeDetailResponse:
        resume = db.scalar(
            select(MasterResume).where(
                MasterResume.id == resume_id, MasterResume.user_id == user_id
            )
        )
        if resume is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Master resume not found."
            )
        return MasterResumeDetailResponse(
            id=resume.id,
            user_id=resume.user_id,
            original_filename=resume.original_filename,
            mime_type=resume.mime_type,
            file_size=resume.file_size,
            has_parsed_text=bool(resume.parsed_text),
            created_at=resume.created_at,
            parsed_text=resume.parsed_text,
        )

    @staticmethod
    def delete_resume(db: Session, user_id: UUID, resume_id: UUID) -> None:
        resume = db.scalar(
            select(MasterResume).where(
                MasterResume.id == resume_id, MasterResume.user_id == user_id
            )
        )
        if resume is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Master resume not found."
            )

        file_path = ResumeParserService._storage_root() / resume.storage_key
        if file_path.exists():
            file_path.unlink(missing_ok=True)

        db.delete(resume)
        db.commit()

    @staticmethod
    def extract_suggestions(db: Session, user_id: UUID, resume_id: UUID) -> ExtractResumeResponse:
        resume = db.scalar(
            select(MasterResume).where(
                MasterResume.id == resume_id, MasterResume.user_id == user_id
            )
        )
        if resume is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Master resume not found."
            )

        source_ref = f"master_resume:{resume.id}"
        db.execute(
            delete(CandidateFact).where(
                CandidateFact.user_id == user_id,
                CandidateFact.source_type == SourceType.MASTER_RESUME,
                CandidateFact.source_reference == source_ref,
                CandidateFact.verification_status == VerificationStatus.UNVERIFIED,
            )
        )

        extracted_items = ResumeParserService._parse_structured_facts(resume.parsed_text)
        suggestions: list[ExtractedSuggestionResponse] = []

        for category, value_json in extracted_items:
            fact = CandidateFact(
                user_id=user_id,
                category=category,
                value_json=value_json,
                source_type=SourceType.MASTER_RESUME,
                source_reference=source_ref,
                verification_status=VerificationStatus.UNVERIFIED,
                verified_at=None,
            )
            db.add(fact)
            db.flush()
            suggestions.append(
                ExtractedSuggestionResponse(
                    fact_id=fact.id,
                    category=fact.category,
                    value_json=fact.value_json,
                    source_type=fact.source_type,
                    source_reference=fact.source_reference,
                    verification_status=fact.verification_status,
                )
            )

        db.commit()
        return ExtractResumeResponse(
            resume_id=resume.id,
            parsed_text_length=len(resume.parsed_text),
            suggestions=suggestions,
        )

    @staticmethod
    def _parse_structured_facts(text: str) -> list[tuple[str, dict[str, Any]]]:
        items: list[tuple[str, dict[str, Any]]] = []
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        # Contact info
        emails = EMAIL_RE.findall(text)
        if emails:
            items.append(("contact", {"email": emails[0]}))
        phones = PHONE_RE.findall(text)
        if phones:
            items.append(("contact", {"phone": phones[0].strip()}))
        for url in URL_RE.findall(text):
            if "github.com" in url.lower():
                items.append(("link", {"label": "github", "url": url}))
            elif "linkedin.com" in url.lower():
                items.append(("link", {"label": "linkedin", "url": url}))

        # Section-based extraction
        current_section: str | None = None
        section_lines: dict[str, list[str]] = {k: [] for k in SECTION_HEADERS}

        for line in lines:
            normalized = re.sub(r"[:\-_]+$", "", line).strip().lower()
            matched_section = None
            for section_name, aliases in SECTION_HEADERS.items():
                if normalized in aliases:
                    matched_section = section_name
                    break
            if matched_section:
                current_section = matched_section
                continue
            if current_section:
                section_lines[current_section].append(line)

        # Skills
        for line in section_lines["skills"]:
            cleaned = line.lstrip("•-* ").strip()
            for token in re.split(r"[,|;/]", cleaned):
                skill = token.strip()
                if 1 < len(skill) <= 60:
                    items.append(("skill", {"name": skill}))

        # Education
        for line in section_lines["education"]:
            cleaned = line.lstrip("•-* ").strip()
            if len(cleaned) > 3:
                items.append(
                    ("education", {"institution": cleaned, "degree": "", "field_of_study": ""})
                )

        # Experience
        for line in section_lines["experience"]:
            cleaned = line.lstrip("•-* ").strip()
            if len(cleaned) > 3:
                items.append(
                    ("experience", {"organization": cleaned, "role": cleaned, "description": ""})
                )

        # Projects
        for line in section_lines["projects"]:
            cleaned = line.lstrip("•-* ").strip()
            if len(cleaned) > 3:
                items.append(("project", {"name": cleaned[:120], "description": cleaned}))

        # Certifications
        for line in section_lines["certifications"]:
            cleaned = line.lstrip("•-* ").strip()
            if len(cleaned) > 3:
                items.append(("certification", {"name": cleaned[:120], "issuer": ""}))

        return items

    @staticmethod
    def _to_response(resume: MasterResume) -> MasterResumeResponse:
        return MasterResumeResponse(
            id=resume.id,
            user_id=resume.user_id,
            original_filename=resume.original_filename,
            mime_type=resume.mime_type,
            file_size=resume.file_size,
            has_parsed_text=bool(resume.parsed_text),
            created_at=resume.created_at,
        )
