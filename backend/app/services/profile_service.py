from datetime import UTC, datetime
from typing import Any, TypeVar
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import (
    CandidateFact,
    CandidateProfile,
    Certification,
    Education,
    Experience,
    Project,
    Skill,
)
from app.models.user import SourceType, VerificationStatus
from app.schemas.profile import (
    FullProfileResponse,
    JsonResumeImportRequest,
    JsonResumeImportResponse,
    ProfileUpdateRequest,
    VerifyEntityRequest,
)

ModelT = TypeVar("ModelT", Education, Skill, Experience, Project, Certification)

ENTITY_MODEL_MAP: dict[str, type[Any]] = {
    "education": Education,
    "skill": Skill,
    "experience": Experience,
    "project": Project,
    "certification": Certification,
    "fact": CandidateFact,
}


class ProfileService:
    @staticmethod
    def get_or_create_profile(
        db: Session, user_id: UUID, default_email: str = ""
    ) -> CandidateProfile:
        profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user_id))
        if profile is None:
            profile = CandidateProfile(user_id=user_id, email=default_email)
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    @staticmethod
    def get_full_profile(
        db: Session, user_id: UUID, default_email: str = ""
    ) -> FullProfileResponse:
        profile = ProfileService.get_or_create_profile(db, user_id, default_email=default_email)
        education = list(
            db.scalars(
                select(Education)
                .where(Education.user_id == user_id)
                .order_by(Education.created_at.desc())
            )
        )
        skills = list(
            db.scalars(select(Skill).where(Skill.user_id == user_id).order_by(Skill.name.asc()))
        )
        experiences = list(
            db.scalars(
                select(Experience)
                .where(Experience.user_id == user_id)
                .order_by(Experience.created_at.desc())
            )
        )
        projects = list(
            db.scalars(
                select(Project)
                .where(Project.user_id == user_id)
                .order_by(Project.created_at.desc())
            )
        )
        certifications = list(
            db.scalars(
                select(Certification)
                .where(Certification.user_id == user_id)
                .order_by(Certification.created_at.desc())
            )
        )
        facts = list(
            db.scalars(
                select(CandidateFact)
                .where(CandidateFact.user_id == user_id)
                .order_by(CandidateFact.created_at.desc())
            )
        )
        return FullProfileResponse(
            profile=profile,  # type: ignore[arg-type]
            education=education,  # type: ignore[arg-type]
            skills=skills,  # type: ignore[arg-type]
            experiences=experiences,  # type: ignore[arg-type]
            projects=projects,  # type: ignore[arg-type]
            certifications=certifications,  # type: ignore[arg-type]
            facts=facts,  # type: ignore[arg-type]
        )

    @staticmethod
    def update_profile(
        db: Session, user_id: UUID, payload: ProfileUpdateRequest
    ) -> CandidateProfile:
        profile = ProfileService.get_or_create_profile(db, user_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(profile, field, value)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def create_item(
        db: Session,
        model: type[ModelT],
        user_id: UUID,
        category: str,
        payload: BaseModel,
    ) -> ModelT:
        data = payload.model_dump()
        fact = CandidateFact(
            user_id=user_id,
            category=category,
            value_json=data,
            source_type=SourceType.USER_ENTERED,
            source_reference="user_profile_form",
            verification_status=VerificationStatus.VERIFIED,
            verified_at=datetime.now(UTC),
        )
        db.add(fact)
        db.flush()

        item = model(
            user_id=user_id,
            source_type=SourceType.USER_ENTERED,
            verification_status=VerificationStatus.VERIFIED,
            source_fact_ids=[str(fact.id)],
            **data,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_item(
        db: Session,
        model: type[ModelT],
        user_id: UUID,
        item_id: UUID,
        payload: BaseModel,
    ) -> ModelT:
        item = db.scalar(select(model).where(model.id == item_id, model.user_id == user_id))
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def delete_item(db: Session, model: type[ModelT], user_id: UUID, item_id: UUID) -> None:
        item = db.scalar(select(model).where(model.id == item_id, model.user_id == user_id))
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
        db.delete(item)
        db.commit()

    @staticmethod
    def verify_entity(db: Session, user_id: UUID, payload: VerifyEntityRequest) -> dict[str, Any]:
        model = ENTITY_MODEL_MAP[payload.entity_type]
        record = db.scalar(
            select(model).where(model.id == payload.entity_id, model.user_id == user_id)
        )
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

        record.verification_status = payload.status
        if isinstance(record, CandidateFact):
            record.verified_at = (
                datetime.now(UTC) if payload.status == VerificationStatus.VERIFIED else None
            )
            if payload.status == VerificationStatus.VERIFIED:
                ProfileService._promote_verified_fact(db, user_id, record)
        db.commit()
        return {
            "entity_type": payload.entity_type,
            "entity_id": str(payload.entity_id),
            "verification_status": payload.status.value,
        }

    @staticmethod
    def _promote_verified_fact(db: Session, user_id: UUID, fact: CandidateFact) -> None:
        val = fact.value_json or {}
        fact_id_str = str(fact.id)
        cat = fact.category

        if cat == "skill" and val.get("name"):
            db.add(
                Skill(
                    user_id=user_id,
                    name=str(val["name"])[:120],
                    proficiency=val.get("proficiency"),
                    source_type=fact.source_type,
                    verification_status=VerificationStatus.VERIFIED,
                    source_fact_ids=[fact_id_str],
                )
            )
        elif cat == "education" and val.get("institution"):
            db.add(
                Education(
                    user_id=user_id,
                    institution=str(val["institution"])[:255],
                    degree=str(val.get("degree", ""))[:255],
                    field_of_study=str(val.get("field_of_study", ""))[:255],
                    source_type=fact.source_type,
                    verification_status=VerificationStatus.VERIFIED,
                    source_fact_ids=[fact_id_str],
                )
            )
        elif cat == "experience" and (val.get("organization") or val.get("role")):
            db.add(
                Experience(
                    user_id=user_id,
                    organization=str(val.get("organization", ""))[:255],
                    role=str(val.get("role", ""))[:255],
                    description=str(val.get("description", "")),
                    source_type=fact.source_type,
                    verification_status=VerificationStatus.VERIFIED,
                    source_fact_ids=[fact_id_str],
                )
            )
        elif cat == "project" and val.get("name"):
            db.add(
                Project(
                    user_id=user_id,
                    name=str(val["name"])[:255],
                    description=str(val.get("description", "")),
                    source_type=fact.source_type,
                    verification_status=VerificationStatus.VERIFIED,
                    source_fact_ids=[fact_id_str],
                )
            )
        elif cat == "certification" and val.get("name"):
            db.add(
                Certification(
                    user_id=user_id,
                    name=str(val["name"])[:255],
                    issuer=str(val.get("issuer", ""))[:255],
                    source_type=fact.source_type,
                    verification_status=VerificationStatus.VERIFIED,
                    source_fact_ids=[fact_id_str],
                )
            )

    @staticmethod
    def import_json_resume(
        db: Session, user_id: UUID, payload: JsonResumeImportRequest
    ) -> JsonResumeImportResponse:
        raw = payload.data
        status_val = (
            VerificationStatus.VERIFIED if payload.mark_verified else VerificationStatus.UNVERIFIED
        )
        verified_at = datetime.now(UTC) if payload.mark_verified else None

        profile = ProfileService.get_or_create_profile(db, user_id)
        updated_profile = False

        # Support both JSON Resume ("basics") and JobPilot export ("profile")
        basics = raw.get("basics") if isinstance(raw.get("basics"), dict) else None
        exported_prof = raw.get("profile") if isinstance(raw.get("profile"), dict) else None

        if basics:
            if basics.get("name"):
                profile.full_name = str(basics["name"])[:200]
                updated_profile = True
            if basics.get("email"):
                profile.email = str(basics["email"])[:320]
                updated_profile = True
            if basics.get("phone"):
                profile.phone = str(basics["phone"])[:50]
                updated_profile = True
            loc = basics.get("location")
            if isinstance(loc, dict):
                city = ", ".join(
                    str(p)
                    for p in [loc.get("city"), loc.get("region"), loc.get("countryCode")]
                    if p
                )
                if city:
                    profile.location = city[:200]
                    updated_profile = True
            elif isinstance(loc, str) and loc:
                profile.location = loc[:200]
                updated_profile = True
            if basics.get("summary"):
                profile.professional_summary = str(basics["summary"])
                updated_profile = True
            links = dict(profile.links_json or {})
            if basics.get("url"):
                links["website"] = str(basics["url"])
            for prof_link in basics.get("profiles") or []:
                if (
                    isinstance(prof_link, dict)
                    and prof_link.get("network")
                    and prof_link.get("url")
                ):
                    links[str(prof_link["network"]).lower()] = str(prof_link["url"])
            profile.links_json = links
        elif exported_prof:
            for k in ("full_name", "email", "phone", "location", "professional_summary"):
                if exported_prof.get(k):
                    setattr(profile, k, str(exported_prof[k]))
                    updated_profile = True
            if isinstance(exported_prof.get("links_json"), dict):
                profile.links_json = exported_prof["links_json"]
            if isinstance(exported_prof.get("preferences_json"), dict):
                profile.preferences_json = exported_prof["preferences_json"]

        def _add_fact(category: str, value_json: dict[str, Any]) -> str:
            fact = CandidateFact(
                user_id=user_id,
                category=category,
                value_json=value_json,
                source_type=SourceType.OTHER,
                source_reference="json_resume_import",
                verification_status=status_val,
                verified_at=verified_at,
            )
            db.add(fact)
            db.flush()
            return str(fact.id)

        skills_added = 0
        for sk in raw.get("skills") or []:
            if isinstance(sk, str) and sk.strip():
                fid = _add_fact("skill", {"name": sk.strip()})
                db.add(
                    Skill(
                        user_id=user_id,
                        name=sk.strip()[:120],
                        source_type=SourceType.OTHER,
                        verification_status=status_val,
                        source_fact_ids=[fid],
                    )
                )
                skills_added += 1
            elif isinstance(sk, dict) and sk.get("name"):
                name = str(sk["name"]).strip()[:120]
                prof = sk.get("level") or sk.get("proficiency")
                fid = _add_fact("skill", {"name": name, "proficiency": prof})
                db.add(
                    Skill(
                        user_id=user_id,
                        name=name,
                        proficiency=str(prof)[:64] if prof else None,
                        source_type=SourceType.OTHER,
                        verification_status=status_val,
                        source_fact_ids=[fid],
                    )
                )
                skills_added += 1
                for kw in sk.get("keywords") or []:
                    if isinstance(kw, str) and kw.strip():
                        kw_fid = _add_fact("skill", {"name": kw.strip()})
                        db.add(
                            Skill(
                                user_id=user_id,
                                name=kw.strip()[:120],
                                source_type=SourceType.OTHER,
                                verification_status=status_val,
                                source_fact_ids=[kw_fid],
                            )
                        )
                        skills_added += 1

        education_added = 0
        for edu in raw.get("education") or []:
            if not isinstance(edu, dict) or not edu.get("institution"):
                continue
            data = {
                "institution": str(edu["institution"])[:255],
                "degree": str(edu.get("studyType") or edu.get("degree") or "")[:255],
                "field_of_study": str(edu.get("area") or edu.get("field_of_study") or "")[:255],
                "start_date": str(edu.get("startDate") or edu.get("start_date") or "")[:32],
                "end_date": str(edu.get("endDate") or edu.get("end_date") or "")[:32],
                "graduation_date": str(edu.get("endDate") or edu.get("graduation_date") or "")[:32],
            }
            fid = _add_fact("education", data)
            db.add(
                Education(
                    user_id=user_id,
                    source_type=SourceType.OTHER,
                    verification_status=status_val,
                    source_fact_ids=[fid],
                    **data,
                )
            )
            education_added += 1

        experiences_added = 0
        work_items = raw.get("work") or raw.get("experiences") or []
        for exp in work_items:
            if not isinstance(exp, dict):
                continue
            org = str(exp.get("name") or exp.get("company") or exp.get("organization") or "")[:255]
            role = str(exp.get("position") or exp.get("role") or "")[:255]
            if not org and not role:
                continue
            highlights = exp.get("highlights") or []
            desc = str(exp.get("summary") or exp.get("description") or "")
            if isinstance(highlights, list) and highlights:
                joined = "\n".join(str(h) for h in highlights if h)
                desc = f"{desc}\n{joined}".strip() if desc else joined
            data = {
                "organization": org or role,
                "role": role or org,
                "employment_type": str(exp.get("employment_type") or "")[:80],
                "start_date": str(exp.get("startDate") or exp.get("start_date") or "")[:32],
                "end_date": str(exp.get("endDate") or exp.get("end_date") or "")[:32],
                "description": desc,
            }
            fid = _add_fact("experience", data)
            db.add(
                Experience(
                    user_id=user_id,
                    source_type=SourceType.OTHER,
                    verification_status=status_val,
                    source_fact_ids=[fid],
                    **data,
                )
            )
            experiences_added += 1

        projects_added = 0
        for proj in raw.get("projects") or []:
            if not isinstance(proj, dict) or not proj.get("name"):
                continue
            techs = proj.get("keywords") or proj.get("technologies") or []
            links_list = proj.get("links") or ([proj["url"]] if proj.get("url") else [])
            data = {
                "name": str(proj["name"])[:255],
                "description": str(proj.get("description") or ""),
                "technologies": [str(t) for t in techs if t],
                "links": [str(l) for l in links_list if l],
            }
            fid = _add_fact("project", data)
            db.add(
                Project(
                    user_id=user_id,
                    source_type=SourceType.OTHER,
                    verification_status=status_val,
                    source_fact_ids=[fid],
                    **data,
                )
            )
            projects_added += 1

        certifications_added = 0
        cert_items = raw.get("certificates") or raw.get("certifications") or []
        for cert in cert_items:
            if not isinstance(cert, dict) or not cert.get("name"):
                continue
            data = {
                "name": str(cert["name"])[:255],
                "issuer": str(cert.get("issuer") or "")[:255],
                "issue_date": str(cert.get("date") or cert.get("issue_date") or "")[:32],
                "expiry_date": str(cert.get("expiry_date") or "")[:32],
            }
            fid = _add_fact("certification", data)
            db.add(
                Certification(
                    user_id=user_id,
                    source_type=SourceType.OTHER,
                    verification_status=status_val,
                    source_fact_ids=[fid],
                    **data,
                )
            )
            certifications_added += 1

        db.commit()
        return JsonResumeImportResponse(
            updated_profile=updated_profile,
            skills_added=skills_added,
            education_added=education_added,
            experiences_added=experiences_added,
            projects_added=projects_added,
            certifications_added=certifications_added,
            verification_status=status_val,
        )
