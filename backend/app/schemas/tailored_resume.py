from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class LayoutConfig(BaseModel):
    paper_size: str = Field(default="a4")
    font_size_pt: int = Field(default=11)
    font_family: str = Field(default="serif")
    margin_in: float = Field(default=0.5)
    line_spacing: float = Field(default=1.0)
    section_order: list[str] = Field(
        default_factory=lambda: [
            "summary",
            "education",
            "experience",
            "projects",
            "skills",
            "certifications",
        ]
    )
    hidden_sections: list[str] = Field(default_factory=list)


class TailorResumeRequest(BaseModel):
    job_id: UUID | None = None
    job_description: str = Field(default="")
    job_title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=255)
    master_resume_id: UUID | None = None
    template: str = Field(default="jakes_resume", max_length=64)
    layout: LayoutConfig | None = None


class UpdateTailoredResumeRequest(BaseModel):
    template: str | None = Field(default=None, max_length=64)
    content_json: dict[str, Any]
    save_as_new_version: bool = False
    job_description: str = Field(default="")


class ATSAnalyzeRequest(BaseModel):
    job_description: str = Field(default="")
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)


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
    job_title: str = ""
    company: str = ""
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
