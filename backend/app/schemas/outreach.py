from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.outreach import (
    CampaignContactState,
    CampaignStatus,
    EmailDiscoveryStatus,
    EmailOrigin,
    ReplyClassification,
)


class CompanyDiscoverRequest(BaseModel):
    role: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=200)
    limit: int = Field(default=15, ge=1, le=50)


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    normalized_domain: str = Field(default="", max_length=255)
    website_url: str = Field(default="", max_length=1024)
    careers_url: str = Field(default="", max_length=1024)
    industry: str = Field(default="", max_length=160)
    location: str = Field(default="", max_length=255)
    description: str = Field(default="")


class CompanyResponse(BaseModel):
    id: UUID
    name: str
    normalized_domain: str
    website_url: str
    careers_url: str
    industry: str
    location: str
    description: str
    source: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ContactDiscoverRequest(BaseModel):
    company_id: UUID | None = None
    company_name: str = Field(default="", max_length=255)
    domain: str = Field(default="", max_length=255)
    job_id: UUID | None = None
    roles: list[str] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=50)


class JobFindContactsRequest(BaseModel):
    domain: str = Field(default="", max_length=255)
    roles: list[str] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=50)


class OutreachContactResponse(BaseModel):
    id: UUID
    company_id: UUID | None
    job_id: UUID | None
    full_name: str
    designation: str
    company_name: str
    department: str
    role_priority_tier: int
    linkedin_url: str
    is_current_employee: bool
    confidence_score: float
    verification_status: EmailDiscoveryStatus
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EmailFindRequest(BaseModel):
    contact_id: UUID | None = None
    company_id: UUID | None = None
    full_name: str = Field(default="", max_length=255)
    domain: str = Field(default="", max_length=255)
    company_name: str = Field(default="", max_length=255)


class ProfessionalEmailResponse(BaseModel):
    id: UUID
    contact_id: UUID | None
    company_id: UUID | None
    email: str
    origin: EmailOrigin
    status: EmailDiscoveryStatus
    confidence_score: float
    provider: str
    source_url: str
    created_at: datetime

    model_config = {"from_attributes": True}


class EmailVerifyRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    professional_email_id: UUID | None = None


class EmailVerificationResponse(BaseModel):
    id: UUID
    professional_email_id: UUID | None
    email: str
    provider: str
    result: EmailDiscoveryStatus
    confidence_score: float
    provider_metadata_json: dict[str, Any]
    verified_at: datetime

    model_config = {"from_attributes": True}


class CompanyResearchRequest(BaseModel):
    company_id: UUID
    force_refresh: bool = False


class CompanyResearchResponse(BaseModel):
    id: UUID
    company_id: UUID
    industry: str
    summary: str
    products_json: list[str]
    technologies_json: list[str]
    open_roles_json: list[str]
    announcements_json: list[str]
    source_urls_json: list[str]
    prompt_version: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DraftGenerateRequest(BaseModel):
    contact_id: UUID
    job_id: UUID | None = None
    campaign_id: UUID | None = None
    purpose: str = Field(default="hiring_manager_outreach", max_length=80)
    tone: str = Field(default="professional", max_length=40)
    featured_fact_ids: list[UUID] = Field(default_factory=list)
    featured_project_ids: list[UUID] = Field(default_factory=list)
    tailored_resume_id: UUID | None = None


class DraftUpdateRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=500)
    body: str | None = None
    approved: bool | None = None


class OutreachEmailDraftResponse(BaseModel):
    id: UUID
    campaign_id: UUID | None
    contact_id: UUID | None
    job_id: UUID | None
    purpose: str
    tone: str
    subject: str
    body: str
    alternatives_json: list[dict[str, Any]]
    personalization_explanation: str
    used_fact_ids_json: list[str]
    source_urls_json: list[str]
    gmail_draft_id: str
    approved: bool
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CampaignCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    target_role: str = Field(default="", max_length=255)
    target_location: str = Field(default="", max_length=255)
    contact_ids: list[UUID] = Field(default_factory=list)
    daily_limit: int = Field(default=20, ge=1, le=100)
    send_window_start: str = Field(default="09:00", max_length=16)
    send_window_end: str = Field(default="18:00", max_length=16)
    followup_delays_days: list[int] = Field(default_factory=lambda: [4, 9, 15])


class OutreachCampaignResponse(BaseModel):
    id: UUID
    name: str
    target_role: str
    target_location: str
    status: CampaignStatus
    approval_mode: str
    daily_limit: int
    send_window_start: str
    send_window_end: str
    followup_config_json: dict[str, Any]
    is_globally_paused: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CampaignContactResponse(BaseModel):
    id: UUID
    campaign_id: UUID
    contact_id: UUID
    job_id: UUID | None
    state: CampaignContactState
    created_at: datetime

    model_config = {"from_attributes": True}


class FollowupConfigRequest(BaseModel):
    delays_days: list[int] = Field(default_factory=lambda: [4, 9, 15], min_length=1, max_length=6)
    stop_on_reply: bool = True
    stop_on_bounce: bool = True
    stop_on_opt_out: bool = True


class GmailStatusResponse(BaseModel):
    connected: bool
    google_email: str = ""
    scopes: list[str] = Field(default_factory=list)
    oauth_configured: bool = False


class GmailConnectRequest(BaseModel):
    code: str = Field(default="", max_length=2048)
    include_reply_scope: bool = False


class OutreachMessageQueueRequest(BaseModel):
    recipient_email: str = Field(default="", max_length=320)
    scheduled_for: datetime | None = None


class OutreachMessageResponse(BaseModel):
    id: UUID
    thread_id: UUID | None
    campaign_id: UUID | None
    contact_id: UUID | None
    draft_id: UUID | None
    recipient_email: str
    purpose: str
    subject: str
    status: str
    gmail_message_id: str
    gmail_thread_id: str
    scheduled_for: datetime | None
    sent_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class OutreachThreadResponse(BaseModel):
    id: UUID
    campaign_id: UUID | None
    contact_id: UUID | None
    job_id: UUID | None
    gmail_thread_id: str
    subject: str
    is_closed: bool
    last_message_at: datetime

    model_config = {"from_attributes": True}


class OutreachReplyResponse(BaseModel):
    id: UUID
    thread_id: UUID | None
    contact_id: UUID | None
    sender_email: str
    subject: str
    snippet: str
    classification: ReplyClassification
    suggested_reply: str
    received_at: datetime

    model_config = {"from_attributes": True}


class SuppressionCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    reason: str = Field(default="OPT_OUT", max_length=160)


class OutreachDashboardResponse(BaseModel):
    companies_count: int
    contacts_count: int
    verified_emails_count: int
    drafts_count: int
    campaigns_count: int
    sent_messages_count: int
    replies_count: int
    gmail_connected: bool
