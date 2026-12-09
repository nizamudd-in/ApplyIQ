from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.automation import ApplicationContext, ContextSource, PreparationMode
from app.models.job import Job
from app.schemas.automation import (
    ApplicationContextCreateRequest,
    ApplicationContextResponse,
    AssociateContextRequest,
)
from app.schemas.job import JobCreate
from app.services.job_service import JobService, normalize_job_url

MIN_JD_LENGTH = 20


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class ContextService:
    @staticmethod
    def create_or_update_context(
        db: Session, user_id: UUID, payload: ApplicationContextCreateRequest
    ) -> ApplicationContextResponse:
        now = datetime.now(UTC)
        norm_source = normalize_job_url(payload.source_url)
        norm_app = normalize_job_url(payload.application_url) if payload.application_url else ""
        has_jd = len(payload.job_description.strip()) >= MIN_JD_LENGTH

        job_id: UUID | None = None
        if has_jd:
            job = JobService.create_job(
                db,
                user_id,
                JobCreate(
                    job_url=payload.source_url,
                    application_url=payload.application_url or payload.source_url,
                    title=payload.job_title or "Untitled Role",
                    company=payload.company,
                    location=payload.location,
                    employment_type=payload.employment_type,
                    description=payload.job_description,
                    extraction_source=payload.extraction_source,
                    extraction_confidence=payload.extraction_confidence,
                ),
            )
            job_id = job.id

        # Reuse existing non-expired context for same (user_id, tab_key, normalized_source_url)
        existing = None
        if payload.tab_key:
            existing = db.scalar(
                select(ApplicationContext).where(
                    ApplicationContext.user_id == user_id,
                    ApplicationContext.tab_key == payload.tab_key,
                    ApplicationContext.normalized_source_url == norm_source,
                    ApplicationContext.expires_at > now,
                )
            )

        expires_at = now + timedelta(hours=payload.ttl_hours)
        if existing is not None:
            existing.job_id = job_id or existing.job_id
            existing.application_url = payload.application_url or existing.application_url
            existing.normalized_application_url = norm_app or existing.normalized_application_url
            existing.job_title = payload.job_title or existing.job_title
            existing.company = payload.company or existing.company
            existing.has_jd = has_jd or existing.has_jd
            existing.context_confidence = payload.extraction_confidence
            existing.expires_at = expires_at
            db.commit()
            db.refresh(existing)
            return ContextService.to_response(existing)

        ctx = ApplicationContext(
            user_id=user_id,
            job_id=job_id,
            tab_key=payload.tab_key,
            source_url=payload.source_url,
            normalized_source_url=norm_source,
            application_url=payload.application_url,
            normalized_application_url=norm_app,
            job_title=payload.job_title,
            company=payload.company,
            has_jd=has_jd,
            context_source=ContextSource.CURRENT_PAGE if has_jd else ContextSource.PROFILE_ONLY,
            preparation_mode=(
                PreparationMode.JOB_SPECIFIC if has_jd else PreparationMode.PROFILE_ONLY
            ),
            context_confidence=payload.extraction_confidence if has_jd else 0.0,
            expires_at=expires_at,
        )
        db.add(ctx)
        db.commit()
        db.refresh(ctx)
        return ContextService.to_response(ctx)

    @staticmethod
    def resolve_context(
        db: Session,
        *,
        user_id: UUID,
        url: str,
        context_id: UUID | None = None,
        tab_key: str = "",
        job_title: str = "",
        company: str = "",
    ) -> ApplicationContextResponse:
        now = datetime.now(UTC)
        norm_url = normalize_job_url(url)

        # 1. Explicit context_id lookup (enforce ownership & expiration)
        if context_id is not None:
            ctx = db.scalar(
                select(ApplicationContext).where(
                    ApplicationContext.id == context_id,
                    ApplicationContext.user_id == user_id,
                )
            )
            if ctx is not None:
                if _ensure_utc(ctx.expires_at) <= now:
                    return ContextService._profile_only_response(
                        user_id=user_id,
                        url=url,
                        tab_key=tab_key,
                        expired=True,
                    )
                resp = ContextService.to_response(ctx)
                if ctx.normalized_source_url != norm_url and ctx.has_jd:
                    resp.context_source = ContextSource.PREVIOUS_JOB_PAGE
                return resp

        # 2. Tab-scoped active context lookup (prevents cross-tab bleed)
        if tab_key:
            tab_ctx = db.scalar(
                select(ApplicationContext)
                .where(
                    ApplicationContext.user_id == user_id,
                    ApplicationContext.tab_key == tab_key,
                    ApplicationContext.has_jd.is_(True),
                    ApplicationContext.expires_at > now,
                )
                .order_by(ApplicationContext.updated_at.desc())
            )
            if tab_ctx is not None:
                resp = ContextService.to_response(tab_ctx)
                if tab_ctx.normalized_source_url != norm_url:
                    resp.context_source = ContextSource.PREVIOUS_JOB_PAGE
                return resp

        # 3. Direct application URL match against saved jobs
        if norm_url:
            saved_job = db.scalar(
                select(Job).where(
                    Job.user_id == user_id,
                    Job.normalized_url == norm_url,
                )
            )
            if saved_job is not None and len(saved_job.description.strip()) >= MIN_JD_LENGTH:
                return ApplicationContextResponse(
                    id=saved_job.id,
                    user_id=user_id,
                    job_id=saved_job.id,
                    tab_key=tab_key,
                    source_url=saved_job.job_url,
                    application_url=url,
                    job_title=saved_job.title,
                    company=saved_job.company,
                    has_jd=True,
                    context_source=ContextSource.SAVED_JOB,
                    preparation_mode=PreparationMode.JOB_SPECIFIC,
                    context_confidence=saved_job.extraction_confidence,
                    expires_at=now + timedelta(hours=24),
                    created_at=saved_job.created_at,
                    updated_at=saved_job.created_at,
                )

            # Also check active ApplicationContext by normalized_application_url
            app_ctx = db.scalar(
                select(ApplicationContext)
                .where(
                    ApplicationContext.user_id == user_id,
                    ApplicationContext.normalized_application_url == norm_url,
                    ApplicationContext.has_jd.is_(True),
                    ApplicationContext.expires_at > now,
                )
                .order_by(ApplicationContext.updated_at.desc())
            )
            if app_ctx is not None:
                resp = ContextService.to_response(app_ctx)
                resp.context_source = ContextSource.SAVED_JOB
                return resp

        # 4. Exact unambiguous (company + title) match if provided
        if company.strip() and job_title.strip():
            candidates = list(
                db.scalars(
                    select(Job).where(
                        Job.user_id == user_id,
                        Job.company.ilike(company.strip()),
                        Job.title.ilike(job_title.strip()),
                    )
                )
            )
            if len(candidates) == 1 and len(candidates[0].description.strip()) >= MIN_JD_LENGTH:
                matched = candidates[0]
                return ApplicationContextResponse(
                    id=matched.id,
                    user_id=user_id,
                    job_id=matched.id,
                    tab_key=tab_key,
                    source_url=matched.job_url,
                    application_url=url,
                    job_title=matched.title,
                    company=matched.company,
                    has_jd=True,
                    context_source=ContextSource.SAVED_JOB,
                    preparation_mode=PreparationMode.JOB_SPECIFIC,
                    context_confidence=0.75,
                    expires_at=now + timedelta(hours=24),
                    created_at=matched.created_at,
                    updated_at=matched.created_at,
                )
            if len(candidates) > 1:
                return ContextService._profile_only_response(
                    user_id=user_id, url=url, tab_key=tab_key, ambiguous=True
                )

        # 5. No matching JD -> PROFILE_ONLY (never fabricate job info)
        return ContextService._profile_only_response(user_id=user_id, url=url, tab_key=tab_key)

    @staticmethod
    def associate_application_url(
        db: Session,
        *,
        user_id: UUID,
        context_id: UUID,
        payload: AssociateContextRequest,
    ) -> ApplicationContextResponse:
        now = datetime.now(UTC)
        ctx = db.scalar(
            select(ApplicationContext).where(
                ApplicationContext.id == context_id,
                ApplicationContext.user_id == user_id,
            )
        )
        if ctx is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application context not found."
            )
        if _ensure_utc(ctx.expires_at) <= now:
            raise HTTPException(
                status_code=status.HTTP_410_GONE, detail="Application context has expired."
            )

        ctx.application_url = payload.application_url
        ctx.normalized_application_url = normalize_job_url(payload.application_url)
        if payload.tab_key:
            ctx.tab_key = payload.tab_key
        ctx.context_source = ContextSource.PREVIOUS_JOB_PAGE
        if ctx.job_id is not None:
            job = db.scalar(select(Job).where(Job.id == ctx.job_id, Job.user_id == user_id))
            if job is not None:
                job.application_url = payload.application_url
        db.commit()
        db.refresh(ctx)
        return ContextService.to_response(ctx)

    @staticmethod
    def cleanup_expired(db: Session, user_id: UUID) -> int:
        now = datetime.now(UTC)
        res = db.execute(
            delete(ApplicationContext).where(
                ApplicationContext.user_id == user_id,
                ApplicationContext.expires_at <= now,
            )
        )
        db.commit()
        return int(res.rowcount or 0)

    @staticmethod
    def _profile_only_response(
        *,
        user_id: UUID,
        url: str,
        tab_key: str,
        expired: bool = False,
        ambiguous: bool = False,
    ) -> ApplicationContextResponse:
        now = datetime.now(UTC)
        return ApplicationContextResponse(
            id=UUID("00000000-0000-0000-0000-000000000000"),
            user_id=user_id,
            job_id=None,
            tab_key=tab_key,
            source_url="",
            application_url=url,
            job_title="",
            company="",
            has_jd=False,
            context_source=ContextSource.PROFILE_ONLY,
            preparation_mode=PreparationMode.PROFILE_ONLY,
            context_confidence=0.0,
            expired=expired,
            ambiguous=ambiguous,
            expires_at=now,
            created_at=now,
            updated_at=now,
        )

    @staticmethod
    def to_response(ctx: ApplicationContext) -> ApplicationContextResponse:
        now = datetime.now(UTC)
        return ApplicationContextResponse(
            id=ctx.id,
            user_id=ctx.user_id,
            job_id=ctx.job_id,
            tab_key=ctx.tab_key,
            source_url=ctx.source_url,
            application_url=ctx.application_url,
            job_title=ctx.job_title,
            company=ctx.company,
            has_jd=ctx.has_jd,
            context_source=ctx.context_source,
            preparation_mode=ctx.preparation_mode,
            context_confidence=ctx.context_confidence,
            expired=_ensure_utc(ctx.expires_at) <= now,
            ambiguous=False,
            expires_at=ctx.expires_at,
            created_at=ctx.created_at,
            updated_at=ctx.updated_at,
        )
