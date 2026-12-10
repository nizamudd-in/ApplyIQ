from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TailorResumeRequest(BaseModel):
    job_id: UUID | None = None
    job_description: str = Field(default="")
    job_title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=255)
    master_resume_id: UUID | None = None
    template: str = Field(default="jakes_resume", max_length=64)


class GroundedBullet(BaseModel):
    text: str
    source_fact_ids: list[str] = Field(default_factory=list)
    edit_reason: str = ""


class GroundedSkill(BaseModel):
    name: str
    source_fact_ids: list[str] = Field(default_factory=list)


class GroundedExperience(BaseModel):
    organization: str
    role: str
    start_date: str = ""
    end_date: str = ""
    bullets: list[GroundedBullet] = Field(default_factory=list)


class GroundedProject(BaseModel):
    name: str
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    bullets: list[GroundedBullet] = Field(default_factory=list)


class GroundedEducation(BaseModel):
    institution: str
    degree: str = ""
    field_of_study: str = ""
    graduation_date: str = ""
    source_fact_ids: list[str] = Field(default_factory=list)


class GroundedCertification(BaseModel):
    name: str
    issuer: str = ""
    issue_date: str = ""
    source_fact_ids: list[str] = Field(default_factory=list)


class TailoredResumeContent(BaseModel):
    summary: str = ""
    summary_fact_ids: list[str] = Field(default_factory=list)
    skills: list[GroundedSkill] = Field(default_factory=list)
    experiences: list[GroundedExperience] = Field(default_factory=list)
    projects: list[GroundedProject] = Field(default_factory=list)
    education: list[GroundedEducation] = Field(default_factory=list)
    certifications: list[GroundedCertification] = Field(default_factory=list)
    unsupported_requirements: list[str] = Field(default_factory=list)


class TailoredResumeResponse(BaseModel):
    id: UUID
    user_id: UUID
    job_id: UUID | None
    master_resume_id: UUID | None
    version: int
    template: str
    content_json: dict[str, Any]
    has_tex: bool = False
    has_docx: bool
    has_pdf: bool
    validation_report_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class TailoredResumeSourceResponse(BaseModel):
    id: UUID
    version: int
    template: str
    tex_source: str
