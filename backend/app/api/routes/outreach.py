from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.outreach import (
    CampaignCreateRequest,
    CompanyCreateRequest,
    CompanyDiscoverRequest,
    CompanyResearchRequest,
    CompanyResearchResponse,
    CompanyResponse,
    ContactDiscoverRequest,
    DraftGenerateRequest,
    DraftUpdateRequest,
    EmailFindRequest,
    EmailVerificationResponse,
    EmailVerifyRequest,
    FollowupConfigRequest,
    GmailConnectRequest,
    GmailStatusResponse,
    JobFindContactsRequest,
    OutreachCampaignResponse,
    OutreachContactResponse,
    OutreachDashboardResponse,
    OutreachEmailDraftResponse,
    OutreachMessageQueueRequest,
    OutreachMessageResponse,
    OutreachReplyResponse,
    OutreachThreadResponse,
    ProfessionalEmailResponse,
    SuppressionCreateRequest,
)
from app.services.outreach.auto_outreach_service import AutoOutreachService
from app.services.outreach.campaign_and_reply_service import CampaignAndReplyService
from app.services.outreach.discovery_orchestrator import OutreachDiscoveryOrchestrator
from app.services.outreach.gmail_service import GmailOutreachService
from app.services.outreach.outreach_service import OutreachService
from app.services.outreach.research_and_draft_service import OutreachAIService

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.get("/dashboard", response_model=OutreachDashboardResponse)
def get_outreach_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachDashboardResponse:
    return OutreachService.get_dashboard(db, current_user.id)


@router.get("/companies", response_model=list[CompanyResponse])
def list_companies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CompanyResponse]:
    return [
        CompanyResponse.model_validate(c)
        for c in OutreachService.list_companies(db, current_user.id)
    ]


