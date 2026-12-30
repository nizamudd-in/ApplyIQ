import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.automation import Application
from app.models.discovery import JobDiscoveryCache, JobSearchPreference
from app.models.job import Job
from app.models.user import utc_now
from app.schemas.discovery import (
    DiscoveredJobItem,
    DiscoveryHistoryResponse,
    DiscoveryProviderName,
    DiscoverySearchRequest,
    DiscoverySearchResponse,
    JobSearchPreferencePayload,
    JobSearchPreferenceResponse,
    PersistedJobHistoryItem,
    ProviderExecutionReport,
    QueryExpansionRequest,
    QueryExpansionResponse,
    SaveDiscoveredJobRequest,
)
from app.schemas.job import JobCreate
from app.services.discovery.deduplication import merge_and_deduplicate_jobs
from app.services.discovery.firecrawl_provider import FirecrawlProvider
from app.services.discovery.jobspy_provider import JobSpyProvider
from app.services.discovery.query_expansion import expand_search_queries
from app.services.job_service import JobService


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _build_cache_key(
    *, user_id: UUID, provider: str, request: DiscoverySearchRequest, queries: list[str]
) -> str:
    payload = {
        "user_id": str(user_id),
        "provider": provider,
        "queries": [q.lower() for q in queries],
        "location": request.location.strip().lower(),
        "experience_level": request.experience_level,
        "employment_type": request.employment_type,
        "work_mode": request.work_mode,
        "jobspy_sites": sorted(s.lower() for s in request.jobspy_sites)
        if provider == "jobspy"
        else [],
        "results_per_provider": request.results_per_provider,
        "hours_old": request.hours_old,
        "page": request.page,
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class DiscoveryService:
    @staticmethod
    def get_preferences(db: Session, user_id: UUID) -> JobSearchPreferenceResponse:
        pref = db.scalar(select(JobSearchPreference).where(JobSearchPreference.user_id == user_id))
        if pref is None:
            return JobSearchPreferenceResponse()
        return JobSearchPreferenceResponse(
            id=pref.id,
            primary_role=pref.primary_role,
            location=pref.location,
            experience_level=pref.experience_level,  # type: ignore[arg-type]
            employment_type=pref.employment_type,  # type: ignore[arg-type]
            work_mode=pref.work_mode,  # type: ignore[arg-type]
            excluded_terms=list(pref.excluded_terms_json or []),
            custom_terms=list(pref.custom_terms_json or []),
            enabled_providers=list(pref.enabled_providers_json or ["jobspy", "firecrawl"]),  # type: ignore[arg-type]
            jobspy_sites=list(pref.jobspy_sites_json or ["indeed", "linkedin", "google"]),
            results_per_provider=pref.results_per_provider,
            updated_at=pref.updated_at,
        )

    @staticmethod
    def upsert_preferences(
        db: Session, user_id: UUID, payload: JobSearchPreferencePayload
    ) -> JobSearchPreferenceResponse:
        pref = db.scalar(select(JobSearchPreference).where(JobSearchPreference.user_id == user_id))
        if pref is None:
            pref = JobSearchPreference(user_id=user_id)
            db.add(pref)

        pref.primary_role = payload.primary_role.strip()
        pref.location = payload.location.strip()
        pref.experience_level = payload.experience_level
        pref.employment_type = payload.employment_type
        pref.work_mode = payload.work_mode
        pref.excluded_terms_json = [t.strip() for t in payload.excluded_terms if t.strip()]
        pref.custom_terms_json = [t.strip() for t in payload.custom_terms if t.strip()]
        pref.enabled_providers_json = list(dict.fromkeys(payload.enabled_providers))
        pref.jobspy_sites_json = [s.strip().lower() for s in payload.jobspy_sites if s.strip()]
        pref.results_per_provider = payload.results_per_provider
        db.commit()
        db.refresh(pref)
        return DiscoveryService.get_preferences(db, user_id)

    @staticmethod
    def expand_queries(payload: QueryExpansionRequest) -> QueryExpansionResponse:
        generated, active = expand_search_queries(
            primary_role=payload.primary_role,
            experience_level=payload.experience_level,
            employment_type=payload.employment_type,
            excluded_terms=payload.excluded_terms,
            custom_terms=payload.custom_terms,
        )
        return QueryExpansionResponse(
            primary_role=payload.primary_role.strip(),
            generated_terms=generated,
            active_terms=active,
            excluded_terms=[t.strip() for t in payload.excluded_terms if t.strip()],
        )

    @staticmethod
    def _read_cache(
        db: Session, *, user_id: UUID, cache_key: str, provider: str
    ) -> tuple[list[DiscoveredJobItem], ProviderExecutionReport] | None:
        now = utc_now()
        row = db.scalar(
            select(JobDiscoveryCache)
            .where(
                JobDiscoveryCache.user_id == user_id,
                JobDiscoveryCache.cache_key == cache_key,
                JobDiscoveryCache.provider == provider,
            )
            .order_by(JobDiscoveryCache.created_at.desc())
        )
        if row is None:
            return None
        if _ensure_utc(row.expires_at) <= now:
            db.execute(delete(JobDiscoveryCache).where(JobDiscoveryCache.id == row.id))
            db.commit()
            return None

        data = row.response_json or {}
        items = [DiscoveredJobItem.model_validate(j) for j in data.get("items", [])]
        report_raw: dict[str, Any] = dict(data.get("report", {}))
        report_raw["cached"] = True
        report_raw["status"] = "cached"
        report = ProviderExecutionReport.model_validate(report_raw)
        return items, report

    @staticmethod
    def _write_cache(
        db: Session,
        *,
        user_id: UUID,
        cache_key: str,
        provider: str,
        query_summary: str,
        items: list[DiscoveredJobItem],
        report: ProviderExecutionReport,
        ttl_seconds: int,
    ) -> None:
        if ttl_seconds <= 0 or report.status != "success":
            return
        db.execute(
            delete(JobDiscoveryCache).where(
                JobDiscoveryCache.user_id == user_id,
                JobDiscoveryCache.cache_key == cache_key,
                JobDiscoveryCache.provider == provider,
            )
        )
        entry = JobDiscoveryCache(
            user_id=user_id,
            cache_key=cache_key,
            provider=provider,
            query_summary=query_summary[:512],
            response_json={
                "items": [i.model_dump() for i in items],
                "report": report.model_dump(),
            },
            expires_at=utc_now() + timedelta(seconds=ttl_seconds),
        )
        db.add(entry)
        db.commit()

    @staticmethod
    async def search_jobs(
        db: Session, user_id: UUID, request: DiscoverySearchRequest
    ) -> DiscoverySearchResponse:
        settings = get_settings()
        if request.save_preferences:
            DiscoveryService.upsert_preferences(db, user_id, request)

        _, expanded_queries = expand_search_queries(
            primary_role=request.primary_role,
            experience_level=request.experience_level,
            employment_type=request.employment_type,
            excluded_terms=request.excluded_terms,
            custom_terms=request.custom_terms,
        )
        if not expanded_queries:
            expanded_queries = [request.primary_role.strip()]

        enabled = list(dict.fromkeys(request.enabled_providers))
        all_providers: tuple[DiscoveryProviderName, ...] = ("jobspy", "firecrawl")

        reports: dict[str, ProviderExecutionReport] = {}
        collected_items: list[DiscoveredJobItem] = []
        to_execute: list[tuple[DiscoveryProviderName, str]] = []

        for prov in all_providers:
            if prov not in enabled:
                reports[prov] = ProviderExecutionReport(
                    provider=prov,
                    status="skipped",
                    result_count=0,
                    queries_executed=[],
                    duration_ms=0,
                    error=None,
                )
                continue

            ck = _build_cache_key(
                user_id=user_id, provider=prov, request=request, queries=expanded_queries
            )
            if not request.force_refresh:
                cached = DiscoveryService._read_cache(
                    db, user_id=user_id, cache_key=ck, provider=prov
                )
                if cached is not None:
                    c_items, c_report = cached
                    collected_items.extend(c_items)
                    reports[prov] = c_report
                    continue

            to_execute.append((prov, ck))

        async def _execute_provider(
            prov: DiscoveryProviderName,
        ) -> tuple[list[DiscoveredJobItem], ProviderExecutionReport]:
            if prov == "jobspy":
                return await JobSpyProvider.search(request, expanded_queries)
            return await FirecrawlProvider.search(request, expanded_queries)

        if to_execute:
            outcomes = await asyncio.gather(
                *[_execute_provider(prov) for prov, _ in to_execute],
                return_exceptions=True,
            )
            for (prov, ck), outcome in zip(to_execute, outcomes, strict=True):
                if isinstance(outcome, Exception):
                    reports[prov] = ProviderExecutionReport(
                        provider=prov,
                        status="failed",
                        result_count=0,
                        queries_executed=[],
                        duration_ms=0,
                        error=str(outcome),
                    )
                else:
                    p_items, p_report = outcome
                    collected_items.extend(p_items)
                    reports[prov] = p_report
                    DiscoveryService._write_cache(
                        db,
                        user_id=user_id,
                        cache_key=ck,
                        provider=prov,
                        query_summary=f"{request.primary_role} | {request.location}",
                        items=p_items,
                        report=p_report,
                        ttl_seconds=settings.discovery_cache_ttl_seconds,
                    )
                    # Also persist latest snapshot per provider (30 days) for UI reload
                    DiscoveryService._write_cache(
                        db,
                        user_id=user_id,
                        cache_key=f"latest:{prov}",
                        provider=f"latest:{prov}",
                        query_summary=f"{request.primary_role} | {request.location}",
                        items=p_items,
                        report=p_report,
                        ttl_seconds=30 * 86400,
                    )

        merged_jobs, duplicates_removed = merge_and_deduplicate_jobs(collected_items)

        # Auto-save all discovered jobs into the user's Jobs table (deduplicated by normalized_url)
        saved_count = 0
        for item in merged_jobs:
            try:
                saved_job = DiscoveryService.save_discovered_job(
                    db,
                    user_id,
                    SaveDiscoveredJobRequest(
                        title=item.title,
                        company=item.company,
                        location=item.location,
                        employment_type=item.employment_type,
                        description=item.description,
                        source_url=item.source_url,
                        providers=item.providers,
                    ),
                )
                item.saved_job_id = saved_job.id
                saved_count += 1
            except Exception:
                # Non-fatal: never discard search results if a single save fails
                pass

        return DiscoverySearchResponse(
            primary_role=request.primary_role.strip(),
            expanded_queries=expanded_queries,
            total_results=len(merged_jobs),
            duplicates_removed=duplicates_removed,
            saved_count=saved_count,
            jobs=merged_jobs,
            provider_reports=reports,
        )

    @staticmethod
    def get_latest_results(db: Session, user_id: UUID) -> DiscoverySearchResponse:
        pref = DiscoveryService.get_preferences(db, user_id)
        collected: list[DiscoveredJobItem] = []
        reports: dict[str, ProviderExecutionReport] = {}

        for prov in ("jobspy", "firecrawl"):
            cached = DiscoveryService._read_cache(
                db,
                user_id=user_id,
                cache_key=f"latest:{prov}",
                provider=f"latest:{prov}",
            )
            if cached is not None:
                c_items, c_report = cached
                collected.extend(c_items)
                reports[prov] = c_report

        merged_jobs, duplicates_removed = merge_and_deduplicate_jobs(collected)
        return DiscoverySearchResponse(
            primary_role=pref.primary_role,
            expanded_queries=[],
            total_results=len(merged_jobs),
            duplicates_removed=duplicates_removed,
            saved_count=sum(1 for j in merged_jobs if j.saved_job_id is not None),
            jobs=merged_jobs,
            provider_reports=reports,
        )

    @staticmethod
    def get_job_history(db: Session, user_id: UUID) -> DiscoveryHistoryResponse:
        jobs = list(
            db.scalars(
                select(Job)
                .where(Job.user_id == user_id)
                .order_by(Job.created_at.desc())
            )
        )
        apps = list(
            db.scalars(
                select(Application)
                .where(Application.user_id == user_id, Application.job_id.is_not(None))
                .order_by(Application.updated_at.desc())
            )
        )
        app_by_job: dict[UUID, Application] = {}
        for a in apps:
            if a.job_id is not None and a.job_id not in app_by_job:
                app_by_job[a.job_id] = a

        items: list[PersistedJobHistoryItem] = []
        for j in jobs:
            app = app_by_job.get(j.id)
            lifecycle = app.status.value if app is not None else "SEARCHED"
            items.append(
                PersistedJobHistoryItem(
                    job_id=j.id,
                    title=j.title,
                    company=j.company,
                    location=j.location,
                    employment_type=j.employment_type,
                    description=j.description,
                    source_url=j.job_url,
                    application_url=j.application_url,
                    extraction_source=j.extraction_source,
                    application_id=app.id if app is not None else None,
                    lifecycle_status=lifecycle,
                    searched_at=j.created_at,
                    applied_at=app.applied_at if app is not None else None,
                    updated_at=app.updated_at if app is not None else j.created_at,
                )
            )
        return DiscoveryHistoryResponse(total_count=len(items), jobs=items)

    @staticmethod
    def save_discovered_job(db: Session, user_id: UUID, payload: SaveDiscoveredJobRequest) -> Job:
        source = "+".join(payload.providers) if payload.providers else "discovery"
        job_create = JobCreate(
            job_url=payload.source_url,
            application_url=payload.source_url,
            title=payload.title,
            company=payload.company,
            location=payload.location,
            employment_type=payload.employment_type,
            description=payload.description,
            extraction_source=source[:64],
            extraction_confidence=0.9,
        )
        return JobService.create_job(db, user_id, job_create)
