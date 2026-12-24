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
    ("website_url", re.compile(r"\b(portfolio|personal\s*website|website\s*url|web\s*address|url)\b", re.I)),
    (
        "previous_company",
        re.compile(
            r"\b(previous\s*company|prior\s*company|former\s*employer|past\s*company)\b", re.I
        ),
    ),
    (
        "current_company",
        re.compile(
            r"\b(current\s*company|current\s*employer|present\s*company|employer)\b|^(?:(?!\b(?:previous|prior|former|past)\b).)*\bcompany(?:\s*name)?\b",
            re.I,
        ),
    ),
    (
        "current_job_title",
        re.compile(
            r"\b(current\s*(job\s*)?title|current\s*role|current\s*designation|job\s*title|role\s*title|position\s*title)\b",
            re.I,
        ),
    ),
    (
        "experience_description",
        re.compile(r"\b(role\s*description|work\s*summary|responsibilities)\b", re.I),
    ),
    (
        "currently_working",
        re.compile(
            r"\b(i\s*currently\s*work\s*here|currently\s*work(ing)?\s*here|presently\s*employed)\b",
            re.I,
        ),
    ),
    ("start_month", re.compile(r"\b(from\s*month|start\s*month)\b", re.I)),
    ("start_year", re.compile(r"\b(from\s*year|start\s*year)\b", re.I)),
    ("end_month", re.compile(r"\b(to\s*month|end\s*month)\b", re.I)),
    (
        "end_year",
        re.compile(r"\b(to\s*(?:\(actual\s*or\s*expected\)\s*)?year|end\s*year)\b", re.I),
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


class BatchFieldClassificationItem(BaseModel):
    field_id: str
    normalized_key: str = "UNMAPPED"
    confidence: float = 0.0
    reason: str = ""


class BatchAmbiguousFieldClassification(BaseModel):
    items: list[BatchFieldClassificationItem] = []


class BatchOptionResolutionItem(BaseModel):
    field_id: str
    matched_option: str = ""
    confidence: float = 0.0
    reason: str = ""


class BatchOptionResolution(BaseModel):
    items: list[BatchOptionResolutionItem] = []


class BatchQuestionAnswerItem(BaseModel):
    field_id: str
    answer: str = ""
    confidence: float = 0.0
    reason: str = ""


class BatchQuestionAnswer(BaseModel):
    items: list[BatchQuestionAnswerItem] = []


UNIQUE_PROFILE_KEYS: frozenset[str] = frozenset(
    {
        "salutation",
        "first_name",
        "last_name",
        "full_name",
        "email",
        "phone_country_code",
        "phone",
        "linkedin_url",
        "github_url",
        "website_url",
        "current_company",
        "current_job_title",
        "experience_description",
        "currently_working",
        "start_month",
        "start_year",
        "end_month",
        "end_year",
        "university",
        "degree",
        "field_of_study",
        "graduation_year",
        "experience_years",
        "postal_code",
        "city",
        "state",
        "country",
        "address",
    }
)

_AUTOCOMPLETE_SEMANTIC_MAP: dict[str, str] = {
    "given-name": "first_name",
    "family-name": "last_name",
    "name": "full_name",
    "email": "email",
    "tel": "phone",
    "tel-national": "phone",
    "tel-country-code": "phone_country_code",
    "postal-code": "postal_code",
    "street-address": "address",
    "address-line1": "address",
    "address-level2": "city",
    "address-level1": "state",
    "country": "country",
    "country-name": "country",
    "organization": "current_company",
    "organization-title": "current_job_title",
    "url": "website_url",
}


def _score_field_for_key(
    field: ApplicationFieldMetadata,
    semantic_name: str,
    pattern: re.Pattern[str],
    specificity_bonus: float = 0.0,
) -> float:
    """Compute weighted multi-signal match score for (field, semantic_key)."""
    if field.group_role == "salutation":
        return 1.5 if semantic_name == "salutation" else 0.0
    if field.group_role == "country_code":
        return 1.5 if semantic_name == "phone_country_code" else 0.0

    score = 0.0
    if field.label and pattern.search(field.label):
        score += 0.95
    ac = (field.autocomplete or "").strip().lower()
    if ac and _AUTOCOMPLETE_SEMANTIC_MAP.get(ac) == semantic_name:
        score += 0.90
    if field.placeholder and pattern.search(field.placeholder):
        score += 0.75
    if field.name and not GENERATED_ID_RE.match(field.name.strip()):
        cleaned_name = field.name.replace("_", " ").replace("-", " ")
        if pattern.search(cleaned_name):
            score += 0.70
    if field.nearby_text and pattern.search(field.nearby_text):
        score += 0.35
    return score + specificity_bonus if score > 0.0 else 0.0


def _hungarian_max_weight(weights: list[list[float]]) -> dict[int, int]:
    """Solve maximum-weight bipartite matching (rows -> cols) via Kuhn-Munkres.

    Returns {row_idx: col_idx} for positive-weight assignments.
    """
    n_rows = len(weights)
    n_cols = len(weights[0]) if n_rows else 0
    if n_rows == 0 or n_cols == 0:
        return {}

    n = max(n_rows, n_cols)
    max_w = max((w for row in weights for w in row), default=0.0)
    cost = [[max_w] * n for _ in range(n)]
    for i in range(n_rows):
        for j in range(n_cols):
            cost[i][j] = max_w - max(0.0, weights[i][j])

    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    result: dict[int, int] = {}
    for j in range(1, n + 1):
        i = p[j]
        if 1 <= i <= n_rows and 1 <= j <= n_cols and weights[i - 1][j - 1] > 0.0:
            result[i - 1] = j - 1
    return result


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


def _option_matches_list(proposed: str, options: list[str]) -> bool:
    if not proposed or not options:
        return True
    prop_low = proposed.strip().lower()
    if any(opt.strip().lower() == prop_low for opt in options):
        return True
    # Multi-value comma-separated check
    tokens = [t.strip().lower() for t in re.split(r"[,;\n]+", proposed) if t.strip()]
    opt_set = {opt.strip().lower() for opt in options}
    return bool(tokens) and all(t in opt_set for t in tokens)


def _derive_provenance(
    item: FieldMappingItem,
) -> Literal["VERIFIED", "INFERRED", "POLICY_BLOCKED", "UNMAPPED"]:
    if item.mapping_source == "policy_blocked":
        return "POLICY_BLOCKED"
    if item.mapping_source in ("ai_assisted", "ai_generated", "ai_option_resolver"):
        return "INFERRED"
    if item.is_verified or (
        item.mapping_source in ("deterministic", "verified_profile", "cover_letter_generator")
        and item.status == "READY"
    ):
        return "VERIFIED"
    return "UNMAPPED"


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
    item.provenance = _derive_provenance(item)
    return item


def _clean_semantic_text(field: ApplicationFieldMetadata) -> str:
    parts = [field.label, field.placeholder, field.autocomplete]
    if field.name and not GENERATED_ID_RE.match(field.name.strip()):
        parts.append(field.name.replace("_", " ").replace("-", " "))
    return " ".join(p for p in parts if p).strip()


_MONTH_NAMES: dict[str, str] = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}