@router.post("/companies", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    return CompanyResponse.model_validate(
        OutreachService.create_or_get_company(db, current_user.id, payload)
    )


@router.post("/companies/discover")
async def discover_companies(
    payload: CompanyDiscoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    res = await OutreachDiscoveryOrchestrator.discover_companies(db, current_user.id, payload)
    return {
        "companies": [CompanyResponse.model_validate(c) for c in res["companies"]],
        "provider_reports": res["provider_reports"],
    }


@router.post("/jobs/{job_id}/find-contacts")
async def find_job_contacts(
    job_id: UUID,
    payload: JobFindContactsRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    req = payload or JobFindContactsRequest()
    res = await OutreachDiscoveryOrchestrator.find_contacts_for_job(
        db,
        current_user.id,
        job_id,
        domain=req.domain,
        roles=req.roles,
        limit=req.limit,
    )
    return {
        "contacts": [OutreachContactResponse.model_validate(c) for c in res["contacts"]],
        "resolved_domain": res.get("resolved_domain", ""),
        "providers_checked": res.get("providers_checked", []),
        "provider_errors": res["provider_errors"],
        "status_message": res.get("status_message", ""),
    }


@router.post("/contacts/discover")
async def discover_contacts(
    payload: ContactDiscoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    res = await OutreachDiscoveryOrchestrator.discover_contacts(db, current_user.id, payload)
    return {
        "contacts": [OutreachContactResponse.model_validate(c) for c in res["contacts"]],
        "resolved_domain": res.get("resolved_domain", ""),
        "providers_checked": res.get("providers_checked", []),
        "provider_errors": res["provider_errors"],
        "status_message": res.get("status_message", ""),
    }


@router.post("/emails/find")
async def find_emails(
    payload: EmailFindRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    res = await OutreachDiscoveryOrchestrator.find_emails(db, current_user.id, payload)
    return {
        "emails": [ProfessionalEmailResponse.model_validate(e) for e in res["emails"]],
        "provider_errors": res["provider_errors"],
    }


@router.post("/emails/verify", response_model=EmailVerificationResponse)
async def verify_email(
    payload: EmailVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailVerificationResponse:
    ver = await OutreachDiscoveryOrchestrator.verify_email(db, current_user.id, payload)
    return EmailVerificationResponse.model_validate(ver)


@router.get("/contacts", response_model=list[OutreachContactResponse])
def list_contacts(
    company_id: UUID | None = Query(default=None),
    job_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OutreachContactResponse]:
    return [
        OutreachContactResponse.model_validate(c)
        for c in OutreachService.list_contacts(
            db, current_user.id, company_id=company_id, job_id=job_id
        )
    ]


@router.get("/contacts/{contact_id}", response_model=OutreachContactResponse)
def get_contact(
    contact_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachContactResponse:
    return OutreachContactResponse.model_validate(
        OutreachService.get_contact(db, current_user.id, contact_id)
    )


@router.post("/research/company", response_model=CompanyResearchResponse)
async def research_company(
    payload: CompanyResearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CompanyResearchResponse:
    rec = await OutreachAIService.research_company(db, current_user.id, payload)
    return CompanyResearchResponse.model_validate(rec)


@router.post(
    "/drafts/generate",
    response_model=OutreachEmailDraftResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_draft(
    payload: DraftGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachEmailDraftResponse:
    draft = await OutreachAIService.generate_email_draft(db, current_user.id, payload)
    return OutreachEmailDraftResponse.model_validate(draft)


@router.get("/drafts", response_model=list[OutreachEmailDraftResponse])
def list_drafts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OutreachEmailDraftResponse]:
    return [
        OutreachEmailDraftResponse.model_validate(d)
        for d in OutreachService.list_drafts(db, current_user.id)
    ]


@router.patch("/drafts/{draft_id}", response_model=OutreachEmailDraftResponse)
def update_draft(
    draft_id: UUID,
    payload: DraftUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachEmailDraftResponse:
    return OutreachEmailDraftResponse.model_validate(
        OutreachService.update_draft(db, current_user.id, draft_id, payload)
    )


@router.post(
    "/campaigns", response_model=OutreachCampaignResponse, status_code=status.HTTP_201_CREATED
)
def create_campaign(
    payload: CampaignCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachCampaignResponse:
    return OutreachCampaignResponse.model_validate(
        OutreachService.create_campaign(db, current_user.id, payload)
    )


@router.get("/campaigns", response_model=list[OutreachCampaignResponse])
def list_campaigns(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OutreachCampaignResponse]:
    return [
        OutreachCampaignResponse.model_validate(c)
        for c in OutreachService.list_campaigns(db, current_user.id)
    ]


@router.post("/campaigns/{campaign_id}/approve", response_model=OutreachCampaignResponse)
def approve_campaign(
    campaign_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachCampaignResponse:
    return OutreachCampaignResponse.model_validate(
        OutreachService.approve_campaign(db, current_user.id, campaign_id)
    )


@router.post("/campaigns/{campaign_id}/pause", response_model=OutreachCampaignResponse)
def pause_campaign(
    campaign_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachCampaignResponse:
    return OutreachCampaignResponse.model_validate(
        OutreachService.pause_campaign(db, current_user.id, campaign_id)
    )


@router.post("/campaigns/{campaign_id}/resume", response_model=OutreachCampaignResponse)
def resume_campaign(
    campaign_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachCampaignResponse:
    return OutreachCampaignResponse.model_validate(
        OutreachService.resume_campaign(db, current_user.id, campaign_id)
    )


@router.get("/campaigns/{campaign_id}/preview")
def preview_campaign(
    campaign_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return CampaignAndReplyService.preview_campaign(db, current_user.id, campaign_id)


@router.post("/campaigns/{campaign_id}/schedule-followups")
def schedule_campaign_followups(
    campaign_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    tasks = CampaignAndReplyService.schedule_followups_for_campaign(
        db, current_user.id, campaign_id
    )
    return {"scheduled_count": len(tasks)}


@router.post("/followups/process")
async def process_due_followups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return await CampaignAndReplyService.process_due_followups(db, current_user.id)


@router.post("/followups/{campaign_id}/configure")
def configure_followups(
    campaign_id: UUID,
    payload: FollowupConfigRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    seq = OutreachService.configure_followups(db, current_user.id, campaign_id, payload)
    return {
        "campaign_id": str(seq.campaign_id),
        "delays_days": seq.delays_days_json,
        "stop_on_reply": seq.stop_on_reply,
        "stop_on_bounce": seq.stop_on_bounce,
        "stop_on_opt_out": seq.stop_on_opt_out,
    }


@router.post("/drafts/{draft_id}/gmail-draft", response_model=OutreachEmailDraftResponse)
async def create_gmail_draft(
    draft_id: UUID,
    recipient_email: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachEmailDraftResponse:
    draft = await GmailOutreachService.create_gmail_draft(
        db, current_user.id, draft_id, recipient_email=recipient_email
    )
    return OutreachEmailDraftResponse.model_validate(draft)


@router.post(
    "/drafts/{draft_id}/queue",
    response_model=OutreachMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_draft(
    draft_id: UUID,
    payload: OutreachMessageQueueRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachMessageResponse:
    req = payload or OutreachMessageQueueRequest()
    msg = GmailOutreachService.queue_approved_draft(
        db,
        current_user.id,
        draft_id,
        recipient_email=req.recipient_email,
        scheduled_for=req.scheduled_for,
    )
    return OutreachMessageResponse.model_validate(msg)


@router.post("/messages/{message_id}/send", response_model=OutreachMessageResponse)
async def send_message(
    message_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachMessageResponse:
    msg = await GmailOutreachService.send_message(db, current_user.id, message_id)
    return OutreachMessageResponse.model_validate(msg)


@router.get("/gmail/auth-url")
def gmail_auth_url(
    include_reply_scope: bool = Query(default=False),
    include_compose_scope: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
) -> dict:
    return {
        "auth_url": GmailOutreachService.build_auth_url(
            current_user.id,
            include_reply_scope=include_reply_scope,
            include_compose_scope=include_compose_scope,
        )
    }


@router.post("/gmail/connect", response_model=GmailStatusResponse)
async def gmail_connect(
    payload: GmailConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    await GmailOutreachService.connect_with_code(
        db,
        current_user.id,
        code=payload.code,
        include_reply_scope=payload.include_reply_scope,
    )
    return OutreachService.get_gmail_status(db, current_user.id)


@router.get("/gmail/status", response_model=GmailStatusResponse)
def gmail_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    return OutreachService.get_gmail_status(db, current_user.id)


@router.post("/gmail/disconnect", response_model=GmailStatusResponse)
def gmail_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    return OutreachService.disconnect_gmail(db, current_user.id)


@router.get("/inbox", response_model=list[OutreachThreadResponse])
def list_inbox(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OutreachThreadResponse]:
    return [
        OutreachThreadResponse.model_validate(t)
        for t in OutreachService.list_inbox_threads(db, current_user.id)
    ]


@router.post("/inbox/sync")
async def sync_inbox(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    res = await CampaignAndReplyService.sync_inbox_replies(db, current_user.id)
    return {"new_replies": [OutreachReplyResponse.model_validate(r) for r in res["new_replies"]]}


@router.post("/replies/{reply_id}/classify", response_model=OutreachReplyResponse)
async def classify_reply(
    reply_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutreachReplyResponse:
    reply = await CampaignAndReplyService.classify_reply(db, current_user.id, reply_id)
    return OutreachReplyResponse.model_validate(reply)


@router.get("/auto-settings")
def get_auto_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return AutoOutreachService.get_user_auto_settings(db, current_user.id)


@router.put("/auto-settings")
def update_auto_settings(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return AutoOutreachService.update_user_auto_settings(
        db,
        current_user.id,
        auto_outreach_on_apply=payload.get("auto_outreach_on_apply"),
        auto_send_on_apply=payload.get("auto_send_on_apply"),
        daily_limit=payload.get("daily_limit"),
    )


@router.get("/analytics")
def get_outreach_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return CampaignAndReplyService.get_analytics(db, current_user.id)


@router.post("/suppressions", status_code=status.HTTP_201_CREATED)
def add_suppression(
    payload: SuppressionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rec = OutreachService.add_suppression(db, current_user.id, payload)
    return {"id": str(rec.id), "email": rec.email, "reason": rec.reason}
