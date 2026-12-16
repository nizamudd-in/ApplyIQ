from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limit_ai_requests
from app.models.user import User
from app.schemas.resume import (
    ExtractResumeRequest,
    ExtractResumeResponse,
    MasterResumeDetailResponse,
    MasterResumeResponse,
)
from app.schemas.tailored_resume import (
    ATSAnalyzeRequest,
    TailoredResumeResponse,
    TailoredResumeSourceResponse,
    TailorResumeRequest,
    UpdateTailoredResumeRequest,
)
from app.services.resume_parser_service import ResumeParserService
from app.services.resume_tailoring_service import ResumeTailoringService
from app.api.routes.tailored_resumes import (
    analyze_tailored_resume_ats,
    delete_tailored_resume,
    download_tailored_resume,
    get_tailored_resume,
    get_tailored_resume_source,
    update_tailored_resume,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post(
    "/generate",
    response_model=TailoredResumeResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def generate_resume(
    payload: TailorResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    return await ResumeTailoringService.tailor_resume(
        db,
        user_id=current_user.id,
        job_id=payload.job_id,
        job_description=payload.job_description,
        job_title=payload.job_title,
        company=payload.company,
        master_resume_id=payload.master_resume_id,
        template=payload.template,
        layout=payload.layout.model_dump() if payload.layout else None,
    )


@router.get("/generated", response_model=list[TailoredResumeResponse])
def list_generated_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TailoredResumeResponse]:
    return ResumeTailoringService.list_tailored_resumes(db, current_user.id)


@router.get("/generated/{resume_id}", response_model=TailoredResumeResponse)
def get_generated_resume_detail(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    return get_tailored_resume(resume_id=resume_id, current_user=current_user, db=db)


@router.get("/generated/{resume_id}/download")
def download_generated_resume(
    resume_id: UUID,
    format: Literal["pdf", "docx", "tex"] = Query(default="pdf"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    return download_tailored_resume(
        resume_id=resume_id, format=format, current_user=current_user, db=db
    )


@router.get("/generated/{resume_id}/source", response_model=TailoredResumeSourceResponse)
def get_generated_resume_source(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeSourceResponse:
    return get_tailored_resume_source(resume_id=resume_id, current_user=current_user, db=db)


@router.put("/generated/{resume_id}", response_model=TailoredResumeResponse)
def update_generated_resume(
    resume_id: UUID,
    payload: UpdateTailoredResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    return update_tailored_resume(
        resume_id=resume_id, payload=payload, current_user=current_user, db=db
    )


@router.post("/generated/{resume_id}/ats-analyze")
def analyze_generated_resume_ats(
    resume_id: UUID,
    payload: ATSAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return analyze_tailored_resume_ats(
        resume_id=resume_id, payload=payload, current_user=current_user, db=db
    )


@router.delete("/generated/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_generated_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_tailored_resume(resume_id=resume_id, current_user=current_user, db=db)


@router.post("/upload", response_model=MasterResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_master_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeResponse:
    return await ResumeParserService.upload_resume(db, current_user.id, file)


@router.get("", response_model=list[MasterResumeResponse])
def list_master_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MasterResumeResponse]:
    return ResumeParserService.list_resumes(db, current_user.id)


@router.get("/{resume_id}", response_model=MasterResumeDetailResponse)
def get_master_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterResumeDetailResponse:
    return ResumeParserService.get_resume(db, current_user.id, resume_id)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_master_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ResumeParserService.delete_resume(db, current_user.id, resume_id)


@router.post("/extract", response_model=ExtractResumeResponse)
def extract_master_resume(
    payload: ExtractResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractResumeResponse:
    return ResumeParserService.extract_suggestions(db, current_user.id, payload.resume_id)
