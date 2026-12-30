import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.job import Job
from app.models.outreach import (
    EmailDiscoveryStatus,
    GmailIntegration,
    OutreachActivity,
    OutreachContact,
    OutreachMessage,
    ProfessionalEmail,
)
from app.models.profile import CandidateProfile
from app.schemas.outreach import DraftGenerateRequest, EmailFindRequest, EmailVerifyRequest
from app.services.outreach.discovery_orchestrator import OutreachDiscoveryOrchestrator
from app.services.outreach.gmail_service import GmailOutreachService
from app.services.outreach.outreach_service import OutreachService
from app.services.outreach.research_and_draft_service import OutreachAIService

logger = logging.getLogger(__name__)


class AutoOutreachService:
    @staticmethod
    def get_user_auto_settings(db: Session, user_id: UUID) -> dict[str, Any]:
        cfg = get_settings()
        profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user_id))
        prefs = ((profile.preferences_json or {}).get("outreach") or {}) if profile else {}
        return {
            "auto_outreach_on_apply": bool(
                prefs.get("auto_outreach_on_apply", cfg.auto_outreach_on_apply)
            ),
            "auto_send_on_apply": bool(
                prefs.get("auto_send_on_apply", cfg.auto_outreach_send_enabled)
            ),
            "daily_limit": int(prefs.get("daily_limit", cfg.auto_outreach_daily_limit)),
        }

    @staticmethod
    def update_user_auto_settings(
        db: Session,
        user_id: UUID,
        *,
        auto_outreach_on_apply: bool | None = None,
        auto_send_on_apply: bool | None = None,
        daily_limit: int | None = None,
    ) -> dict[str, Any]:
        profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user_id))
        if profile is None:
            profile = CandidateProfile(user_id=user_id, preferences_json={})
            db.add(profile)
            db.flush()

        prefs = dict(profile.preferences_json or {})
        outreach_prefs = dict(prefs.get("outreach") or {})
        if auto_outreach_on_apply is not None:
            outreach_prefs["auto_outreach_on_apply"] = bool(auto_outreach_on_apply)
        if auto_send_on_apply is not None:
            outreach_prefs["auto_send_on_apply"] = bool(auto_send_on_apply)
        if daily_limit is not None:
            outreach_prefs["daily_limit"] = max(1, min(50, int(daily_limit)))
        prefs["outreach"] = outreach_prefs
        profile.preferences_json = prefs
        db.commit()
        return AutoOutreachService.get_user_auto_settings(db, user_id)

    @staticmethod
    def _log(
        db: Session,
        *,
        user_id: UUID,
        job_id: UUID,
        activity_type: str,
        summary: str,
        contact_id: UUID | None = None,
    ) -> None:
        db.add(
            OutreachActivity(
                user_id=user_id,
                job_id=job_id,
                contact_id=contact_id,
                activity_type=activity_type,
                summary=summary[:500],
            )
        )
        db.commit()

    @staticmethod
    async def run_for_applied_job(
        db: Session,
        *,
        user_id: UUID,
        job_id: UUID,
    ) -> dict[str, Any]:
        settings_map = AutoOutreachService.get_user_auto_settings(db, user_id)
        if not settings_map["auto_outreach_on_apply"]:
            return {"status": "disabled"}

        job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
        if job is None:
            return {"status": "job_not_found"}

        # 1. Discover hiring contacts for this job
        fc = await OutreachDiscoveryOrchestrator.find_contacts_for_job(
            db, user_id, job.id, limit=5
        )
        contacts: list[OutreachContact] = fc.get("contacts") or []
        if not contacts:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary=fc.get("status_message")
                or f"No hiring contacts found for {job.company or job.title}.",
            )
            return {"status": "no_contacts"}

        # Pick highest-priority contact
        contact = sorted(
            contacts, key=lambda c: (c.role_priority_tier, -c.confidence_score)
        )[0]

        # 2. Ensure professional email is found
        prof_email = db.scalar(
            select(ProfessionalEmail)
            .where(
                ProfessionalEmail.user_id == user_id,
                ProfessionalEmail.contact_id == contact.id,
            )
            .order_by(ProfessionalEmail.confidence_score.desc())
        )
        if prof_email is None and fc.get("resolved_domain"):
            ef = await OutreachDiscoveryOrchestrator.find_emails(
                db,
                user_id,
                EmailFindRequest(
                    contact_id=contact.id,
                    domain=str(fc["resolved_domain"]),
                    company_name=job.company,
                ),
            )
            found_emails = ef.get("emails") or []
            if found_emails:
                prof_email = found_emails[0]

        if prof_email is None:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary=f"Found contact {contact.full_name} but no professional email yet.",
            )
            return {"status": "no_email", "contact_id": str(contact.id)}

        # 3. Verify email if not yet verified
        if prof_email.status not in (
            EmailDiscoveryStatus.VERIFIED,
            EmailDiscoveryStatus.INVALID,
        ):
            ver = await OutreachDiscoveryOrchestrator.verify_email(
                db,
                user_id,
                EmailVerifyRequest(email=prof_email.email, professional_email_id=prof_email.id),
            )
            prof_email.status = ver.result

        # 4. Suppression & validity checks
        if OutreachService.is_suppressed(db, user_id, prof_email.email):
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary=f"Skipped suppressed email {prof_email.email}.",
            )
            return {"status": "suppressed"}

        if prof_email.status == EmailDiscoveryStatus.INVALID:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary=f"Skipped invalid email {prof_email.email}.",
            )
            return {"status": "invalid_email"}

        # 5. Generate grounded email draft (always created unapproved first)
        draft = await OutreachAIService.generate_email_draft(
            db,
            user_id,
            DraftGenerateRequest(
                contact_id=contact.id,
                job_id=job.id,
                purpose="hiring_manager_outreach",
                tone="professional",
            ),
        )
        AutoOutreachService._log(
            db,
            user_id=user_id,
            job_id=job.id,
            contact_id=contact.id,
            activity_type="AUTO_OUTREACH_DRAFT_CREATED",
            summary=f"Auto-drafted email for {contact.full_name} ({prof_email.email}).",
        )

        # 6. Auto-send ONLY if explicitly enabled by user, Gmail connected, daily limit OK, and email verified
        if not settings_map["auto_send_on_apply"]:
            return {"status": "draft_created", "draft_id": str(draft.id)}

        gmail = db.scalar(
            select(GmailIntegration).where(
                GmailIntegration.user_id == user_id, GmailIntegration.is_active.is_(True)
            )
        )
        if gmail is None:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary="Draft saved — connect Gmail to enable automatic sending.",
            )
            return {"status": "draft_created_no_gmail", "draft_id": str(draft.id)}

        if prof_email.status != EmailDiscoveryStatus.VERIFIED:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary=f"Draft saved — auto-send requires VERIFIED email (got {prof_email.status.value}).",
            )
            return {"status": "draft_created_unverified", "draft_id": str(draft.id)}

        day_ago = datetime.now(UTC) - timedelta(days=1)
        sent_today = (
            db.scalar(
                select(func.count())
                .select_from(OutreachMessage)
                .where(
                    OutreachMessage.user_id == user_id,
                    OutreachMessage.sent_at.is_not(None),
                    OutreachMessage.sent_at >= day_ago,
                )
            )
            or 0
        )
        if sent_today >= settings_map["daily_limit"]:
            AutoOutreachService._log(
                db,
                user_id=user_id,
                job_id=job.id,
                contact_id=contact.id,
                activity_type="AUTO_OUTREACH_SKIPPED",
                summary="Draft saved — daily auto-send limit reached.",
            )
            return {"status": "daily_limit_reached", "draft_id": str(draft.id)}

        # Explicitly mark draft approved under user's enabled auto-send setting & send idempotently
        draft.approved = True
        draft.approved_at = datetime.now(UTC)
        db.commit()

        msg = GmailOutreachService.queue_approved_draft(
            db, user_id, draft.id, recipient_email=prof_email.email
        )
        sent = await GmailOutreachService.send_message(db, user_id, msg.id)
        return {"status": "sent", "draft_id": str(draft.id), "message_id": str(sent.id)}

    @staticmethod
    def run_for_applied_job_bg(user_id: UUID, job_id: UUID) -> None:
        """BackgroundTasks entry point with its own DB session."""
        db = SessionLocal()
        try:
            asyncio.run(
                AutoOutreachService.run_for_applied_job(db, user_id=user_id, job_id=job_id)
            )
        except Exception:
            logger.exception("Auto-outreach failed for job_id=%s", job_id)
        finally:
            db.close()
