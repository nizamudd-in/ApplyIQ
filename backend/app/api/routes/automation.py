from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_ai_requests
from app.models.user import User
from app.schemas.automation import (
    ApplicationContextCreateRequest,
    ApplicationContextResponse,
    AssociateContextRequest,
    AutofillResultRequest,
    PreparationResponse,
    PrepareApplicationRequest,
)
from app.services.context_service import ContextService
from app.services.preparation_service import PreparationService

router = APIRouter(prefix="/automation", tags=["automation"])


@router.post(
    "/contexts",
    response_model=ApplicationContextResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_context(
    payload: ApplicationContextCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationContextResponse:
    return ContextService.create_or_update_context(db, current_user.id, payload)


@router.get("/contexts/resolve", response_model=ApplicationContextResponse)
def resolve_context(
    url: str = Query(min_length=1),
    context_id: UUID | None = Query(default=None),
    tab_key: str = Query(default=""),
    job_title: str = Query(default=""),
    company: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationContextResponse:
    return ContextService.resolve_context(
        db,
        user_id=current_user.id,
        url=url,
        context_id=context_id,
        tab_key=tab_key,
        job_title=job_title,
        company=company,
    )


@router.post(
    "/contexts/{context_id}/associate",
    response_model=ApplicationContextResponse,
)
def associate_context(
    context_id: UUID,
    payload: AssociateContextRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationContextResponse:
    return ContextService.associate_application_url(
        db, user_id=current_user.id, context_id=context_id, payload=payload
    )


@router.delete("/contexts/expired")
def cleanup_expired_contexts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    removed = ContextService.cleanup_expired(db, current_user.id)
    return {"removed": removed}


@router.post(
    "/prepare-application",
    response_model=PreparationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_ai_requests)],
)
async def prepare_application(
    payload: PrepareApplicationRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreparationResponse:
    prep = PreparationService.create_preparation(db, current_user.id, payload)
    if prep.status.value == "CREATED":
        background_tasks.add_task(
            PreparationService.run_preparation,
            prep.id,
            current_user.id,
            payload,
        )
    return PreparationService.to_response(prep)


@router.get("/preparations/{preparation_id}", response_model=PreparationResponse)
def get_preparation(
    preparation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreparationResponse:
    return PreparationService.get_preparation(db, current_user.id, preparation_id)


@router.post("/preparations/{preparation_id}/cancel", response_model=PreparationResponse)
def cancel_preparation(
    preparation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreparationResponse:
    return PreparationService.cancel_preparation(db, current_user.id, preparation_id)


@router.post(
    "/preparations/{preparation_id}/autofill-result",
    response_model=PreparationResponse,
)
def record_autofill_result(
    preparation_id: UUID,
    payload: AutofillResultRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreparationResponse:
    return PreparationService.record_autofill_result(db, current_user.id, preparation_id, payload)


@router.get("/preparations/{preparation_id}/cover-letter/download")
def download_cover_letter_pdf(
    preparation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    prep = PreparationService.get_preparation(db, current_user.id, preparation_id)
    cl = prep.cover_letter or {}
    pdf_key = cl.get("pdf_storage_key")
    if not pdf_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cover letter PDF is not available for this preparation.",
        )
    base_dir = Path(get_settings().file_storage_path).resolve()
    target = (base_dir / str(pdf_key)).resolve()
    if not target.is_relative_to(base_dir) or not target.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cover letter PDF file not found.",
        )
    return FileResponse(
        path=target,
        media_type="application/pdf",
        filename="cover_letter.pdf",
    )
