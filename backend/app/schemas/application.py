from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.automation import ApplicationStatus


class ApplicationCreate(BaseModel):
    job_id: UUID
    tailored_resume_id: UUID | None = None
    status: ApplicationStatus = ApplicationStatus.SAVED
    notes: str = Field(default="")


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    tailored_resume_id: UUID | None = None
    notes: str | None = None


class ApplicationResponse(BaseModel):
    id: UUID
    user_id: UUID
    job_id: UUID
    tailored_resume_id: UUID | None
    status: ApplicationStatus
    applied_at: datetime | None
    notes: str
    job_title: str = ""
    job_company: str = ""
    job_url: str = ""
    created_at: datetime
    updated_at: datetime
