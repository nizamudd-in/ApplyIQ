from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.outreach import (
    Company,
    ContactSource,
    EmailDiscoveryStatus,
    EmailOrigin,
    EmailVerification,
    OutreachActivity,
    OutreachContact,
    ProfessionalEmail,
)
from app.schemas.discovery import DiscoverySearchRequest
from app.schemas.outreach import (
    CompanyCreateRequest,
    CompanyDiscoverRequest,
    ContactDiscoverRequest,
    EmailFindRequest,
    EmailVerifyRequest,
)
from app.services.discovery.discovery_service import DiscoveryService
from app.services.outreach.contact_providers import get_contact_providers
from app.services.outreach.email_providers import (
    get_email_finder_providers,
    get_email_verification_providers,
)
from app.services.outreach.outreach_service import OutreachService, normalize_domain
from app.services.outreach.providers import get_role_priority_tier

JOB_BOARD_DOMAINS = {
    "linkedin.com",
    "indeed.com",
    "glassdoor.com",
    "greenhouse.io",
    "boards.greenhouse.io",
    "lever.co",
    "jobs.lever.co",
    "myworkdayjobs.com",
    "ashbyhq.com",
    "jobs.ashbyhq.com",
    "workable.com",
    "smartrecruiters.com",
    "naukri.com",
    "wellfound.com",
}


def _extract_company_domain_from_url(url: str) -> str:
    dom = normalize_domain(url)
    if not dom:
        return ""
    if any(dom == jb or dom.endswith(f".{jb}") for jb in JOB_BOARD_DOMAINS):
        return ""
    return dom


