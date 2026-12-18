from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.automation import ContextSource, PreparationMode, PreparationStatus


class ApplicationFieldMetadata(BaseModel):
    field_id: str = Field(min_length=1, max_length=255)
    tag: str = Field(default="input", max_length=32)
    type: str = Field(default="text", max_length=32)
    control_type: str = Field(default="", max_length=64)
    label: str = Field(default="", max_length=500)
    label_evidence: str = Field(default="", max_length=64)
    name: str = Field(default="", max_length=255)
    id: str = Field(default="", max_length=255)
    placeholder: str = Field(default="", max_length=500)
    autocomplete: str = Field(default="", max_length=128)
    section_heading: str = Field(default="", max_length=255)
    section_kind: str | None = None
    section_index: int | None = None
    nearby_text: str = Field(default="", max_length=500)
    required: bool = False
    is_visible: bool = True
    is_enabled: bool = True
    has_existing_value: bool = False
    group_id: str | None = None
    group_role: str | None = None
    options: list[str] = Field(default_factory=list)
    is_file_input: bool = False


class ExtractedPageContentPayload(BaseModel):
    job_title: str = Field(default="", max_length=255)
    company_name: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    employment_type: str = Field(default="", max_length=80)
    work_mode: str = Field(default="", max_length=80)
    salary: str = Field(default="", max_length=120)
    experience_requirements: str = Field(default="", max_length=255)
    application_url: str = Field(default="", max_length=1024)
    job_description: str = Field(default="")
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    extraction_source: str = Field(default="extension_dom", max_length=64)
    extraction_strategy: str = Field(default="", max_length=128)
    extraction_confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    completeness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    source_reliability: float = Field(default=0.0, ge=0.0, le=1.0)
    jd_status: str = Field(default="", max_length=32)
    extraction_timestamp: str = Field(default="", max_length=64)
    original_source_url: str = Field(default="", max_length=1024)
    field_evidence: dict[str, str] = Field(default_factory=dict)


class PrepareApplicationRequest(BaseModel):
    page_url: str = Field(min_length=1, max_length=1024)
    page_title: str = Field(default="", max_length=255)
    context_id: UUID | None = None
    tab_key: str = Field(default="", max_length=128)
    extracted_page_content: ExtractedPageContentPayload
    application_fields: list[ApplicationFieldMetadata] = Field(default_factory=list)
    user_preferences: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(default="", max_length=128)


class ApplicationContextCreateRequest(BaseModel):
    source_url: str = Field(min_length=1, max_length=1024)
    application_url: str = Field(default="", max_length=1024)
    tab_key: str = Field(default="", max_length=128)
    job_title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    employment_type: str = Field(default="", max_length=80)
    job_description: str = Field(default="")
    extraction_source: str = Field(default="extension_dom", max_length=64)
    extraction_confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    ttl_hours: int = Field(default=24, ge=1, le=168)


class AssociateContextRequest(BaseModel):
    application_url: str = Field(min_length=1, max_length=1024)
    tab_key: str = Field(default="", max_length=128)


class ApplicationContextResponse(BaseModel):
    id: UUID
    user_id: UUID
    job_id: UUID | None
    tab_key: str
    source_url: str
    application_url: str
    job_title: str
    company: str
    has_jd: bool
    context_source: ContextSource
    preparation_mode: PreparationMode
    context_confidence: float
    expired: bool = False
    ambiguous: bool = False
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class MapFieldsRequest(BaseModel):
    job_id: UUID | None = None
    fields: list[ApplicationFieldMetadata]


class FieldMappingItem(BaseModel):
    field_id: str
    control_type: str = ""
    label: str = ""
    label_evidence: str = ""
    placeholder: str = ""
    name: str = ""
    dom_id: str = ""
    section_heading: str = ""
    nearby_text: str = ""
    semantic_field: str = "UNMAPPED"
    normalized_key: str = "UNMAPPED"
    candidate_field: str
    proposed_value: str
    confidence: float
    confidence_label: Literal["High", "Medium", "Low"] = "Low"
    mapping_source: str
    provenance: Literal["VERIFIED", "INFERRED", "POLICY_BLOCKED", "UNMAPPED"] = "UNMAPPED"
    reason: str
    status: str  # READY | NEEDS_USER_INPUT | USER_ACTION_REQUIRED | UNMAPPED
    mapping_status: Literal["MAPPED", "NEEDS_REVIEW", "UNMAPPED", "UNSUPPORTED"] = "UNMAPPED"
    is_verified: bool = False
    source_fact_ids: list[str] = Field(default_factory=list)
    requires_user_confirmation: bool = True
    answer_id: str | None = None


class PreparationResponse(BaseModel):
    preparation_id: UUID
    status: PreparationStatus
    context_source: ContextSource = ContextSource.PROFILE_ONLY
    preparation_mode: PreparationMode = PreparationMode.PROFILE_ONLY
    has_jd: bool = False
    context_confidence: float = 0.0
    jd_status: Literal["EXTRACTED", "PARTIAL", "RECOVERED", "NOT_FOUND", "LOW_CONFIDENCE"] = (
        "NOT_FOUND"
    )
    jd_quality: dict[str, Any] = Field(default_factory=dict)
    analysis_status: Literal["PENDING", "COMPLETED", "SKIPPED_NO_JD", "FAILED"] = "PENDING"
    prep_status: Literal["READY_TO_PREPARE", "PROFILE_ONLY", "REVIEW_REQUIRED", "PREPARED"] = (
        "READY_TO_PREPARE"
    )
    form_status: Literal["NOT_DETECTED", "DETECTED", "MAPPING_REQUIRED", "READY_TO_AUTOFILL"] = (
        "NOT_DETECTED"
    )
    progress_json: dict[str, Any]
    job: dict[str, Any] | None = None
    analysis: dict[str, Any] | None = None
    tailored_resume: dict[str, Any] | None = None
    cover_letter: dict[str, Any] | None = None
    answers: list[dict[str, Any]] = Field(default_factory=list)
    field_mappings: list[dict[str, Any]] = Field(default_factory=list)
    missing_information: list[dict[str, Any]] = Field(default_factory=list)
    error_code: str = ""
    error_message: str = ""
    created_at: datetime
    updated_at: datetime


class AutofillResultRequest(BaseModel):
    filled: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)
    needs_user_input: list[str] = Field(default_factory=list)
    resume_attachment: str = "USER_ACTION_REQUIRED"
    submission_performed: bool = False
