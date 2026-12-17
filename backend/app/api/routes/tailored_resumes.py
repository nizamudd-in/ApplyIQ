from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.tailored_resume import (
    ATSAnalyzeRequest,
    TailoredResumeResponse,
    TailoredResumeSourceResponse,
    UpdateTailoredResumeRequest,
)
from app.services.resume_document_service import ResumeDocumentService
from app.services.resume_tailoring_service import ResumeTailoringService

router = APIRouter(prefix="/tailored-resumes", tags=["tailored-resumes"])


@router.get("", response_model=list[TailoredResumeResponse])
def list_tailored_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TailoredResumeResponse]:
    return ResumeTailoringService.list_tailored_resumes(db, current_user.id)


@router.get("/{resume_id}", response_model=TailoredResumeResponse)
def get_tailored_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    record = ResumeTailoringService.get_tailored_resume(db, current_user.id, resume_id)
    return ResumeTailoringService.to_response(record, db=db)


@router.get("/{resume_id}/download")
def download_tailored_resume(
    resume_id: UUID,
    format: Literal["docx", "pdf", "tex"] = Query(default="docx"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    record = ResumeTailoringService.get_tailored_resume(db, current_user.id, resume_id)
    if format == "pdf":
        if not record.pdf_storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="PDF version is not available on this environment; download DOCX instead.",
            )
        path = ResumeDocumentService.resolve_path(record.pdf_storage_key)
        media_type = "application/pdf"
        filename = ResumeTailoringService.get_download_filename(db, record, "pdf")
    elif format == "tex":
        if not record.tex_storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="LaTeX source is not available for this resume.",
            )
        path = ResumeDocumentService.resolve_path(record.tex_storage_key)
        media_type = "application/x-tex"
        filename = ResumeTailoringService.get_download_filename(db, record, "tex")
    else:
        path = ResumeDocumentService.resolve_path(record.docx_storage_key)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = ResumeTailoringService.get_download_filename(db, record, "docx")

    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume file not found on disk."
        )
    return FileResponse(path=str(path), media_type=media_type, filename=filename)


@router.get("/{resume_id}/source", response_model=TailoredResumeSourceResponse)
def get_tailored_resume_source(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeSourceResponse:
    record = ResumeTailoringService.get_tailored_resume(db, current_user.id, resume_id)
    if not record.tex_storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="LaTeX source is not available for this resume.",
        )
    path = ResumeDocumentService.resolve_path(record.tex_storage_key)
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="LaTeX file not found on disk."
        )
    return TailoredResumeSourceResponse(
        id=record.id,
        version=record.version,
        template=record.template,
        tex_source=path.read_text(encoding="utf-8"),
    )


@router.put("/{resume_id}", response_model=TailoredResumeResponse)
def update_tailored_resume(
    resume_id: UUID,
    payload: UpdateTailoredResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    return ResumeTailoringService.update_tailored_resume(
        db, user_id=current_user.id, resume_id=resume_id, payload=payload
    )


@router.post("/{resume_id}/ats-analyze")
def analyze_tailored_resume_ats(
    resume_id: UUID,
    payload: ATSAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ResumeTailoringService.analyze_ats(
        db,
        user_id=current_user.id,
        resume_id=resume_id,
        job_description=payload.job_description,
        required_skills=payload.required_skills,
        preferred_skills=payload.preferred_skills,
    )


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tailored_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ResumeTailoringService.delete_tailored_resume(db, current_user.id, resume_id)


@router.post("/{resume_id}/regenerate", response_model=TailoredResumeResponse)
async def regenerate_tailored_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    existing = ResumeTailoringService.get_tailored_resume(db, current_user.id, resume_id)
    return await ResumeTailoringService.tailor_resume(
        db,
        user_id=current_user.id,
        job_id=existing.job_id,
        master_resume_id=existing.master_resume_id,
        template=existing.template,
    )
