from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

AITaskName = Literal[
    "extraction",
    "analysis",
    "resume",
    "answer",
    "mapping",
    "contact_research",
    "company_research",
    "email_personalization",
    "reply_classification",
    "followup_generation",
]


class AnalyzeJobRequest(BaseModel):
    job_id: UUID


class StructuredJobExtraction(BaseModel):
    title: str = ""
    company: str = ""
    location: str = ""
    employment_type: str = ""
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    relevant_keywords: list[str] = Field(default_factory=list)
    extraction_uncertainties: list[str] = Field(default_factory=list)


class AISettingUpdateRequest(BaseModel):
    task: AITaskName
    model: str = Field(min_length=1, max_length=160)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    max_tokens: int = Field(default=2000, ge=100, le=16000)


class AISettingResponse(BaseModel):
    task: str
    model: str
    temperature: float
    max_tokens: int
    is_custom: bool
    is_zero_cost_allowed: bool = False


class AIModelsResponse(BaseModel):
    openrouter_configured: bool
    zero_cost_mode: bool = True
    approved_free_models: list[str] = Field(default_factory=list)
    tasks: list[AISettingResponse]


class AIUsageLogResponse(BaseModel):
    id: UUID
    task: str
    model: str
    configured_model: str = ""
    actual_model: str = ""
    http_status: int | None = None
    provider_error_code: str = ""
    provider_error_message: str = ""
    request_id: str = ""
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    retry_count: int = 0
    fallback_used: bool = False
    error_category: str = ""
    estimated_cost: float
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
