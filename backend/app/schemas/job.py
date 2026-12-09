from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    job_url: str = Field(default="", max_length=1024)
    application_url: str = Field(default="", max_length=1024)
    title: str = Field(min_length=1, max_length=255)
    company: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    employment_type: str = Field(default="", max_length=80)
    description: str = Field(default="")
    extraction_source: str = Field(default="manual", max_length=64)
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    employment_type: str | None = Field(default=None, max_length=80)
    description: str | None = None
    application_url: str | None = Field(default=None, max_length=1024)


class JobResponse(BaseModel):
    id: UUID
    user_id: UUID
    normalized_url: str
    job_url: str
    application_url: str
    title: str
    company: str
    location: str
    employment_type: str
    description: str
    extraction_source: str
    extraction_confidence: float
    created_at: datetime

    model_config = {"from_attributes": True}


class JobAnalysisResponse(BaseModel):
    id: UUID
    user_id: UUID
    job_id: UUID
    required_skills_json: list[str]
    preferred_skills_json: list[str]
    responsibilities_json: list[str]
    requirements_json: list[dict[str, Any]]
    matches_json: list[dict[str, Any]]
    missing_json: list[dict[str, Any]]
    unverified_json: list[dict[str, Any]]
    keyword_coverage: float
    created_at: datetime

    model_config = {"from_attributes": True}
