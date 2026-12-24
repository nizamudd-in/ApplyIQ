import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import CandidateProfile, Education, Experience, Skill
from app.models.user import VerificationStatus
from app.schemas.automation import ApplicationFieldMetadata, FieldMappingItem
from app.services.answer_generation_service import AnswerGenerationService
from app.services.openrouter_service import OpenRouterService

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
        "previous_company",
        re.compile(
            r"\b(previous\s*company|prior\s*company|former\s*employer|past\s*company)\b", re.I
        ),
    ),
    (
        "current_company",
        re.compile(r"\b(current\s*company|current\s*employer|present\s*company|employer)\b", re.I),
    ),
    (
        "current_job_title",
        re.compile(r"\b(current\s*(job\s*)?title|current\s*role|current\s*designation)\b", re.I),
    ),
    ("university", re.compile(r"\b(university|school|college|institution)\b", re.I)),
    ("degree", re.compile(r"\b(degree|qualification)\b", re.I)),
    ("field_of_study", re.compile(r"\b(major|field\s*of\s*study|discipline)\b", re.I)),
    (
        "graduation_year",
        re.compile(r"\b(graduation\s*year|grad\s*year|year\s*of\s*passing)\b", re.I),
    ),
    ("education", re.compile(r"\b(education|academic\s*background)\b", re.I)),
    ("skills", re.compile(r"\b(skills|technical\s*skills|key\s*skills|skill\s*set)\b", re.I)),
    (
        "experience_years",
        re.compile(r"\b(years\s*of\s*experience|total\s*experience|work\s*experience)\b", re.I),
    ),
    ("postal_code", re.compile(r"\b(postal\s*code|zip\s*code|pin\s*code|zip)\b", re.I)),
    ("city", re.compile(r"\b(city|town)\b", re.I)),
    ("state", re.compile(r"\b(state|province|region)\b", re.I)),
    ("country", re.compile(r"\b(country|nation)\b", re.I)),
    (
        "address",
        re.compile(r"\b(street\s*address|current\s*address|mailing\s*address|address)\b", re.I),
    ),
    ("location", re.compile(r"\b(location)\b", re.I)),
    (
        "cover_letter",
        re.compile(r"\b(cover\s*letter|motivation\s*letter|letter\s*of\s*interest)\b", re.I),
    ),
)

NORMALIZED_KEY_ALIAS: dict[str, str] = {
    "phone_country_code": "country_code",
    "website_url": "portfolio_url",
    "resume_file": "resume_attachment",
    "cover_letter_file": "cover_letter",
}


class AmbiguousFieldClassification(BaseModel):
    normalized_key: str = "UNMAPPED"
    confidence: float = 0.0
    reason: str = ""


def _confidence_label(conf: float) -> Literal["High", "Medium", "Low"]:
    if conf >= 0.85:
        return "High"
    if conf >= 0.55:
        return "Medium"
    return "Low"


def _derive_mapping_status(
    status: str, conf: float
) -> Literal["MAPPED", "NEEDS_REVIEW", "UNMAPPED", "UNSUPPORTED"]:
    if status == "UNMAPPED":
        return "UNMAPPED"
    if status in ("NEEDS_USER_INPUT", "USER_ACTION_REQUIRED") or conf < 0.75:
        return "NEEDS_REVIEW"
    return "MAPPED"


def _match_options(proposed: str, options: list[str], multi: bool) -> str:
    if not proposed or not options:
        return proposed
    if multi:
        cand_tokens = [t.strip().lower() for t in re.split(r"[,;\n]+", proposed) if t.strip()]
        matched: list[str] = []
        for opt in options:
            opt_low = opt.strip().lower()
            if any(tok == opt_low or tok in opt_low or opt_low in tok for tok in cand_tokens):
                if opt not in matched:
                    matched.append(opt)
        return ", ".join(matched) if matched else proposed
    prop_low = proposed.strip().lower()
    for opt in options:
        if opt.strip().lower() == prop_low:
            return opt
    for opt in options:
        opt_low = opt.strip().lower()
        if prop_low in opt_low or opt_low in prop_low:
            return opt
    return proposed


