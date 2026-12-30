from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.automation import Application, ApplicationStatus
from app.models.job import Job
from app.models.tailored_resume import TailoredResume
from app.models.user import User
from app.schemas.application import ApplicationCreate, ApplicationResponse, ApplicationUpdate
from app.services.job_service import JobService
from app.services.outreach.auto_outreach_service import AutoOutreachService

router = APIRouter(prefix="/applications", tags=["applications"])


def _to_response(db: Session, app_row: Application) -> ApplicationResponse:
    job = db.scalar(select(Job).where(Job.id == app_row.job_id, Job.user_id == app_row.user_id))
    return ApplicationResponse(
        id=app_row.id,
        user_id=app_row.user_id,
        job_id=app_row.job_id,
        tailored_resume_id=app_row.tailored_resume_id,
        status=app_row.status,
        applied_at=app_row.applied_at,
        notes=app_row.notes,
        job_title=job.title if job else "",
        job_company=job.company if job else "",
        job_url=job.job_url if job else "",
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
    )


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    JobService.get_job(db, current_user.id, payload.job_id)

    if payload.tailored_resume_id is not None:
        tr = db.scalar(
            select(TailoredResume).where(
                TailoredResume.id == payload.tailored_resume_id,
                TailoredResume.user_id == current_user.id,
            )
        )
        if tr is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Tailored resume not found."
            )

    app_row = Application(
        user_id=current_user.id,
        job_id=payload.job_id,
        tailored_resume_id=payload.tailored_resume_id,
        status=payload.status,
        applied_at=datetime.now(UTC) if payload.status == ApplicationStatus.APPLIED else None,
        notes=payload.notes.strip(),
    )
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    if app_row.status == ApplicationStatus.APPLIED:
        background_tasks.add_task(
            AutoOutreachService.run_for_applied_job_bg, current_user.id, app_row.job_id
        )
    return _to_response(db, app_row)


@router.get("", response_model=list[ApplicationResponse])
def list_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    rows = db.scalars(
        select(Application)
        .where(Application.user_id == current_user.id)
        .order_by(Application.updated_at.desc())
    )
    return [_to_response(db, r) for r in rows]


@router.put("/{application_id}", response_model=ApplicationResponse)
def update_application(
    application_id: UUID,
    payload: ApplicationUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    app_row = db.scalar(
        select(Application).where(
            Application.id == application_id, Application.user_id == current_user.id
        )
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    was_applied = app_row.status == ApplicationStatus.APPLIED
    if payload.status is not None:
        app_row.status = payload.status
        if payload.status == ApplicationStatus.APPLIED and app_row.applied_at is None:
            app_row.applied_at = datetime.now(UTC)
    if payload.tailored_resume_id is not None:
        app_row.tailored_resume_id = payload.tailored_resume_id
    if payload.notes is not None:
        app_row.notes = payload.notes.strip()

    db.commit()
    db.refresh(app_row)
    if not was_applied and app_row.status == ApplicationStatus.APPLIED:
        background_tasks.add_task(
            AutoOutreachService.run_for_applied_job_bg, current_user.id, app_row.job_id
        )
    return _to_response(db, app_row)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    app_row = db.scalar(
        select(Application).where(
            Application.id == application_id, Application.user_id == current_user.id
        )
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    db.delete(app_row)
    db.commit()
