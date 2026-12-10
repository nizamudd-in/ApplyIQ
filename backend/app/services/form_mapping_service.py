import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import CandidateProfile, Education, Experience
from app.models.user import VerificationStatus
from app.schemas.automation import ApplicationFieldMetadata, FieldMappingItem
from app.services.answer_generation_service import AnswerGenerationService

GENERATED_ID_RE = re.compile(
    r"^(rec-form_[\w-]+|inputid|ember\d+|mui-\d+|:r[a-z0-9]+:|field-\d+|[0-9a-f]{8}-[0-9a-f-]{27,})$",
    re.I,
)

SEMANTIC_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("salutation", re.compile(r"\b(salutation|title\s*/\s*prefix|honorific)\b", re.I)),
    ("first_name", re.compile(r"\b(first\s*name|given\s*name|forename|fname)\b", re.I)),
    ("last_name", re.compile(r"\b(last\s*name|family\s*name|surname|lname)\b", re.I)),
    ("full_name", re.compile(r"\b(full\s*name|your\s*name|candidate\s*name)\b", re.I)),
    ("email", re.compile(r"\b(e-?mail(\s*address)?)\b", re.I)),
    ("phone_country_code", re.compile(r"\b(country\s*code|dial\s*code|isd\s*code)\b", re.I)),
    (
        "phone",
        re.compile(
            r"\b(mobile(\s*number)?|phone(\s*number)?|cell|telephone|contact\s*number)\b", re.I
        ),
    ),
    ("linkedin_url", re.compile(r"\b(linkedin(\s*url|\s*profile)?)\b", re.I)),
    ("github_url", re.compile(r"\b(github(\s*url|\s*profile)?)\b", re.I)),
    ("website_url", re.compile(r"\b(portfolio|personal\s*website|website\s*url)\b", re.I)),
    (
        "current_company",
        re.compile(r"\b(current\s*company|current\s*employer|present\s*company)\b", re.I),
    ),
    (
        "current_job_title",
        re.compile(r"\b(current\s*(job\s*)?title|current\s*role|current\s*designation)\b", re.I),
    ),
    ("university", re.compile(r"\b(university|school|college|institution)\b", re.I)),
    ("degree", re.compile(r"\b(degree|qualification)\b", re.I)),
    ("field_of_study", re.compile(r"\b(major|field\s*of\s*study|discipline)\b", re.I)),
    ("location", re.compile(r"\b(location|city|current\s*address)\b", re.I)),
    ("cover_letter", re.compile(r"\b(cover\s*letter)\b", re.I)),
)


def _clean_semantic_text(field: ApplicationFieldMetadata) -> str:
    parts = [field.label, field.placeholder, field.autocomplete]
    if field.name and not GENERATED_ID_RE.match(field.name.strip()):
        parts.append(field.name.replace("_", " ").replace("-", " "))
    return " ".join(p for p in parts if p).strip()


def _split_name(full_name: str) -> tuple[str, str]:
    tokens = full_name.strip().split()
    if not tokens:
        return "", ""
    if len(tokens) == 1:
        return tokens[0], ""
    return tokens[0], " ".join(tokens[1:])


def _split_phone(phone: str) -> tuple[str, str]:
    cleaned = phone.strip()
    m = re.match(r"^(\+\d{1,4})[\s\-]*(.+)$", cleaned)
    if m:
        return m.group(1), m.group(2).strip()
    return "", cleaned