def _with_evidence(field: ApplicationFieldMetadata, item: FieldMappingItem) -> FieldMappingItem:
    item.control_type = field.control_type or field.type or field.tag
    item.placeholder = field.placeholder
    item.name = field.name
    item.dom_id = field.id
    item.section_heading = field.section_heading
    item.nearby_text = field.nearby_text
    item.normalized_key = NORMALIZED_KEY_ALIAS.get(item.semantic_field, item.semantic_field)
    if field.options and item.proposed_value:
        is_multi = field.tag == "checkbox_group" or (
            field.type == "checkbox" and len(field.options) > 1
        )
        if is_multi or field.tag in ("select", "custom_select", "radio_group") or field.type == "radio":
            item.proposed_value = _match_options(item.proposed_value, field.options, multi=is_multi)
    item.confidence_label = _confidence_label(item.confidence)
    if item.mapping_status == "UNMAPPED":
        item.mapping_status = _derive_mapping_status(item.status, item.confidence)
    return item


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
        semantic_text = _clean_semantic_text(field)
        if field.is_file_input or field.type == "file":
            if semantic_text and re.search(
                r"\b(cover\s*letter|motivation\s*letter)\b", semantic_text, re.I
            ):
                return "cover_letter_file"
            return "resume_file"
        if field.group_role == "salutation":
            return "salutation"
        if field.group_role == "country_code":
            return "phone_country_code"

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
        cover_letter_text: str | None = None,
        cover_letter_fact_ids: list[str] | None = None,
        cover_letter_has_pdf: bool = False,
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
        experiences = list(
            db.scalars(
                select(Experience)
                .where(
                    Experience.user_id == user_id,
                    Experience.verification_status == VerificationStatus.VERIFIED,
                )
                .order_by(Experience.created_at.desc())
            )
        )
        exp = experiences[0] if experiences else None
        prev_exp = experiences[1] if len(experiences) > 1 else None
        skills_list = list(
            db.scalars(
                select(Skill).where(
                    Skill.user_id == user_id,
                    Skill.verification_status == VerificationStatus.VERIFIED,
                )
            )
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

            # 1. File inputs -> user-driven attachment only
            if semantic == "cover_letter_file":
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field="cover_letter_file",
                        candidate_field="cover_letter:file",
                        proposed_value="",
                        confidence=1.0,
                        mapping_source="deterministic",
                        reason=(
                            "Cover letter PDF ready; download and attach manually."
                            if cover_letter_has_pdf
                            else "Browser security requires user-initiated cover letter attachment."
                        ),
                        status="USER_ACTION_REQUIRED",
                        is_verified=False,
                        source_fact_ids=list(cover_letter_fact_ids or []),
                        requires_user_confirmation=True,
                    )
                )
                continue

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
                prev_exp=prev_exp,
                skills_list=skills_list,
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

            # 5. Cover letter text field -> use generated fact-grounded cover letter when available
            if semantic == "cover_letter" and cover_letter_text:
                mappings.append(
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field="cover_letter",
                        candidate_field="cover_letter:text",
                        proposed_value=cover_letter_text,
                        confidence=0.9,
                        mapping_source="cover_letter_generator",
                        reason="Tailored cover letter generated from verified candidate facts.",
                        status="READY",
                        is_verified=bool(cover_letter_fact_ids),
                        source_fact_ids=list(cover_letter_fact_ids or []),
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 6. Open-ended application questions (textarea or question label)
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

            # 6. Unknown / ambiguous -> optional AI-assisted classification (NEEDS_REVIEW), else UNMAPPED
            ai_item = await FormMappingService._ai_classify_ambiguous_field(
                db, user_id=user_id, field=field
            )
            if ai_item is not None:
                mappings.append(_with_evidence(field, ai_item))
                continue

            mappings.append(
                _with_evidence(
                    field,
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field="UNMAPPED",
                        candidate_field="UNMAPPED",
                        proposed_value="",
                        confidence=0.0,
                        mapping_source="none",
                        reason=(
                            "No deterministic or evidence-backed mapping found "
                            f"(evidence: {field.label_evidence or 'none'})."
                        ),
                        status="UNMAPPED",
                        mapping_status="UNMAPPED",
                        is_verified=False,
                        requires_user_confirmation=True,
                    ),
                )
            )

        return [_with_evidence(f, m) for f, m in zip(fields, mappings, strict=False)]

    @staticmethod
    async def _ai_classify_ambiguous_field(
        db: Session, *, user_id: UUID, field: ApplicationFieldMetadata
    ) -> FieldMappingItem | None:
        hint = " ".join(p for p in (field.label, field.placeholder, field.nearby_text) if p).strip()
        if not hint:
            return None
        try:
            ai_res = await OpenRouterService.complete_structured(
                db=db,
                user_id=user_id,
                task="mapping",
                system_prompt=(
                    "Classify a job application form field into one normalized key "
                    "(first_name, last_name, full_name, email, phone, country_code, "
                    "address, city, state, country, postal_code, linkedin_url, github_url, "
                    "portfolio_url, current_company, current_job_title, education, degree, "
                    "university, graduation_year, skills, experience_years, cover_letter, or UNMAPPED). "
                    "Never guess from generated IDs. "
                    'Return a single JSON object: {"normalized_key": "string", "confidence": 0.0, "reason": "string"}.'
                ),
                user_prompt=(
                    f"Label: {field.label}\nPlaceholder: {field.placeholder}\n"
                    f"Section: {field.section_heading}\nNearby text: {field.nearby_text}\n"
                    f"Control type: {field.control_type or field.type}"
                ),
                response_schema=AmbiguousFieldClassification,
            )
            if ai_res.normalized_key != "UNMAPPED" and ai_res.confidence >= 0.55:
                return FieldMappingItem(
                    field_id=field.field_id,
                    label=field.label,
                    label_evidence=field.label_evidence,
                    semantic_field=ai_res.normalized_key,
                    candidate_field=f"ai_suggested:{ai_res.normalized_key}",
                    proposed_value="",
                    confidence=min(0.8, ai_res.confidence),
                    mapping_source="ai_assisted",
                    reason=ai_res.reason
                    or "AI-suggested semantic classification; review required.",
                    status="NEEDS_USER_INPUT",
                    mapping_status="NEEDS_REVIEW",
                    is_verified=False,
                    requires_user_confirmation=True,
                )
        except Exception:
            return None
        return None

    @staticmethod
    def _resolve_semantic_value(
        *,
        semantic: str,
        profile: CandidateProfile | None,
        edu: Education | None,
        exp: Experience | None,
        prev_exp: Experience | None = None,
        skills_list: list[Skill] | None = None,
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
        if semantic in ("city", "state", "country", "address"):
            loc = profile.location if profile else ""
            parts = [p.strip() for p in loc.split(",") if p.strip()]
            val = ""
            if semantic == "city" and parts:
                val = parts[0]
            elif semantic == "state" and len(parts) >= 2:
                val = parts[1]
            elif semantic == "country" and len(parts) >= 3:
                val = parts[-1]
            elif semantic == "address":
                val = loc
            return (
                f"profile.{semantic}",
                val,
                [],
                f"Mapped to {semantic} from candidate location.",
            )
        if semantic == "postal_code":
            return ("profile.postal_code", "", [], "Postal code requires user input.")
        if semantic == "previous_company":
            fids = [str(x) for x in (prev_exp.source_fact_ids or [])] if prev_exp else []
            return (
                "experience.previous_organization",
                prev_exp.organization if prev_exp else "",
                fids,
                "Mapped to previous verified employer.",
            )
        if semantic == "skills":
            sk_names = [s.name for s in (skills_list or []) if s.name]
            sk_fids = [str(x) for s in (skills_list or []) for x in (s.source_fact_ids or [])]
            return (
                "profile.skills",
                ", ".join(sk_names[:12]),
                sk_fids,
                "Mapped to verified candidate skills.",
            )
        if semantic == "graduation_year":
            fids = [str(x) for x in (edu.source_fact_ids or [])] if edu else []
            grad = edu.graduation_date if edu else ""
            year = grad[:4] if grad and len(grad) >= 4 and grad[:4].isdigit() else grad
            return (
                "education.graduation_year",
                year,
                fids,
                "Mapped to verified graduation year.",
            )
        if semantic == "education":
            fids = [str(x) for x in (edu.source_fact_ids or [])] if edu else []
            summary_edu = f"{edu.degree} — {edu.institution}".strip(" —") if edu else ""
            return (
                "education.summary",
                summary_edu,
                fids,
                "Mapped to verified education.",
            )
        if semantic == "experience_years":
            return (
                "profile.experience_years",
                "",
                [],
                "Years of experience requires confirmation.",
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
