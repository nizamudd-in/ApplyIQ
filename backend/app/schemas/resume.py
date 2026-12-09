from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.models.user import SourceType, VerificationStatus


class MasterResumeResponse(BaseModel):
    id: UUID
    user_id: UUID
    original_filename: str
    mime_type: str
    file_size: int
    has_parsed_text: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class MasterResumeDetailResponse(MasterResumeResponse):
    parsed_text: str


class ExtractResumeRequest(BaseModel):
    resume_id: UUID


class ExtractedSuggestionResponse(BaseModel):
    fact_id: UUID
    category: str
    value_json: dict[str, Any]
    source_type: SourceType
    source_reference: str
    verification_status: VerificationStatus


class ExtractResumeResponse(BaseModel):
    resume_id: UUID
    parsed_text_length: int
    suggestions: list[ExtractedSuggestionResponse]
