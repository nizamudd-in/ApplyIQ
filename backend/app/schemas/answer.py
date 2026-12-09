from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.answer import AnswerStatus


class GenerateAnswerRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    job_id: UUID | None = None


class GeneratedAnswerAIOutput(BaseModel):
    answer: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    status: str = "READY_FOR_REVIEW"
    supporting_fact_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class ApplicationAnswerUpdate(BaseModel):
    answer: str | None = None
    status: AnswerStatus | None = None


class ApplicationAnswerResponse(BaseModel):
    id: UUID
    user_id: UUID
    job_id: UUID | None
    question: str
    answer: str
    source_type: str
    status: AnswerStatus
    confidence: float
    supporting_fact_ids: list[str]
    missing_information: list[str]
    requires_user_confirmation: bool = True
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
