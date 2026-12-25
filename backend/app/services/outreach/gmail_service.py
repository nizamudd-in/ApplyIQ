import base64
import hashlib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import urlencode
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.outreach import (
    CampaignContact,
    CampaignContactState,
    GmailIntegration,
    OutreachActivity,
    OutreachCampaign,
    OutreachContact,
    OutreachEmailDraft,
    OutreachMessage,
    OutreachThread,
    ProfessionalEmail,
)
from app.services.outreach.crypto import decrypt_secret, encrypt_secret
from app.services.outreach.outreach_service import OutreachService

GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_COMPOSE_SCOPE = "https://www.googleapis.com/auth/gmail.compose"
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
USERINFO_EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"


def _build_raw_mime(
    *, sender: str, to_email: str, subject: str, body: str, thread_id: str = ""
) -> dict[str, str]:
    msg = EmailMessage()
    if sender:
        msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    payload: dict[str, str] = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id
    return payload


def build_message_idempotency_key(
    *, user_id: UUID, recipient_email: str, purpose: str, subject: str
) -> str:
    raw = f"{user_id}:{recipient_email.strip().lower()}:{purpose.strip().lower()}:{subject.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class GmailOutreachService:
    @staticmethod
    def build_auth_url(
        user_id: UUID,
        *,
        include_reply_scope: bool = False,
        include_compose_scope: bool = False,
    ) -> str:
        settings = get_settings()
        if not settings.google_oauth_client_id.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google OAuth client ID is not configured.",
            )
        scopes = [GMAIL_SEND_SCOPE, USERINFO_EMAIL_SCOPE]
        if include_compose_scope:
            scopes.append(GMAIL_COMPOSE_SCOPE)
        if include_reply_scope:
            scopes.append(GMAIL_READONLY_SCOPE)

        state = jwt.encode(
            {
                "sub": str(user_id),
                "purpose": "gmail_oauth",
                "exp": datetime.now(UTC) + timedelta(minutes=15),
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        params = {
            "client_id": settings.google_oauth_client_id.strip(),
            "redirect_uri": settings.google_oauth_redirect_uri.strip(),
            "response_type": "code",
            "scope": " ".join(scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    @staticmethod
    async def connect_with_code(
        db: Session,
        user_id: UUID,
        *,
        code: str,
        include_reply_scope: bool = False,
    ) -> GmailIntegration:
        settings = get_settings()
        if (
            not settings.google_oauth_client_id.strip()
            or not settings.google_oauth_client_secret.strip()
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google OAuth credentials are not configured.",
            )
        if not code.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Authorization code is required."
            )

        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            tok_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code.strip(),
                    "client_id": settings.google_oauth_client_id.strip(),
                    "client_secret": settings.google_oauth_client_secret.strip(),
                    "redirect_uri": settings.google_oauth_redirect_uri.strip(),
                    "grant_type": "authorization_code",
                },
            )
            tok_res.raise_for_status()
            tok_data = tok_res.json()

            access_token = str(tok_data.get("access_token") or "")
            refresh_token = str(tok_data.get("refresh_token") or "")
            expires_in = int(tok_data.get("expires_in") or 3600)
            granted_scopes = str(tok_data.get("scope") or "").split()
            if not granted_scopes:
                granted_scopes = [GMAIL_SEND_SCOPE]
                if include_reply_scope:
                    granted_scopes.append(GMAIL_READONLY_SCOPE)

            user_res = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            user_res.raise_for_status()
            google_email = str(user_res.json().get("email") or "").strip().lower()

        existing = db.scalar(select(GmailIntegration).where(GmailIntegration.user_id == user_id))
        if existing is None:
            existing = GmailIntegration(user_id=user_id)
            db.add(existing)

        existing.google_email = google_email
        existing.scopes_json = granted_scopes
        existing.encrypted_access_token = encrypt_secret(access_token)
        if refresh_token:
            existing.encrypted_refresh_token = encrypt_secret(refresh_token)
        existing.token_expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return existing

    @staticmethod
    async def get_valid_access_token(db: Session, user_id: UUID) -> tuple[GmailIntegration, str]:
        row = db.scalar(
            select(GmailIntegration).where(
                GmailIntegration.user_id == user_id, GmailIntegration.is_active.is_(True)
            )
        )
        if row is None or not row.encrypted_access_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gmail is not connected. Connect Gmail first.",
            )

        now = datetime.now(UTC)
        exp = row.token_expires_at
        if exp is not None and exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)

        if exp is None or exp > now + timedelta(seconds=60):
            return row, decrypt_secret(row.encrypted_access_token)

        if not row.encrypted_refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Gmail token expired and no refresh token is available. Reconnect Gmail.",
            )

        settings = get_settings()
        refresh_tok = decrypt_secret(row.encrypted_refresh_token)
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.google_oauth_client_id.strip(),
                    "client_secret": settings.google_oauth_client_secret.strip(),
                    "refresh_token": refresh_tok,
                    "grant_type": "refresh_token",
                },
            )
            if res.status_code >= 400:
                row.is_active = False
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Gmail refresh token was revoked or expired. Please reconnect Gmail.",
                )
            data = res.json()

        new_access = str(data.get("access_token") or "")
        expires_in = int(data.get("expires_in") or 3600)
        row.encrypted_access_token = encrypt_secret(new_access)
        row.token_expires_at = now + timedelta(seconds=expires_in)
        db.commit()
        return row, new_access

    @staticmethod
    def _resolve_contact_email(db: Session, user_id: UUID, contact_id: UUID | None) -> str:
        if contact_id is None:
            return ""
        prof = db.scalar(
            select(ProfessionalEmail)
            .where(ProfessionalEmail.user_id == user_id, ProfessionalEmail.contact_id == contact_id)
            .order_by(ProfessionalEmail.confidence_score.desc())
        )
        return prof.email if prof else ""

    @staticmethod
    async def create_gmail_draft(
        db: Session, user_id: UUID, draft_id: UUID, recipient_email: str = ""
    ) -> OutreachEmailDraft:
        draft = db.scalar(
            select(OutreachEmailDraft).where(
                OutreachEmailDraft.id == draft_id, OutreachEmailDraft.user_id == user_id
            )
        )
        if draft is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")

        to_email = recipient_email.strip() or GmailOutreachService._resolve_contact_email(
            db, user_id, draft.contact_id
        )
        if not to_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Recipient email is required to create a Gmail draft.",
            )

        integration, access_token = await GmailOutreachService.get_valid_access_token(db, user_id)
        raw_msg = _build_raw_mime(
            sender=integration.google_email,
            to_email=to_email,
            subject=draft.subject,
            body=draft.body,
        )
        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"message": raw_msg},
            )
            res.raise_for_status()
            gmail_draft_id = str(res.json().get("id") or "")

        draft.gmail_draft_id = gmail_draft_id
        db.commit()
        db.refresh(draft)
        return draft

    @staticmethod
    def queue_approved_draft(
        db: Session,
        user_id: UUID,
        draft_id: UUID,
        *,
        recipient_email: str = "",
        scheduled_for: datetime | None = None,
    ) -> OutreachMessage:
        draft = db.scalar(
            select(OutreachEmailDraft).where(
                OutreachEmailDraft.id == draft_id, OutreachEmailDraft.user_id == user_id
            )
        )
        if draft is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")
        if not draft.approved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Draft must be explicitly approved before queuing or sending.",
            )

        to_email = (
            recipient_email.strip().lower()
            or GmailOutreachService._resolve_contact_email(db, user_id, draft.contact_id).lower()
        )
        if not to_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Recipient email is required."
            )
        if OutreachService.is_suppressed(db, user_id, to_email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Recipient email is on the suppression list.",
            )

        idem_key = build_message_idempotency_key(
            user_id=user_id,
            recipient_email=to_email,
            purpose=draft.purpose,
            subject=draft.subject,
        )
        existing = db.scalar(
            select(OutreachMessage).where(
                OutreachMessage.user_id == user_id,
                OutreachMessage.idempotency_key == idem_key,
            )
        )
        if existing is not None:
            return existing

        msg = OutreachMessage(
            user_id=user_id,
            campaign_id=draft.campaign_id,
            contact_id=draft.contact_id,
            draft_id=draft.id,
            recipient_email=to_email,
            purpose=draft.purpose,
            subject=draft.subject,
            body=draft.body,
            status="SCHEDULED" if scheduled_for else "QUEUED",
            idempotency_key=idem_key,
            scheduled_for=scheduled_for,
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return msg

    @staticmethod
    async def send_message(db: Session, user_id: UUID, message_id: UUID) -> OutreachMessage:
        msg = db.scalar(
            select(OutreachMessage).where(
                OutreachMessage.id == message_id, OutreachMessage.user_id == user_id
            )
        )
        if msg is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")

        # Idempotent return if already sent
        if msg.sent_at is not None and msg.gmail_message_id:
            return msg

        if msg.draft_id is not None:
            draft = db.scalar(
                select(OutreachEmailDraft).where(
                    OutreachEmailDraft.id == msg.draft_id, OutreachEmailDraft.user_id == user_id
                )
            )
            if draft is not None and not draft.approved:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Draft must be approved before sending.",
                )

        if OutreachService.is_suppressed(db, user_id, msg.recipient_email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Recipient email is suppressed.",
            )

        if msg.campaign_id is not None:
            camp = db.scalar(
                select(OutreachCampaign).where(
                    OutreachCampaign.id == msg.campaign_id, OutreachCampaign.user_id == user_id
                )
            )
            if camp is not None and camp.is_globally_paused:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Campaign is currently paused.",
                )

        integration, access_token = await GmailOutreachService.get_valid_access_token(db, user_id)
        existing_thread = (
            db.scalar(
                select(OutreachThread).where(
                    OutreachThread.id == msg.thread_id, OutreachThread.user_id == user_id
                )
            )
            if msg.thread_id
            else None
        )
        mime_payload = _build_raw_mime(
            sender=integration.google_email,
            to_email=msg.recipient_email,
            subject=msg.subject,
            body=msg.body,
            thread_id=existing_thread.gmail_thread_id if existing_thread else "",
        )

        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers={"Authorization": f"Bearer {access_token}"},
                json=mime_payload,
            )
            res.raise_for_status()
            sent_data = res.json()

        gmail_msg_id = str(sent_data.get("id") or "")
        gmail_thread_id = str(sent_data.get("threadId") or "")
        now = datetime.now(UTC)

        thread = existing_thread
        if thread is None and gmail_thread_id:
            thread = db.scalar(
                select(OutreachThread).where(
                    OutreachThread.user_id == user_id,
                    OutreachThread.gmail_thread_id == gmail_thread_id,
                )
            )
        if thread is None and gmail_thread_id:
            contact = (
                db.scalar(select(OutreachContact).where(OutreachContact.id == msg.contact_id))
                if msg.contact_id
                else None
            )
            thread = OutreachThread(
                user_id=user_id,
                campaign_id=msg.campaign_id,
                contact_id=msg.contact_id,
                job_id=contact.job_id if contact else None,
                gmail_thread_id=gmail_thread_id,
                subject=msg.subject,
                last_message_at=now,
            )
            db.add(thread)
            db.flush()

        msg.thread_id = thread.id if thread else msg.thread_id
        msg.gmail_message_id = gmail_msg_id
        msg.gmail_thread_id = gmail_thread_id
        msg.status = "SENT"
        msg.sent_at = now

        if msg.campaign_id and msg.contact_id:
            cc = db.scalar(
                select(CampaignContact).where(
                    CampaignContact.campaign_id == msg.campaign_id,
                    CampaignContact.contact_id == msg.contact_id,
                )
            )
            if cc is not None:
                cc.state = CampaignContactState.SENT

        db.add(
            OutreachActivity(
                user_id=user_id,
                contact_id=msg.contact_id,
                campaign_id=msg.campaign_id,
                activity_type="EMAIL_SENT",
                summary=f"Sent email to {msg.recipient_email}: {msg.subject}",
                metadata_json={
                    "gmail_message_id": gmail_msg_id,
                    "gmail_thread_id": gmail_thread_id,
                },
            )
        )
        db.commit()
        db.refresh(msg)
        return msg