class FormMappingService:
    @staticmethod
    def classify_field_semantics(field: ApplicationFieldMetadata) -> str:
        if field.is_file_input or field.type == "file":
            return "resume_file"
        if field.group_role == "salutation":
            return "salutation"
        if field.group_role == "country_code":
            return "phone_country_code"

        semantic_text = _clean_semantic_text(field)
        if not semantic_text:
            return "UNMAPPED"

        for semantic_name, pattern in SEMANTIC_RULES:
            if pattern.search(semantic_text):
                return semantic_name

        if field.autocomplete.lower() in ("given-name",):
            return "first_name"
        if field.autocomplete.lower() in ("family-name",):
            return "last_name"
        if field.autocomplete.lower() in ("name",):
            return "full_name"
        if field.autocomplete.lower() in ("email",):
            return "email"
        if field.autocomplete.lower() in ("tel", "tel-national"):
            return "phone"

        return "UNMAPPED"

    @staticmethod
    async def map_fields(
        db: Session,
        *,
        user_id: UUID,
        fields: list[ApplicationFieldMetadata],
        job_id: UUID | None = None,
    ) -> list[FieldMappingItem]:
        profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user_id))
        edu = db.scalar(
            select(Education)
            .where(
                Education.user_id == user_id,
                Education.verification_status == VerificationStatus.VERIFIED,
            )
            .order_by(Education.created_at.desc())
        )
        exp = db.scalar(
            select(Experience)
            .where(
                Experience.user_id == user_id,
                Experience.verification_status == VerificationStatus.VERIFIED,
            )
            .order_by(Experience.created_at.desc())
        )
        links = (profile.links_json or {}) if profile else {}

        # Check if form has a separate country code field
        has_separate_country_code = any(
            FormMappingService.classify_field_semantics(f) == "phone_country_code" for f in fields
        )

        mappings: list[FieldMappingItem] = []
        for field in fields:
            semantic = FormMappingService.classify_field_semantics(field)
            semantic_text = _clean_semantic_text(field)

            # 1. File input -> user-driven attachment only
            if semantic == "resume_file":
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field="resume_file",
                        candidate_field="tailored_resume:file",
                        proposed_value="",
                        confidence=1.0,
                        mapping_source="deterministic",
                        reason="Browser security requires user-initiated resume attachment.",
                        status="USER_ACTION_REQUIRED",
                        is_verified=False,
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 2. Sensitive / legal fields -> never guess
            sensitive_cat = AnswerGenerationService.detect_sensitive_category(semantic_text)
            if sensitive_cat is not None:
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field=f"sensitive:{sensitive_cat}",
                        candidate_field=f"sensitive:{sensitive_cat}",
                        proposed_value="",
                        confidence=1.0,
                        mapping_source="policy_blocked",
                        reason=f"Sensitive/legal declaration ({sensitive_cat}) requires user input.",
                        status="NEEDS_USER_INPUT",
                        is_verified=False,
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 3. Salutation -> never map to first_name; ask user if unknown
            if semantic == "salutation":
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field="salutation",
                        candidate_field="profile.salutation",
                        proposed_value="",
                        confidence=0.95,
                        mapping_source="deterministic",
                        reason="Salutation dropdown kept separate from first_name.",
                        status="NEEDS_USER_INPUT",
                        is_verified=False,
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 4. Deterministic semantic resolution
            resolved = FormMappingService._resolve_semantic_value(
                semantic=semantic,
                profile=profile,
                edu=edu,
                exp=exp,
                links=links,
                has_separate_country_code=has_separate_country_code,
            )
            if resolved is not None:
                cand_path, val, fact_ids, reason = resolved
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field=semantic,
                        candidate_field=cand_path,
                        proposed_value=val,
                        confidence=0.95 if val else 0.9,
                        mapping_source="deterministic",
                        reason=reason if val else f"Profile field {cand_path} is empty.",
                        status="READY" if val else "NEEDS_USER_INPUT",
                        is_verified=bool(val),
                        source_fact_ids=fact_ids,
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 5. Open-ended application questions (cover_letter, textarea, or question label)
            if (
                semantic == "cover_letter"
                or field.tag == "textarea"
                or re.search(
                    r"\b(why|describe|tell us|project|experience|interest|motivation)\b",
                    semantic_text,
                    re.I,
                )
            ):
                question_text = field.label or field.placeholder or field.name or field.field_id
                ans = await AnswerGenerationService.resolve_or_generate(
                    db, user_id=user_id, question=question_text, job_id=job_id
                )
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field=semantic
                        if semantic != "UNMAPPED"
                        else "application_question",
                        candidate_field=f"application_answer:{ans.id}",
                        proposed_value=ans.answer,
                        confidence=ans.confidence,
                        mapping_source=ans.source_type,
                        reason=f"Resolved via {ans.source_type} ({ans.status.value}).",
                        status="READY" if ans.answer else "NEEDS_USER_INPUT",
                        is_verified=ans.status.value == "APPROVED",
                        source_fact_ids=ans.supporting_fact_ids,
                        requires_user_confirmation=True,
                        answer_id=str(ans.id),
                    )
                )
                continue

            # 6. Unknown / ambiguous -> UNMAPPED (never guess from generated DOM IDs)
            mappings.append(
                FieldMappingItem(
                    field_id=field.field_id,
                    label=field.label,
                    label_evidence=field.label_evidence,
                    semantic_field="UNMAPPED",
                    candidate_field="UNMAPPED",
                    proposed_value="",
                    confidence=0.0,
                    mapping_source="none",
                    reason="No deterministic or evidence-backed mapping found.",
                    status="UNMAPPED",
                    is_verified=False,
                    requires_user_confirmation=True,
                )
            )

        return mappings

    @staticmethod
    def _resolve_semantic_value(
        *,
        semantic: str,
        profile: CandidateProfile | None,
        edu: Education | None,
        exp: Experience | None,
        links: dict,
        has_separate_country_code: bool,
    ) -> tuple[str, str, list[str], str] | None:
        full_name = profile.full_name if profile else ""
        first_name, last_name = _split_name(full_name)
        phone_raw = profile.phone if profile else ""
        dial_code, local_phone = _split_phone(phone_raw)

        if semantic == "first_name":
            return ("profile.first_name", first_name, [], "Mapped to candidate first name.")
        if semantic == "last_name":
            return ("profile.last_name", last_name, [], "Mapped to candidate last name.")
        if semantic == "full_name":
            return ("profile.full_name", full_name, [], "Mapped to candidate full name.")
        if semantic == "email":
            return ("profile.email", profile.email if profile else "", [], "Mapped to email.")
        if semantic == "phone_country_code":
            return (
                "profile.phone_country_code",
                dial_code,
                [],
                "Mapped to phone country code.",
            )
        if semantic == "phone":
            val = local_phone if has_separate_country_code and dial_code else phone_raw
            return ("profile.phone", val, [], "Mapped to phone/mobile number.")
        if semantic == "location":
            return (
                "profile.location",
                profile.location if profile else "",
                [],
                "Mapped to location.",
            )
        if semantic == "linkedin_url":
            return (
                "profile.links.linkedin",
                str(links.get("linkedin", "")),
                [],
                "Mapped to LinkedIn URL.",
            )
        if semantic == "github_url":
            return (
                "profile.links.github",
                str(links.get("github", "")),
                [],
                "Mapped to GitHub URL.",
            )
        if semantic == "website_url":
            return (
                "profile.links.website",
                str(links.get("website", "")),
                [],
                "Mapped to website URL.",
            )
        if semantic == "current_company":
            fids = [str(x) for x in (exp.source_fact_ids or [])] if exp else []
            return (
                "experience.organization",
                exp.organization if exp else "",
                fids,
                "Mapped to latest verified employer.",
            )
        if semantic == "current_job_title":
            fids = [str(x) for x in (exp.source_fact_ids or [])] if exp else []
            return (
                "experience.role",
                exp.role if exp else "",
                fids,
                "Mapped to latest verified job title.",
            )
        if semantic == "university":
            fids = [str(x) for x in (edu.source_fact_ids or [])] if edu else []
            return (
                "education.institution",
                edu.institution if edu else "",
                fids,
                "Mapped to verified university/institution.",
            )
        if semantic == "degree":
            fids = [str(x) for x in (edu.source_fact_ids or [])] if edu else []
            return (
                "education.degree",
                edu.degree if edu else "",
                fids,
                "Mapped to verified degree.",
            )
        if semantic == "field_of_study":
            fids = [str(x) for x in (edu.source_fact_ids or [])] if edu else []
            return (
                "education.field_of_study",
                edu.field_of_study if edu else "",
                fids,
                "Mapped to verified field of study.",
            )
        return None
