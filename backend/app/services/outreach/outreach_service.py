from datetime import UTC, datetime
from urllib.parse import urlparse
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.outreach import (
    CampaignContact,
    CampaignStatus,
    Company,
    EmailDiscoveryStatus,
    FollowupSequence,
    GmailIntegration,
    OutreachActivity,
    OutreachCampaign,
    OutreachContact,
    OutreachEmailDraft,
    OutreachMessage,
    OutreachReply,
    OutreachThread,
    ProfessionalEmail,
    SuppressionRecord,
)
from app.schemas.outreach import (
    CampaignCreateRequest,
    CompanyCreateRequest,
    DraftUpdateRequest,
    FollowupConfigRequest,
    GmailStatusResponse,
    OutreachDashboardResponse,
    SuppressionCreateRequest,
)


def normalize_domain(raw: str) -> str:
    val = (raw or "").strip().lower()
    if not val:
        return ""
    if "://" in val:
        val = urlparse(val).netloc or val
    val = val.split("/")[0].split(":")[0]
    if val.startswith("www."):
        val = val[4:]
    return val


class OutreachService:
    @staticmethod
    def get_dashboard(db: Session, user_id: UUID) -> OutreachDashboardResponse:
        companies_count = (
            db.scalar(select(func.count()).select_from(Company).where(Company.user_id == user_id))
            or 0
        )
        contacts_count = (
            db.scalar(
                select(func.count())
                .select_from(OutreachContact)
                .where(OutreachContact.user_id == user_id)
            )
            or 0
        )
        verified_emails_count = (
            db.scalar(
                select(func.count())
                .select_from(ProfessionalEmail)
                .where(
                    ProfessionalEmail.user_id == user_id,
                    ProfessionalEmail.status == EmailDiscoveryStatus.VERIFIED,
                )
            )
            or 0
        )
        drafts_count = (
            db.scalar(
                select(func.count())
                .select_from(OutreachEmailDraft)
                .where(OutreachEmailDraft.user_id == user_id)
            )
            or 0
        )
        campaigns_count = (
            db.scalar(
                select(func.count())
                .select_from(OutreachCampaign)
                .where(OutreachCampaign.user_id == user_id)
            )
            or 0
        )
        sent_messages_count = (
            db.scalar(
                select(func.count())
                .select_from(OutreachMessage)
                .where(OutreachMessage.user_id == user_id, OutreachMessage.sent_at.is_not(None))
            )
            or 0
        )
        replies_count = (
            db.scalar(
                select(func.count())
                .select_from(OutreachReply)
                .where(OutreachReply.user_id == user_id)
            )
            or 0
        )
        gmail = db.scalar(
            select(GmailIntegration).where(
                GmailIntegration.user_id == user_id, GmailIntegration.is_active.is_(True)
            )
        )
        return OutreachDashboardResponse(
            companies_count=int(companies_count),
            contacts_count=int(contacts_count),
            verified_emails_count=int(verified_emails_count),
            drafts_count=int(drafts_count),
            campaigns_count=int(campaigns_count),
            sent_messages_count=int(sent_messages_count),
            replies_count=int(replies_count),
            gmail_connected=gmail is not None,
        )

    @staticmethod
    def list_companies(db: Session, user_id: UUID) -> list[Company]:
        return list(
            db.scalars(
                select(Company)
                .where(Company.user_id == user_id)
                .order_by(Company.updated_at.desc())
            )
        )

    @staticmethod
    def create_or_get_company(
        db: Session, user_id: UUID, payload: CompanyCreateRequest, source: str = "manual"
    ) -> Company:
        domain = normalize_domain(payload.normalized_domain or payload.website_url)
        if domain:
            existing = db.scalar(
                select(Company).where(
                    Company.user_id == user_id, Company.normalized_domain == domain
                )
            )
            if existing is not None:
                return existing

        company = Company(
            user_id=user_id,
            name=payload.name.strip(),
            normalized_domain=domain,
            website_url=payload.website_url.strip(),
            careers_url=payload.careers_url.strip(),
            industry=payload.industry.strip(),
            location=payload.location.strip(),
            description=payload.description.strip(),
            source=source,
        )
        db.add(company)
        db.commit()
        db.refresh(company)
        return company

    @staticmethod
    def list_contacts(
        db: Session,
        user_id: UUID,
        company_id: UUID | None = None,
        job_id: UUID | None = None,
    ) -> list[OutreachContact]:
        stmt = select(OutreachContact).where(OutreachContact.user_id == user_id)
        if company_id is not None:
            stmt = stmt.where(OutreachContact.company_id == company_id)
        if job_id is not None:
            stmt = stmt.where(OutreachContact.job_id == job_id)
        return list(
            db.scalars(
                stmt.order_by(
                    OutreachContact.role_priority_tier.asc(),
                    OutreachContact.confidence_score.desc(),
                )
            )
        )

    @staticmethod
    def get_contact(db: Session, user_id: UUID, contact_id: UUID) -> OutreachContact:
        contact = db.scalar(
            select(OutreachContact).where(
                OutreachContact.id == contact_id, OutreachContact.user_id == user_id
            )
        )
        if contact is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
        return contact

    @staticmethod
    def list_drafts(db: Session, user_id: UUID) -> list[OutreachEmailDraft]:
        return list(
            db.scalars(
                select(OutreachEmailDraft)
                .where(OutreachEmailDraft.user_id == user_id)
                .order_by(OutreachEmailDraft.updated_at.desc())
            )
        )

    @staticmethod
    def update_draft(
        db: Session, user_id: UUID, draft_id: UUID, payload: DraftUpdateRequest
    ) -> OutreachEmailDraft:
        draft = db.scalar(
            select(OutreachEmailDraft).where(
                OutreachEmailDraft.id == draft_id, OutreachEmailDraft.user_id == user_id
            )
        )
        if draft is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")
        if payload.subject is not None:
            draft.subject = payload.subject
        if payload.body is not None:
            draft.body = payload.body
        if payload.approved is not None:
            draft.approved = payload.approved
            draft.approved_at = datetime.now(UTC) if payload.approved else None
        db.commit()
        db.refresh(draft)
        return draft

    @staticmethod
    def list_campaigns(db: Session, user_id: UUID) -> list[OutreachCampaign]:
        return list(
            db.scalars(
                select(OutreachCampaign)
                .where(OutreachCampaign.user_id == user_id)
                .order_by(OutreachCampaign.updated_at.desc())
            )
        )

    @staticmethod
    def create_campaign(
        db: Session, user_id: UUID, payload: CampaignCreateRequest
    ) -> OutreachCampaign:
        campaign = OutreachCampaign(
            user_id=user_id,
            name=payload.name.strip(),
            target_role=payload.target_role.strip(),
            target_location=payload.target_location.strip(),
            status=CampaignStatus.DRAFT,
            approval_mode="HUMAN_APPROVAL",
            daily_limit=payload.daily_limit,
            send_window_start=payload.send_window_start,
            send_window_end=payload.send_window_end,
            followup_config_json={"delays_days": payload.followup_delays_days},
        )
        db.add(campaign)
        db.flush()

        for cid in payload.contact_ids:
            contact = db.scalar(
                select(OutreachContact).where(
                    OutreachContact.id == cid, OutreachContact.user_id == user_id
                )
            )
            if contact is not None:
                db.add(
                    CampaignContact(
                        user_id=user_id,
                        campaign_id=campaign.id,
                        contact_id=contact.id,
                        job_id=contact.job_id,
                    )
                )

        db.add(
            FollowupSequence(
                user_id=user_id,
                campaign_id=campaign.id,
                delays_days_json=payload.followup_delays_days,
            )
        )
        db.add(
            OutreachActivity(
                user_id=user_id,
                campaign_id=campaign.id,
                activity_type="CAMPAIGN_CREATED",
                summary=f"Created outreach campaign '{campaign.name}'.",
            )
        )
        db.commit()
        db.refresh(campaign)
        return campaign

    @staticmethod
    def _get_campaign(db: Session, user_id: UUID, campaign_id: UUID) -> OutreachCampaign:
        camp = db.scalar(
            select(OutreachCampaign).where(
                OutreachCampaign.id == campaign_id, OutreachCampaign.user_id == user_id
            )
        )
        if camp is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
        return camp

    @staticmethod
    def approve_campaign(db: Session, user_id: UUID, campaign_id: UUID) -> OutreachCampaign:
        camp = OutreachService._get_campaign(db, user_id, campaign_id)
        camp.status = CampaignStatus.ACTIVE
        camp.is_globally_paused = False
        db.commit()
        db.refresh(camp)
        return camp

    @staticmethod
    def pause_campaign(db: Session, user_id: UUID, campaign_id: UUID) -> OutreachCampaign:
        camp = OutreachService._get_campaign(db, user_id, campaign_id)
        camp.status = CampaignStatus.PAUSED
        camp.is_globally_paused = True
        db.commit()
        db.refresh(camp)
        return camp

    @staticmethod
    def resume_campaign(db: Session, user_id: UUID, campaign_id: UUID) -> OutreachCampaign:
        camp = OutreachService._get_campaign(db, user_id, campaign_id)
        camp.status = CampaignStatus.ACTIVE
        camp.is_globally_paused = False
        db.commit()
        db.refresh(camp)
        return camp

    @staticmethod
    def configure_followups(
        db: Session, user_id: UUID, campaign_id: UUID, payload: FollowupConfigRequest
    ) -> FollowupSequence:
        camp = OutreachService._get_campaign(db, user_id, campaign_id)
        seq = db.scalar(
            select(FollowupSequence).where(
                FollowupSequence.campaign_id == camp.id, FollowupSequence.user_id == user_id
            )
        )
        if seq is None:
            seq = FollowupSequence(user_id=user_id, campaign_id=camp.id)
            db.add(seq)
        seq.delays_days_json = payload.delays_days
        seq.stop_on_reply = payload.stop_on_reply
        seq.stop_on_bounce = payload.stop_on_bounce
        seq.stop_on_opt_out = payload.stop_on_opt_out
        camp.followup_config_json = {"delays_days": payload.delays_days}
        db.commit()
        db.refresh(seq)
        return seq

    @staticmethod
    def get_gmail_status(db: Session, user_id: UUID) -> GmailStatusResponse:
        settings = get_settings()
        oauth_configured = bool(
            settings.google_oauth_client_id.strip() and settings.google_oauth_client_secret.strip()
        )
        row = db.scalar(
            select(GmailIntegration).where(
                GmailIntegration.user_id == user_id, GmailIntegration.is_active.is_(True)
            )
        )
        if row is None:
            return GmailStatusResponse(connected=False, oauth_configured=oauth_configured)
        return GmailStatusResponse(
            connected=True,
            google_email=row.google_email,
            scopes=list(row.scopes_json or []),
            oauth_configured=oauth_configured,
        )

    @staticmethod
    def disconnect_gmail(db: Session, user_id: UUID) -> GmailStatusResponse:
        row = db.scalar(select(GmailIntegration).where(GmailIntegration.user_id == user_id))
        if row is not None:
            row.is_active = False
            row.encrypted_access_token = ""
            row.encrypted_refresh_token = ""
            db.commit()
        return OutreachService.get_gmail_status(db, user_id)

    @staticmethod
    def list_inbox_threads(db: Session, user_id: UUID) -> list[OutreachThread]:
        return list(
            db.scalars(
                select(OutreachThread)
                .where(OutreachThread.user_id == user_id)
                .order_by(OutreachThread.last_message_at.desc())
            )
        )

    @staticmethod
    def add_suppression(
        db: Session, user_id: UUID, payload: SuppressionCreateRequest
    ) -> SuppressionRecord:
        email_norm = payload.email.strip().lower()
        existing = db.scalar(
            select(SuppressionRecord).where(
                SuppressionRecord.user_id == user_id, SuppressionRecord.email == email_norm
            )
        )
        if existing is not None:
            return existing
        rec = SuppressionRecord(user_id=user_id, email=email_norm, reason=payload.reason.strip())
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    @staticmethod
    def is_suppressed(db: Session, user_id: UUID, email: str) -> bool:
        email_norm = email.strip().lower()
        return (
            db.scalar(
                select(SuppressionRecord.id).where(
                    SuppressionRecord.user_id == user_id, SuppressionRecord.email == email_norm
                )
            )
            is not None
        )
