from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.schemas.job import JobCreate, JobUpdate

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gh_src",
    "ref",
    "fbclid",
    "gclid",
}


def normalize_job_url(raw_url: str) -> str:
    raw = raw_url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if not parsed.scheme or not parsed.netloc:
        return raw.rstrip("/")
    filtered_qs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    cleaned = parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
        path=parsed.path.rstrip("/") or "/",
        query=urlencode(filtered_qs),
        fragment="",
    )
    return urlunparse(cleaned)


class JobService:
    @staticmethod
    def create_job(db: Session, user_id: UUID, payload: JobCreate) -> Job:
        norm_url = normalize_job_url(payload.job_url or payload.application_url)
        if norm_url:
            existing = db.scalar(
                select(Job).where(Job.user_id == user_id, Job.normalized_url == norm_url)
            )
            if existing is not None:
                # Update fields if newer extraction has richer description
                if len(payload.description) > len(existing.description):
                    existing.description = payload.description
                if payload.title:
                    existing.title = payload.title
                if payload.company:
                    existing.company = payload.company
                if payload.location:
                    existing.location = payload.location
                if payload.employment_type:
                    existing.employment_type = payload.employment_type
                db.commit()
                db.refresh(existing)
                return existing

        job = Job(
            user_id=user_id,
            normalized_url=norm_url,
            job_url=payload.job_url.strip(),
            application_url=payload.application_url.strip(),
            title=payload.title.strip(),
            company=payload.company.strip(),
            location=payload.location.strip(),
            employment_type=payload.employment_type.strip(),
            description=payload.description.strip(),
            extraction_source=payload.extraction_source,
            extraction_confidence=payload.extraction_confidence,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def list_jobs(db: Session, user_id: UUID) -> list[Job]:
        return list(
            db.scalars(select(Job).where(Job.user_id == user_id).order_by(Job.created_at.desc()))
        )

    @staticmethod
    def get_job(db: Session, user_id: UUID, job_id: UUID) -> Job:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return job

    @staticmethod
    def update_job(db: Session, user_id: UUID, job_id: UUID, payload: JobUpdate) -> Job:
        job = JobService.get_job(db, user_id, job_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(job, field, value)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def delete_job(db: Session, user_id: UUID, job_id: UUID) -> None:
        job = JobService.get_job(db, user_id, job_id)
        db.delete(job)
        db.commit()
