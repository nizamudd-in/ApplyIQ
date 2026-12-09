from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.resume import (
    ExtractResumeRequest,
    ExtractResumeResponse,
    MasterResumeDetailResponse,
    MasterResumeResponse,
)
from app.services.resume_parser_service import ResumeParserService

router = APIRouter(prefix="/resumes", tags=["resumes"])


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
