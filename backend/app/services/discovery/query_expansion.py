from app.schemas.discovery import EmploymentType, ExperienceLevel

# Curated role-family synonyms to expand a single primary role into high-signal titles.
ROLE_TAXONOMY: dict[str, list[str]] = {
    "ai engineer": [
        "AI/ML Engineer",
        "Machine Learning Engineer",
        "Generative AI Engineer",
        "LLM Engineer",
        "Applied AI Engineer",
        "AI Developer",
    ],
    "ai/ml engineer": [
        "AI Engineer",
        "Machine Learning Engineer",
        "Generative AI Engineer",
        "Applied AI Engineer",
        "LLM Engineer",
    ],
    "machine learning engineer": [
        "ML Engineer",
        "AI/ML Engineer",
        "AI Engineer",
        "Applied Scientist",
        "Deep Learning Engineer",
    ],
    "generative ai engineer": [
        "LLM Engineer",
        "AI Engineer",
        "Applied AI Engineer",
        "AI/ML Engineer",
        "Prompt & AI Systems Engineer",
    ],
    "data scientist": [
        "Applied Data Scientist",
        "Machine Learning Scientist",
        "Quantitative Analyst",
        "Data Science Engineer",
        "ML Data Analyst",
    ],
    "data analyst": [
        "Business Data Analyst",
        "Product Data Analyst",
        "Analytics Engineer",
        "BI Analyst",
        "Junior Data Analyst",
    ],
    "software engineer": [
        "Software Developer",
        "SDE",
        "Application Engineer",
        "Backend Software Engineer",
        "Full Stack Engineer",
    ],
    "backend engineer": [
        "Backend Software Engineer",
        "Backend Developer",
        "API Engineer",
        "Platform Engineer",
        "Python Backend Engineer",
    ],
    "frontend engineer": [
        "Frontend Developer",
        "UI Engineer",
        "React Developer",
        "Web Frontend Engineer",
        "TypeScript Frontend Engineer",
    ],
    "full stack engineer": [
        "Full Stack Developer",
        "Software Engineer",
        "Product Engineer",
        "Full Stack Web Developer",
    ],
    "devops engineer": [
        "Site Reliability Engineer",
        "Platform Engineer",
        "Cloud DevOps Engineer",
        "Infrastructure Engineer",
    ],
    "cloud engineer": [
        "Cloud Infrastructure Engineer",
        "DevOps Engineer",
        "Platform Engineer",
        "Site Reliability Engineer",
    ],
    "product manager": [
        "Associate Product Manager",
        "Technical Product Manager",
        "AI Product Manager",
        "Product Owner",
    ],
    "qa engineer": [
        "QA Automation Engineer",
        "SDET",
        "Software Engineer in Test",
        "Quality Assurance Engineer",
    ],
    "mobile engineer": [
        "Mobile App Developer",
        "React Native Developer",
        "Flutter Developer",
        "iOS/Android Engineer",
    ],
}

MAX_ACTIVE_TERMS = 6


def _normalize_term(term: str) -> str:
    return " ".join(term.strip().split())


def _canonical_key(term: str) -> str:
    return _normalize_term(term).lower()


def _fallback_variations(primary_role: str) -> list[str]:
    clean = _normalize_term(primary_role)
    lower = clean.lower()
    variations: list[str] = []
    if "engineer" in lower:
        variations.append(clean.replace("Engineer", "Developer").replace("engineer", "Developer"))
    elif "developer" in lower:
        variations.append(clean.replace("Developer", "Engineer").replace("developer", "Engineer"))
    if "ai" in lower.split():
        variations.append(f"Applied {clean}")
        variations.append(f"Generative {clean}")
    return [_normalize_term(v) for v in variations if _normalize_term(v)]


def expand_search_queries(
    *,
    primary_role: str,
    experience_level: ExperienceLevel = "any",
    employment_type: EmploymentType = "any",
    excluded_terms: list[str] | None = None,
    custom_terms: list[str] | None = None,
    max_terms: int = MAX_ACTIVE_TERMS,
) -> tuple[list[str], list[str]]:
    """Expand a primary role into relevant, deduplicated job-title variations.

    Returns (generated_terms, active_terms).
    """
    base = _normalize_term(primary_role)
    if not base:
        return [], []

    excluded_keys = {_canonical_key(t) for t in (excluded_terms or []) if _normalize_term(t)}

    raw_candidates: list[str] = [base]
    key = _canonical_key(base)

    # Exact taxonomy hit or substring match
    matched_synonyms: list[str] = []
    if key in ROLE_TAXONOMY:
        matched_synonyms = list(ROLE_TAXONOMY[key])
    else:
        for tax_key, syns in ROLE_TAXONOMY.items():
            if tax_key in key or key in tax_key:
                matched_synonyms.extend(syns)
                break

    if not matched_synonyms:
        matched_synonyms = _fallback_variations(base)

    # Experience / employment modifiers
    if experience_level == "internship" or employment_type == "internship":
        if "intern" not in key:
            raw_candidates.append(f"{base} Intern")
            raw_candidates.append(f"Junior {base}")
    elif experience_level == "entry":
        if not any(tok in key for tok in ("junior", "entry", "associate")):
            raw_candidates.append(f"Junior {base}")
            raw_candidates.append(f"Associate {base}")
    elif experience_level == "senior" and "senior" not in key and "staff" not in key:
        raw_candidates.append(f"Senior {base}")

    raw_candidates.extend(matched_synonyms)

    # Deduplicate generated terms while preserving order
    generated_terms: list[str] = []
    seen_gen: set[str] = set()
    for term in raw_candidates:
        norm = _normalize_term(term)
        ck = _canonical_key(norm)
        if norm and ck not in seen_gen:
            seen_gen.add(ck)
            generated_terms.append(norm)

    # Build active terms: generated (minus excluded) + custom terms (minus excluded), bounded
    active_terms: list[str] = []
    seen_active: set[str] = set()

    for term in generated_terms:
        ck = _canonical_key(term)
        if ck in excluded_keys or ck in seen_active:
            continue
        seen_active.add(ck)
        active_terms.append(term)

    for term in custom_terms or []:
        norm = _normalize_term(term)
        ck = _canonical_key(norm)
        if not norm or ck in excluded_keys or ck in seen_active:
            continue
        seen_active.add(ck)
        active_terms.append(norm)

    return generated_terms, active_terms[:max_terms]