def _parse_month_year(raw: str) -> tuple[str, str]:
    s = raw.strip()
    if not s:
        return "", ""
    m = re.match(r"^(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?$", s)
    if m:
        return m.group(2).zfill(2), m.group(1)
    m = re.match(r"^(\d{1,2})[-/](\d{4})$", s)
    if m:
        return m.group(1).zfill(2), m.group(2)
    m = re.match(r"^([a-zA-Z]+)\s+(\d{4})$", s)
    if m:
        mon = _MONTH_NAMES.get(m.group(1).lower(), "")
        return mon, m.group(2)
    m = re.search(r"\b(\d{4})\b", s)
    if m:
        return "", m.group(1)
    return "", ""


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
        edus = list(
            db.scalars(
                select(Education)
                .where(
                    Education.user_id == user_id,
                    Education.verification_status == VerificationStatus.VERIFIED,
                )
                .order_by(Education.created_at.desc())
            )
        )
        edu = edus[0] if edus else None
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

        # Global collision-free 1-to-1 assignment partitioned per repeated section entry
        unique_keys = list(UNIQUE_PROFILE_KEYS)
        pattern_by_key = dict(SEMANTIC_RULES)
        rule_bonus = {
            name: (len(SEMANTIC_RULES) - i) * 0.001
            for i, (name, _) in enumerate(SEMANTIC_RULES)
        }
        partitions: dict[tuple[str, int], list[tuple[int, list[float]]]] = {}
        for idx, f in enumerate(fields):
            if f.is_file_input or f.type == "file":
                continue
            s_text = " ".join(
                p for p in (_clean_semantic_text(f), f.nearby_text, f.section_heading) if p
            ).strip()
            if AnswerGenerationService.detect_sensitive_category(s_text) is not None:
                continue
            row_scores = [
                _score_field_for_key(
                    f, key, pattern_by_key[key], rule_bonus.get(key, 0.0)
                )
                if key in pattern_by_key
                else (
                    0.90
                    if _AUTOCOMPLETE_SEMANTIC_MAP.get((f.autocomplete or "").strip().lower())
                    == key
                    else 0.0
                )
                for key in unique_keys
            ]
            if any(s > 0.0 for s in row_scores):
                part_key = (f.section_kind or "", f.section_index or 0)
                partitions.setdefault(part_key, []).append((idx, row_scores))

        assigned_unique: dict[int, str] = {}
        for part_rows in partitions.values():
            eligible_indices = [r[0] for r in part_rows]
            weight_matrix = [r[1] for r in part_rows]
            matched = _hungarian_max_weight(weight_matrix)
            for row_i, col_j in matched.items():
                if weight_matrix[row_i][col_j] >= 0.45:
                    assigned_unique[eligible_indices[row_i]] = unique_keys[col_j]

        mappings: list[FieldMappingItem | None] = [None] * len(fields)
        ambiguous_indices: list[int] = []

        for idx, field in enumerate(fields):
            raw_semantic = FormMappingService.classify_field_semantics(field)
            if idx in assigned_unique:
                semantic = assigned_unique[idx]
            elif raw_semantic in UNIQUE_PROFILE_KEYS:
                # Prevent weaker colliding field from duplicating an already-assigned unique key
                semantic = "UNMAPPED"
            else:
                semantic = raw_semantic
            semantic_text = _clean_semantic_text(field)
            safety_text = " ".join(
                p for p in (semantic_text, field.nearby_text, field.section_heading) if p
            ).strip()

            # 1. File inputs -> user-driven attachment only
            if semantic == "cover_letter_file":
                mappings[idx] = (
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
                mappings[idx] = (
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

            # 2. Strict EEO / legal / criminal fields -> never guess or auto-answer
            sensitive_cat = AnswerGenerationService.detect_sensitive_category(safety_text)
            if sensitive_cat in ("demographic_or_eeo", "legal_declaration", "criminal_history"):
                mappings[idx] = (
                    FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field=f"sensitive:{sensitive_cat}",
                        candidate_field=f"sensitive:{sensitive_cat}",
                        proposed_value="",
                        confidence=1.0,
                        mapping_source="policy_blocked",
                        reason=f"Sensitive/legal declaration ({sensitive_cat}) requires explicit user input.",
                        status="NEEDS_USER_INPUT",
                        mapping_status="NEEDS_REVIEW",
                        is_verified=False,
                        requires_user_confirmation=True,
                    )
                )
                continue

            # 3. Salutation -> never map to first_name; ask user if unknown
            if semantic == "salutation":
                mappings[idx] = (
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
                edus=edus,
                experiences=experiences,
                section_kind=field.section_kind or "",
                section_index=field.section_index or 0,
                skills_list=skills_list,
                links=links,
                has_separate_country_code=has_separate_country_code,
            )
            if resolved is not None:
                cand_path, val, fact_ids, reason = resolved
                mappings[idx] = (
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
                mappings[idx] = (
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
                mappings[idx] = (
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

            # 7. Defer remaining ambiguous fields for single batched AI classification
            ambiguous_indices.append(idx)

        if ambiguous_indices:
            batch_items = await FormMappingService._ai_classify_ambiguous_fields_batch(
                db, user_id=user_id, fields=[fields[i] for i in ambiguous_indices]
            )
            for idx in ambiguous_indices:
                field = fields[idx]
                ai_item = batch_items.get(field.field_id)
                if ai_item is not None:
                    mappings[idx] = _with_evidence(field, ai_item)
                else:
                    mappings[idx] = _with_evidence(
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

        finalized = [
            _with_evidence(f, m)
            for f, m in zip(fields, mappings, strict=False)
            if m is not None
        ]

        # 8. Batched AI option-resolution fallback for dropdowns where deterministic option match missed
        unresolved_opt_pairs: list[tuple[ApplicationFieldMetadata, FieldMappingItem]] = []
        for f, m in zip(fields, finalized, strict=False):
            if (
                f.options
                and m.proposed_value
                and m.mapping_source != "policy_blocked"
                and m.status == "READY"
                and not _option_matches_list(m.proposed_value, f.options)
            ):
                unresolved_opt_pairs.append((f, m))

        if unresolved_opt_pairs:
            resolved_opts = await FormMappingService._ai_resolve_unmatched_options_batch(
                db, user_id=user_id, pairs=unresolved_opt_pairs
            )
            for m in finalized:
                if m.field_id in resolved_opts:
                    matched_opt, conf, reason = resolved_opts[m.field_id]
                    m.proposed_value = matched_opt
                    m.mapping_source = "ai_option_resolver"
                    m.provenance = "INFERRED"
                    m.confidence = min(0.8, conf)
                    m.confidence_label = _confidence_label(m.confidence)
                    m.mapping_status = "NEEDS_REVIEW"
                    m.reason = reason or f"Matched dropdown option '{matched_opt}' via AI; review required."

        # 9. Batched AI question-answering for all remaining unanswered non-EEO/non-legal fields
        has_profile_context = bool(profile or edus or experiences or skills_list)
        if has_profile_context:
            unanswered_pairs: list[tuple[ApplicationFieldMetadata, FieldMappingItem]] = []
            for f, m in zip(fields, finalized, strict=False):
                if (
                    m.mapping_source != "policy_blocked"
                    and m.semantic_field not in ("salutation", "resume_file", "cover_letter_file")
                    and not m.proposed_value
                    and f.label
                ):
                    unanswered_pairs.append((f, m))

            if unanswered_pairs:
                answered = await FormMappingService._ai_answer_questions_batch(
                    db,
                    user_id=user_id,
                    pairs=unanswered_pairs,
                    profile=profile,
                    edus=edus,
                    experiences=experiences,
                    skills_list=skills_list,
                )
                for f, m in zip(fields, finalized, strict=False):
                    if f.field_id in answered:
                        ans_val, conf, reason = answered[f.field_id]
                        if f.options:
                            is_multi = f.tag == "checkbox_group" or (
                                f.type == "checkbox" and len(f.options) > 1
                            )
                            ans_val = _match_options(ans_val, f.options, multi=is_multi)
                            if not _option_matches_list(ans_val, f.options):
                                continue
                        m.proposed_value = ans_val
                        m.mapping_source = "ai_generated"
                        m.provenance = "INFERRED"
                        m.confidence = min(0.85, conf)
                        m.confidence_label = _confidence_label(m.confidence)
                        m.status = "READY"
                        m.mapping_status = "MAPPED"
                        m.reason = reason or "Answered from verified candidate profile."

        return finalized

    @staticmethod
    async def _ai_answer_questions_batch(
        db: Session,
        *,
        user_id: UUID,
        pairs: list[tuple[ApplicationFieldMetadata, FieldMappingItem]],
        profile: CandidateProfile | None,
        edus: list[Education],
        experiences: list[Experience],
        skills_list: list[Skill],
    ) -> dict[str, tuple[str, float, str]]:
        edu_summary = "; ".join(
            f"{e.degree} {e.field_of_study} @ {e.institution} ({e.graduation_date})"
            for e in edus[:2]
        )
        exp_summary = "; ".join(
            f"{x.role} @ {x.organization} ({x.start_date}-{x.end_date})"
            for x in experiences[:3]
        )
        skills_summary = ", ".join(s.name for s in skills_list[:15] if s.name)
        profile_brief = (
            f"Name: {profile.full_name if profile else ''}; "
            f"Location: {profile.location if profile else ''}; "
            f"Education: {edu_summary}; "
            f"Experience: {exp_summary}; "
            f"Skills: {skills_summary}"
        )
        questions_payload = [
            {
                "field_id": f.field_id,
                "label": f.label,
                "section": f.section_heading,
                "control_type": f.control_type or f.type,
                "options": f.options[:30],
            }
            for f, _ in pairs[:20]
        ]
        try:
            res = await OpenRouterService.complete_structured(
                db=db,
                user_id=user_id,
                task="answer",
                system_prompt=(
                    "Provide a concise, practical answer for EVERY job application field using the candidate summary. "
                    "If `options` is non-empty, return ONLY exact string(s) from `options` (comma-separated if multi-select). "
                    "For open-ended or logistics questions (e.g. availability to join, notice period, years of study/experience), "
                    "draft a direct, honest suggested answer based on the candidate summary without placeholders like [Insert X] or TODO. "
                    'Return JSON: {"items": [{"field_id": "string", "answer": "string", "confidence": 0.0, "reason": "string"}]}.'
                ),
                user_prompt=f"Candidate:\n{profile_brief}\n\nFields:\n{questions_payload}",
                response_schema=BatchQuestionAnswer,
            )
            out: dict[str, tuple[str, float, str]] = {}
            for item in res.items:
                val = (item.answer or "").strip()
                if val and item.confidence >= 0.45:
                    out[item.field_id] = (val, item.confidence, item.reason)
            return out
        except Exception:
            return {}

    @staticmethod
    async def _ai_resolve_unmatched_options_batch(
        db: Session,
        *,
        user_id: UUID,
        pairs: list[tuple[ApplicationFieldMetadata, FieldMappingItem]],
    ) -> dict[str, tuple[str, float, str]]:
        payload = [
            {
                "field_id": f.field_id,
                "label": f.label,
                "candidate_value": m.proposed_value,
                "options": f.options[:40],
            }
            for f, m in pairs
        ]
        options_by_id = {f.field_id: set(f.options) for f, _ in pairs}
        try:
            res = await OpenRouterService.complete_structured(
                db=db,
                user_id=user_id,
                task="mapping",
                system_prompt=(
                    "Match each candidate_value to the single exact string from its options list. "
                    "Never invent an option not in the list. "
                    'Return JSON: {"items": [{"field_id": "string", "matched_option": "string", "confidence": 0.0, "reason": "string"}]}.'
                ),
                user_prompt=f"Option matching requests:\n{payload}",
                response_schema=BatchOptionResolution,
            )
            out: dict[str, tuple[str, float, str]] = {}
            for item in res.items:
                allowed = options_by_id.get(item.field_id, set())
                if item.matched_option in allowed and item.confidence >= 0.55:
                    out[item.field_id] = (item.matched_option, item.confidence, item.reason)
            return out
        except Exception:
            return {}

    @staticmethod
    async def _ai_classify_ambiguous_field(
        db: Session, *, user_id: UUID, field: ApplicationFieldMetadata
    ) -> FieldMappingItem | None:
        items = await FormMappingService._ai_classify_ambiguous_fields_batch(
            db, user_id=user_id, fields=[field]
        )
        return items.get(field.field_id)

    @staticmethod
    async def _ai_classify_ambiguous_fields_batch(
        db: Session, *, user_id: UUID, fields: list[ApplicationFieldMetadata]
    ) -> dict[str, FieldMappingItem]:
        """Classify all ambiguous form fields in a single batched structured LLM call."""
        hints: list[dict[str, str]] = []
        field_by_id: dict[str, ApplicationFieldMetadata] = {}
        for field in fields:
            hint = " ".join(
                p for p in (field.label, field.placeholder, field.nearby_text) if p
            ).strip()
            if not hint:
                continue
            field_by_id[field.field_id] = field
            hints.append(
                {
                    "field_id": field.field_id,
                    "label": field.label,
                    "placeholder": field.placeholder,
                    "section": field.section_heading,
                    "nearby_text": field.nearby_text,
                    "control_type": field.control_type or field.type,
                }
            )
        if not hints:
            return {}
        try:
            if len(hints) == 1:
                only_field = field_by_id[hints[0]["field_id"]]
                single_res = await OpenRouterService.complete_structured(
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
                        f"Label: {only_field.label}\nPlaceholder: {only_field.placeholder}\n"
                        f"Section: {only_field.section_heading}\nNearby text: {only_field.nearby_text}\n"
                        f"Control type: {only_field.control_type or only_field.type}"
                    ),
                    response_schema=AmbiguousFieldClassification,
                )
                if single_res.normalized_key != "UNMAPPED" and single_res.confidence >= 0.55:
                    return {
                        only_field.field_id: FieldMappingItem(
                            field_id=only_field.field_id,
                            label=only_field.label,
                            label_evidence=only_field.label_evidence,
                            semantic_field=single_res.normalized_key,
                            candidate_field=f"ai_suggested:{single_res.normalized_key}",
                            proposed_value="",
                            confidence=min(0.8, single_res.confidence),
                            mapping_source="ai_assisted",
                            reason=single_res.reason
                            or "AI-suggested semantic classification; review required.",
                            status="NEEDS_USER_INPUT",
                            mapping_status="NEEDS_REVIEW",
                            is_verified=False,
                            requires_user_confirmation=True,
                        )
                    }
                return {}

            ai_res = await OpenRouterService.complete_structured(
                db=db,
                user_id=user_id,
                task="mapping",
                system_prompt=(
                    "Classify each job application form field into one normalized key "
                    "(first_name, last_name, full_name, email, phone, country_code, "
                    "address, city, state, country, postal_code, linkedin_url, github_url, "
                    "portfolio_url, current_company, current_job_title, education, degree, "
                    "university, graduation_year, skills, experience_years, cover_letter, or UNMAPPED). "
                    "Never guess from generated IDs. "
                    'Return JSON: {"items": [{"field_id": "string", "normalized_key": "string", "confidence": 0.0, "reason": "string"}]}.'
                ),
                user_prompt=f"Fields:\n{hints}",
                response_schema=BatchAmbiguousFieldClassification,
            )
            results: dict[str, FieldMappingItem] = {}
            for item in ai_res.items:
                field = field_by_id.get(item.field_id)
                if not field:
                    continue
                if item.normalized_key != "UNMAPPED" and item.confidence >= 0.55:
                    results[item.field_id] = FieldMappingItem(
                        field_id=field.field_id,
                        label=field.label,
                        label_evidence=field.label_evidence,
                        semantic_field=item.normalized_key,
                        candidate_field=f"ai_suggested:{item.normalized_key}",
                        proposed_value="",
                        confidence=min(0.8, item.confidence),
                        mapping_source="ai_assisted",
                        reason=item.reason
                        or "AI-suggested semantic classification; review required.",
                        status="NEEDS_USER_INPUT",
                        mapping_status="NEEDS_REVIEW",
                        is_verified=False,
                        requires_user_confirmation=True,
                    )
            return results
        except Exception:
            return {}

    @staticmethod
    def _resolve_semantic_value(
        *,
        semantic: str,
        profile: CandidateProfile | None,
        edu: Education | None,
        exp: Experience | None,
        prev_exp: Experience | None = None,
        edus: list[Education] | None = None,
        experiences: list[Experience] | None = None,
        section_kind: str = "",
        section_index: int = 0,
        skills_list: list[Skill] | None = None,
        links: dict | None = None,
        has_separate_country_code: bool = False,
    ) -> tuple[str, str, list[str], str] | None:
        links = links or {}
        target_edu = (
            edus[section_index]
            if edus is not None and 0 <= section_index < len(edus)
            else (edu if section_index == 0 else None)
        )
        target_exp = (
            experiences[section_index]
            if experiences is not None and 0 <= section_index < len(experiences)
            else (exp if section_index == 0 else None)
        )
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
            fids = [str(x) for x in (target_edu.source_fact_ids or [])] if target_edu else []
            grad = target_edu.graduation_date if target_edu else ""
            year = grad[:4] if grad and len(grad) >= 4 and grad[:4].isdigit() else grad
            return (
                f"education[{section_index}].graduation_year" if section_index else "education.graduation_year",
                year,
                fids,
                "Mapped to verified graduation year.",
            )
        if semantic == "education":
            fids = [str(x) for x in (target_edu.source_fact_ids or [])] if target_edu else []
            summary_edu = f"{target_edu.degree} — {target_edu.institution}".strip(" —") if target_edu else ""
            return (
                f"education[{section_index}].summary" if section_index else "education.summary",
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
            fids = [str(x) for x in (target_exp.source_fact_ids or [])] if target_exp else []
            return (
                f"experience[{section_index}].organization" if section_index else "experience.organization",
                target_exp.organization if target_exp else "",
                fids,
                "Mapped to verified employer.",
            )
        if semantic == "current_job_title":
            fids = [str(x) for x in (target_exp.source_fact_ids or [])] if target_exp else []
            return (
                f"experience[{section_index}].role" if section_index else "experience.role",
                target_exp.role if target_exp else "",
                fids,
                "Mapped to verified job title.",
            )
        if semantic == "experience_description":
            fids = [str(x) for x in (target_exp.source_fact_ids or [])] if target_exp else []
            return (
                f"experience[{section_index}].description"
                if section_index
                else "experience.description",
                target_exp.description if target_exp else "",
                fids,
                "Mapped to verified role description.",
            )
        if semantic == "currently_working":
            if not target_exp:
                return None
            fids = [str(x) for x in (target_exp.source_fact_ids or [])]
            end_raw = (target_exp.end_date or "").strip().lower()
            is_cur = "true" if (not end_raw or end_raw in ("present", "current", "now")) else "false"
            return (
                f"experience[{section_index}].is_current"
                if section_index
                else "experience.is_current",
                is_cur,
                fids,
                "Mapped to current employment status.",
            )
        if semantic in ("start_month", "start_year", "end_month", "end_year"):
            is_edu = section_kind == "education"
            rec = target_edu if is_edu else target_exp
            if not rec:
                return None
            fids = [str(x) for x in (rec.source_fact_ids or [])]
            is_start = semantic.startswith("start_")
            raw_date = (rec.start_date if is_start else rec.end_date) or ""
            if not is_start and raw_date.strip().lower() in ("present", "current", "now"):
                return (
                    f"{'education' if is_edu else 'experience'}[{section_index}].{semantic}",
                    "",
                    fids,
                    "Current entry has no end date.",
                )
            month_val, year_val = _parse_month_year(raw_date)
            val = month_val if semantic.endswith("_month") else year_val
            prefix = "education" if is_edu else "experience"
            return (
                f"{prefix}[{section_index}].{semantic}" if section_index else f"{prefix}.{semantic}",
                val,
                fids,
                f"Mapped to verified {semantic.replace('_', ' ')}.",
            )
        if semantic == "university":
            fids = [str(x) for x in (target_edu.source_fact_ids or [])] if target_edu else []
            return (
                f"education[{section_index}].institution" if section_index else "education.institution",
                target_edu.institution if target_edu else "",
                fids,
                "Mapped to verified university/institution.",
            )
        if semantic == "degree":
            fids = [str(x) for x in (target_edu.source_fact_ids or [])] if target_edu else []
            return (
                f"education[{section_index}].degree" if section_index else "education.degree",
                target_edu.degree if target_edu else "",
                fids,
                "Mapped to verified degree.",
            )
        if semantic == "field_of_study":
            fids = [str(x) for x in (target_edu.source_fact_ids or [])] if target_edu else []
            return (
                f"education[{section_index}].field_of_study" if section_index else "education.field_of_study",
                target_edu.field_of_study if target_edu else "",
                fids,
                "Mapped to verified field of study.",
            )
        return None