class OutreachDiscoveryOrchestrator:
    @staticmethod
    async def discover_companies(
        db: Session, user_id: UUID, payload: CompanyDiscoverRequest
    ) -> dict[str, Any]:
        search_req = DiscoverySearchRequest(
            primary_role=payload.role,
            location=payload.location,
            results_per_provider=min(payload.limit, 25),
        )
        res = await DiscoveryService.search_jobs(db, user_id, search_req)
        discovered: list[Company] = []
        seen_keys: set[str] = set()

        for job_item in res.jobs:
            comp_name = (job_item.company or "").strip()
            if not comp_name:
                continue
            dom = _extract_company_domain_from_url(job_item.canonical_url or job_item.source_url)
            dedup_key = dom or comp_name.lower()
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            existing = None
            if dom:
                existing = db.scalar(
                    select(Company).where(
                        Company.user_id == user_id, Company.normalized_domain == dom
                    )
                )
            else:
                existing = db.scalar(
                    select(Company).where(
                        Company.user_id == user_id, Company.name == comp_name
                    )
                )
            if existing is None:
                existing = OutreachService.create_or_get_company(
                    db,
                    user_id,
                    CompanyCreateRequest(
                        name=comp_name,
                        normalized_domain=dom,
                        website_url=f"https://{dom}" if dom else "",
                        location=job_item.location or payload.location,
                    ),
                    source=(job_item.providers[0] if job_item.providers else "discovery"),
                )
            discovered.append(existing)
            if len(discovered) >= payload.limit:
                break

        return {
            "companies": discovered,
            "provider_reports": {k: v.model_dump() for k, v in res.provider_reports.items()},
        }

    @staticmethod
    async def discover_contacts(
        db: Session, user_id: UUID, payload: ContactDiscoverRequest
    ) -> dict[str, Any]:
        company: Company | None = None
        if payload.company_id is not None:
            company = db.scalar(
                select(Company).where(Company.id == payload.company_id, Company.user_id == user_id)
            )
            if company is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Company not found."
                )

        company_name = (payload.company_name or (company.name if company else "")).strip()
        domain = normalize_domain(payload.domain or (company.normalized_domain if company else ""))
        if not company_name and not domain:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide company_id, company_name, or domain.",
            )

        if company is None and (company_name or domain):
            company = OutreachService.create_or_get_company(
                db,
                user_id,
                CompanyCreateRequest(
                    name=company_name or domain,
                    normalized_domain=domain,
                    website_url=f"https://{domain}" if domain else "",
                ),
                source="contact_discovery",
            )

        providers = get_contact_providers()
        provider_errors: list[str] = []
        candidates = []

        for prov in providers:
            if not prov.is_configured():
                continue
            try:
                found = await prov.discover_contacts(
                    company_name=company_name,
                    domain=domain,
                    roles=payload.roles or None,
                    limit=payload.limit,
                )
                candidates.extend(found)
            except Exception as exc:
                provider_errors.append(f"{prov.name}: {exc}")

        saved_contacts: list[OutreachContact] = []
        seen_names: set[str] = set()

        for cand in candidates:
            name_key = cand.full_name.strip().lower()
            if not name_key or name_key in seen_names:
                continue
            seen_names.add(name_key)

            existing = db.scalar(
                select(OutreachContact).where(
                    OutreachContact.user_id == user_id,
                    OutreachContact.company_id == company.id if company else True,
                    OutreachContact.full_name == cand.full_name.strip(),
                )
            )
            if existing is None:
                existing = OutreachContact(
                    user_id=user_id,
                    company_id=company.id if company else None,
                    job_id=payload.job_id,
                    full_name=cand.full_name.strip(),
                    designation=cand.designation.strip(),
                    company_name=cand.company_name.strip() or company_name,
                    department=cand.department.strip(),
                    role_priority_tier=get_role_priority_tier(cand.designation),
                    linkedin_url=cand.linkedin_url.strip(),
                    is_current_employee=cand.is_current_employee,
                    confidence_score=cand.confidence_score,
                    verification_status=EmailDiscoveryStatus.DISCOVERED
                    if cand.email
                    else EmailDiscoveryStatus.UNKNOWN,
                )
                db.add(existing)
                db.flush()

            db.add(
                ContactSource(
                    user_id=user_id,
                    contact_id=existing.id,
                    provider=cand.provider,
                    source_url=cand.source_url,
                    raw_metadata_json=cand.raw_metadata,
                )
            )

            if cand.email:
                email_norm = cand.email.strip().lower()
                existing_em = db.scalar(
                    select(ProfessionalEmail).where(
                        ProfessionalEmail.user_id == user_id,
                        ProfessionalEmail.contact_id == existing.id,
                        ProfessionalEmail.email == email_norm,
                    )
                )
                if existing_em is None:
                    db.add(
                        ProfessionalEmail(
                            user_id=user_id,
                            contact_id=existing.id,
                            company_id=company.id if company else None,
                            email=email_norm,
                            origin=EmailOrigin.PROVIDER,
                            status=EmailDiscoveryStatus.DISCOVERED,
                            confidence_score=cand.confidence_score,
                            provider=cand.provider,
                            source_url=cand.source_url,
                        )
                    )

            saved_contacts.append(existing)
            if len(saved_contacts) >= payload.limit:
                break

        if payload.job_id is not None and saved_contacts:
            db.add(
                OutreachActivity(
                    user_id=user_id,
                    job_id=payload.job_id,
                    activity_type="CONTACTS_DISCOVERED",
                    summary=f"Discovered {len(saved_contacts)} contact(s) for {company_name}.",
                )
            )

        db.commit()
        for c in saved_contacts:
            db.refresh(c)

        return {
            "contacts": saved_contacts,
            "provider_errors": provider_errors,
        }

    @staticmethod
    async def find_contacts_for_job(
        db: Session,
        user_id: UUID,
        job_id: UUID,
        *,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user_id))
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

        resolved_domain = normalize_domain(
            domain or _extract_company_domain_from_url(job.application_url or job.job_url)
        )
        company = None
        if job.company_id is not None:
            company = db.scalar(
                select(Company).where(Company.id == job.company_id, Company.user_id == user_id)
            )
        if company is None and (job.company or resolved_domain):
            company = OutreachService.create_or_get_company(
                db,
                user_id,
                CompanyCreateRequest(
                    name=job.company or resolved_domain or "Unknown Company",
                    normalized_domain=resolved_domain,
                    website_url=f"https://{resolved_domain}" if resolved_domain else "",
                    location=job.location,
                ),
                source="job_record",
            )
            job.company_id = company.id
            db.commit()

        return await OutreachDiscoveryOrchestrator.discover_contacts(
            db,
            user_id,
            ContactDiscoverRequest(
                company_id=company.id if company else None,
                company_name=job.company,
                domain=resolved_domain,
                job_id=job.id,
                roles=roles or [],
                limit=limit,
            ),
        )

    @staticmethod
    async def find_emails(
        db: Session, user_id: UUID, payload: EmailFindRequest
    ) -> dict[str, Any]:
        contact: OutreachContact | None = None
        if payload.contact_id is not None:
            contact = OutreachService.get_contact(db, user_id, payload.contact_id)

        full_name = (payload.full_name or (contact.full_name if contact else "")).strip()
        company_name = (payload.company_name or (contact.company_name if contact else "")).strip()
        domain = normalize_domain(payload.domain)
        if not domain and contact and contact.company_id:
            comp = db.scalar(
                select(Company).where(Company.id == contact.company_id, Company.user_id == user_id)
            )
            if comp:
                domain = comp.normalized_domain

        if not domain:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A valid company domain is required to find professional emails.",
            )

        providers = get_email_finder_providers()
        provider_errors: list[str] = []
        candidates = []

        for prov in providers:
            if not prov.is_configured():
                continue
            try:
                found = await prov.find_email(
                    full_name=full_name, domain=domain, company_name=company_name
                )
                candidates.extend(found)
            except Exception as exc:
                provider_errors.append(f"{prov.name}: {exc}")

        saved: list[ProfessionalEmail] = []
        seen: set[str] = set()
        for cand in candidates:
            em = cand.email.strip().lower()
            if not em or em in seen:
                continue
            seen.add(em)
            existing = db.scalar(
                select(ProfessionalEmail).where(
                    ProfessionalEmail.user_id == user_id,
                    ProfessionalEmail.contact_id == (contact.id if contact else None),
                    ProfessionalEmail.email == em,
                )
            )
            if existing is None:
                existing = ProfessionalEmail(
                    user_id=user_id,
                    contact_id=contact.id if contact else None,
                    company_id=payload.company_id or (contact.company_id if contact else None),
                    email=em,
                    origin=cand.origin,
                    status=cand.status,
                    confidence_score=cand.confidence_score,
                    provider=cand.provider,
                    source_url=cand.source_url,
                )
                db.add(existing)
                db.flush()
            saved.append(existing)

        db.commit()
        for item in saved:
            db.refresh(item)
        return {"emails": saved, "provider_errors": provider_errors}

    @staticmethod
    async def verify_email(
        db: Session, user_id: UUID, payload: EmailVerifyRequest
    ) -> EmailVerification:
        email_norm = payload.email.strip().lower()
        prof_email: ProfessionalEmail | None = None
        if payload.professional_email_id is not None:
            prof_email = db.scalar(
                select(ProfessionalEmail).where(
                    ProfessionalEmail.id == payload.professional_email_id,
                    ProfessionalEmail.user_id == user_id,
                )
            )
        if prof_email is None:
            prof_email = db.scalar(
                select(ProfessionalEmail).where(
                    ProfessionalEmail.user_id == user_id,
                    ProfessionalEmail.email == email_norm,
                )
            )

        providers = [p for p in get_email_verification_providers() if p.is_configured()]
        result_obj = None
        provider_errors: list[str] = []

        for prov in providers:
            try:
                result_obj = await prov.verify_email(email=email_norm)
                break
            except Exception as exc:
                provider_errors.append(f"{prov.name}: {exc}")

        if result_obj is None:
            ver = EmailVerification(
                user_id=user_id,
                professional_email_id=prof_email.id if prof_email else None,
                email=email_norm,
                provider="none_configured",
                result=EmailDiscoveryStatus.UNKNOWN,
                confidence_score=0.0,
                provider_metadata_json={
                    "reason": "No verification provider configured or all providers failed.",
                    "errors": provider_errors,
                },
            )
        else:
            ver = EmailVerification(
                user_id=user_id,
                professional_email_id=prof_email.id if prof_email else None,
                email=email_norm,
                provider=result_obj.provider,
                result=result_obj.result,
                confidence_score=result_obj.confidence_score,
                provider_metadata_json=result_obj.metadata,
            )

        db.add(ver)
        if prof_email is not None:
            prof_email.status = ver.result
            prof_email.confidence_score = max(prof_email.confidence_score, ver.confidence_score)
            if prof_email.contact_id is not None:
                contact = db.scalar(
                    select(OutreachContact).where(
                        OutreachContact.id == prof_email.contact_id,
                        OutreachContact.user_id == user_id,
                    )
                )
                if contact is not None:
                    contact.verification_status = ver.result

        db.commit()
        db.refresh(ver)
        return ver
