from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.user import SourceType, VerificationStatus


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=200)
    professional_summary: str | None = None
    links_json: dict[str, Any] | None = None
    preferences_json: dict[str, Any] | None = None
    languages_json: list[dict[str, Any]] | None = None


class CandidateProfileBaseResponse(BaseModel):
    id: UUID
    user_id: UUID
    full_name: str
    email: str
    phone: str
    location: str
    professional_summary: str
    links_json: dict[str, Any]
    preferences_json: dict[str, Any]
    languages_json: list[Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EducationCreate(BaseModel):
    institution: str = Field(min_length=1, max_length=255)
    degree: str = Field(default="", max_length=255)
    field_of_study: str = Field(default="", max_length=255)
    start_date: str = Field(default="", max_length=32)
    end_date: str = Field(default="", max_length=32)
    graduation_date: str = Field(default="", max_length=32)


class EducationUpdate(BaseModel):
    institution: str | None = Field(default=None, min_length=1, max_length=255)
    degree: str | None = Field(default=None, max_length=255)
    field_of_study: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    graduation_date: str | None = Field(default=None, max_length=32)


class EducationResponse(BaseModel):
    id: UUID
    user_id: UUID
    institution: str
    degree: str
    field_of_study: str
    start_date: str
    end_date: str
    graduation_date: str
    source_type: SourceType
    verification_status: VerificationStatus
    source_fact_ids: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    proficiency: str | None = Field(default=None, max_length=64)


class SkillUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    proficiency: str | None = Field(default=None, max_length=64)


class SkillResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    proficiency: str | None
    source_type: SourceType
    verification_status: VerificationStatus
    source_fact_ids: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExperienceCreate(BaseModel):
    organization: str = Field(min_length=1, max_length=255)
    role: str = Field(min_length=1, max_length=255)
    employment_type: str = Field(default="", max_length=80)
    start_date: str = Field(default="", max_length=32)
    end_date: str = Field(default="", max_length=32)
    description: str = Field(default="")


class ExperienceUpdate(BaseModel):
    organization: str | None = Field(default=None, min_length=1, max_length=255)
    role: str | None = Field(default=None, min_length=1, max_length=255)
    employment_type: str | None = Field(default=None, max_length=80)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    description: str | None = None


class ExperienceResponse(BaseModel):
    id: UUID
    user_id: UUID
    organization: str
    role: str
    employment_type: str
    start_date: str
    end_date: str
    description: str
    source_type: SourceType
    verification_status: VerificationStatus
    source_fact_ids: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="")
    technologies: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    technologies: list[str] | None = None
    links: list[str] | None = None


class ProjectResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    description: str
    technologies: list[str]
    links: list[str]
    source_type: SourceType
    verification_status: VerificationStatus
    source_fact_ids: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CertificationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    issuer: str = Field(default="", max_length=255)
    issue_date: str = Field(default="", max_length=32)
    expiry_date: str = Field(default="", max_length=32)


class CertificationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    issuer: str | None = Field(default=None, max_length=255)
    issue_date: str | None = Field(default=None, max_length=32)
    expiry_date: str | None = Field(default=None, max_length=32)


class CertificationResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    issuer: str
    issue_date: str
    expiry_date: str
    source_type: SourceType
    verification_status: VerificationStatus
    source_fact_ids: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CandidateFactResponse(BaseModel):
    id: UUID
    user_id: UUID
    category: str
    value_json: dict[str, Any]
    source_type: SourceType
    source_reference: str
    verification_status: VerificationStatus
    verified_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class VerifyEntityRequest(BaseModel):
    entity_type: Literal["education", "skill", "experience", "project", "certification", "fact"]
    entity_id: UUID
    status: VerificationStatus


class FullProfileResponse(BaseModel):
    profile: CandidateProfileBaseResponse
    education: list[EducationResponse]
    skills: list[SkillResponse]
    experiences: list[ExperienceResponse]
    projects: list[ProjectResponse]
    certifications: list[CertificationResponse]
    facts: list[CandidateFactResponse]


class JsonResumeImportRequest(BaseModel):
    data: dict[str, Any]
    mark_verified: bool = False


class JsonResumeImportResponse(BaseModel):
    updated_profile: bool
    skills_added: int
    education_added: int
    experiences_added: int
    projects_added: int
    certifications_added: int
    verification_status: VerificationStatus
