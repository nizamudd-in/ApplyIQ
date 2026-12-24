import re
from datetime import datetime
from typing import Any

import fitz  # PyMuPDF

from app.services.latex_resume_service import LatexResumeService

ATS_DISCLAIMER = (
    "Deterministic local ATS checks only — does not predict or guarantee "
    "any specific employer's proprietary ATS decision."
)

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "its", "of", "on", "or", "our", "that", "the", "their", "this",
    "to", "we", "will", "with", "you", "your", "work", "team", "role", "ability",
    "experience", "years", "year", "strong", "using", "build", "building", "including",
    "such", "other", "all", "must", "should", "can", "into", "across", "within",
    "more", "than", "also", "who", "what", "when", "where", "how", "about", "well",
    "new", "high", "level", "good", "great", "plus", "preferred", "required",
    "responsibilities", "requirements", "qualifications", "company", "position",
    "looking", "seeking", "candidate", "candidates", "apply", "applying", "join",
    "help", "make", "best", "world", "people", "global", "leading", "fast", "paced",
    "environment", "ideal", "passionate", "excellent", "communication", "written",
    "verbal", "interpersonal", "problem", "solving", "detail", "oriented", "self",
    "motivated", "collaborate", "collaboration", "cross", "functional", "stakeholders",
    "deliver", "delivering", "ensure", "support", "supporting", "develop", "developing",
    "manage", "managing", "create", "creating", "maintain", "maintaining", "design",
    "designing", "implement", "implementing", "understanding", "knowledge", "proficiency",
    "proficient", "familiarity", "minimum", "equivalent", "related", "field", "degree",
    "bachelor", "bachelors", "master", "masters", "benefits", "salary", "equal",
    "opportunity", "employer", "hybrid", "remote", "onsite", "full", "time", "part",
    "day", "days", "week", "based", "location", "please", "note", "etc", "need",
    "needs", "needed", "working", "worked", "proven", "track", "record", "demonstrated",
}

SKILL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "k8s": ("kubernetes",),
    "kubernetes": ("k8s",),
    "postgres": ("postgresql",),
    "postgresql": ("postgres",),
    "js": ("javascript",),
    "javascript": ("js",),
    "ts": ("typescript",),
    "typescript": ("ts",),
    "py": ("python",),
    "python": ("py",),
    "node": ("node.js", "nodejs"),
    "node.js": ("nodejs", "node"),
    "nodejs": ("node.js", "node"),
    "react": ("reactjs", "react.js"),
    "reactjs": ("react", "react.js"),
    "next.js": ("nextjs",),
    "nextjs": ("next.js",),
    "ci/cd": ("cicd", "ci cd"),
    "cicd": ("ci/cd", "ci cd"),
    "ml": ("machine learning",),
    "machine learning": ("ml",),
    "ai": ("artificial intelligence",),
    "artificial intelligence": ("ai",),
    "aws": ("amazon web services",),
    "amazon web services": ("aws",),
    "gcp": ("google cloud", "google cloud platform"),
    "google cloud": ("gcp",),
    "sklearn": ("scikit-learn",),
    "scikit-learn": ("sklearn",),
    "tf": ("tensorflow",),
    "tensorflow": ("tf",),
}


def term_matches_text(term: str, text_lower: str) -> bool:
    t = term.strip().lower()
    if not t or not text_lower:
        return False
    variants = [t, *SKILL_SYNONYMS.get(t, ())]
    if len(t) >= 4 and t.endswith("s") and not t.endswith("ss"):
        variants.append(t[:-1])
    elif len(t) >= 4 and not t.endswith("s"):
        variants.append(f"{t}s")
    for v in variants:
        if re.search(rf"(?<!\w){re.escape(v)}(?!\w)", text_lower):
            return True
    return False

STANDARD_HEADINGS = {
    "summary": "Summary",
    "education": "Education",
    "experience": "Experience",
    "projects": "Projects",
    "skills": "Technical Skills",
    "certifications": "Certifications",
}

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _tokenize_terms(text: str) -> list[str]:
    if not text:
        return []
    raw_tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9+#./_-]*", text.lower())
    cleaned: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        tok = tok.strip(".,;:()[]{}")
        if len(tok) < 2 or tok in STOPWORDS or tok.isdigit():
            continue
        if tok not in seen:
            seen.add(tok)
            cleaned.append(tok)
    return cleaned


def _parse_year_month(date_str: str) -> tuple[int, int] | None:
    s = (date_str or "").strip().lower()
    if not s:
        return None
    if s in ("present", "current", "now", "ongoing"):
        now = datetime.utcnow()
        return (now.year, now.month)
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", s)
    if not year_match:
        return None
    year = int(year_match.group(1))
    month = 1
    for m_name, m_num in MONTH_MAP.items():
        if re.search(rf"\b{m_name}\b", s):
            month = m_num
            break
    return (year, month)


def _extract_jd_skill_lists(
    job_description: str,
    required_skills: list[str] | None = None,
    preferred_skills: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    req = [s.strip() for s in (required_skills or []) if s and s.strip()]
    pref = [s.strip() for s in (preferred_skills or []) if s and s.strip()]
    if req or pref or not job_description:
        return req, pref

    # Deterministic fallback: split JD lines into required vs preferred sections
    current_bucket = "required"
    for line in job_description.splitlines():
        low = line.strip().lower()
        if not low:
            continue
        if any(h in low for h in ("preferred", "nice to have", "bonus", "plus")):
            current_bucket = "preferred"
            continue
        if any(h in low for h in ("required", "requirements", "must have", "qualifications")):
            current_bucket = "required"
            continue
        tokens = _tokenize_terms(line)[:6]
        if current_bucket == "preferred":
            for t in tokens:
                if t not in pref and t not in req:
                    pref.append(t)
        else:
            for t in tokens:
                if t not in req:
                    req.append(t)
    return req[:20], pref[:15]


def _collect_section_texts(content: dict[str, Any]) -> dict[str, str]:
    header = content.get("header") or {}
    summary = str(content.get("summary") or "")
    skills = " ".join(str(s.get("name") or "") for s in (content.get("skills") or []))

    exp_parts: list[str] = []
    for e in content.get("experiences") or []:
        exp_parts.append(f"{e.get('role', '')} {e.get('organization', '')}")
        for b in e.get("bullets") or []:
            exp_parts.append(str(b.get("text") or ""))

    proj_parts: list[str] = []
    for p in content.get("projects") or []:
        techs = " ".join(str(t) for t in (p.get("technologies") or []))
        proj_parts.append(f"{p.get('name', '')} {p.get('description', '')} {techs}")
        for b in p.get("bullets") or []:
            proj_parts.append(str(b.get("text") or ""))

    edu_parts = [
        f"{ed.get('institution', '')} {ed.get('degree', '')} {ed.get('field_of_study', '')}"
        for ed in (content.get("education") or [])
    ]
    cert_parts = [
        f"{c.get('name', '')} {c.get('issuer', '')}"
        for c in (content.get("certifications") or [])
    ]

    return {
        "header": " ".join(str(header.get(k) or "") for k in ("full_name", "email", "phone", "location", "linkedin", "github", "website")),
        "summary": summary,
        "skills": skills,
        "experience": " ".join(exp_parts),
        "projects": " ".join(proj_parts),
        "education": " ".join(edu_parts),
        "certifications": " ".join(cert_parts),
    }


class ATSAnalysisService:
    @staticmethod
    def analyze(
        *,
        content: dict[str, Any],
        job_description: str = "",
        required_skills: list[str] | None = None,
        preferred_skills: list[str] | None = None,
        pdf_bytes: bytes | None = None,
    ) -> dict[str, Any]:
        section_texts = _collect_section_texts(content)
        full_resume_text = " ".join(section_texts.values()).lower()

        # 1. PDF inspection (text extraction, font embedding, page length, reading order)
        pdf_report: dict[str, Any] = {
            "pdf_available": pdf_bytes is not None,
            "pdf_valid": False,
            "ats_text_extractable": False,
            "fonts_embedded": False,
            "fonts": [],
            "page_count": 0,
            "page_size": "N/A",
            "page_overflow": False,
            "reading_order_ok": True,
        }
        pdf_text = ""
        if pdf_bytes:
            pdf_report = {
                **pdf_report,
                **LatexResumeService.validate_pdf(pdf_bytes),
                "pdf_available": True,
            }
            with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
                pdf_text = "\n".join(page.get_text("text") for page in doc).lower()
                # Reading order check: verify blocks are ordered top-to-bottom per page
                reading_ok = True
                for page in doc:
                    blocks = page.get_text("blocks")
                    last_y = -1.0
                    for b in blocks:
                        y0 = float(b[1])
                        if y0 + 25.0 < last_y:
                            reading_ok = False
                            break
                        last_y = max(last_y, y0)
                pdf_report["reading_order_ok"] = reading_ok

        searchable_text = f"{full_resume_text}\n{pdf_text}".strip()

        # 2. Keyword matching with section evidence
        jd_keywords = _tokenize_terms(job_description)[:40]
        matched_keywords: list[dict[str, Any]] = []
        missing_keywords: list[str] = []
        for kw in jd_keywords:
            evidence = [
                sec
                for sec, txt in section_texts.items()
                if term_matches_text(kw, txt.lower())
            ]
            if evidence or term_matches_text(kw, searchable_text):
                matched_keywords.append({"keyword": kw, "evidence_sections": evidence or ["pdf"]})
            else:
                missing_keywords.append(kw)

        # 3. Required vs preferred skills
        req_list, pref_list = _extract_jd_skill_lists(
            job_description, required_skills=required_skills, preferred_skills=preferred_skills
        )
        req_matched: list[str] = []
        req_missing: list[str] = []
        for sk in req_list:
            if term_matches_text(sk, searchable_text):
                req_matched.append(sk)
            else:
                req_missing.append(sk)

        pref_matched: list[str] = []
        pref_missing: list[str] = []
        for sk in pref_list:
            if term_matches_text(sk, searchable_text):
                pref_matched.append(sk)
            else:
                pref_missing.append(sk)

        # 4. Standard section headings check
        layout = content.get("layout") or {}
        hidden_sections = set(layout.get("hidden_sections") or [])
        present_headings = [
            STANDARD_HEADINGS[k]
            for k in ("summary", "education", "experience", "projects", "skills", "certifications")
            if k not in hidden_sections and section_texts.get(k, "").strip()
        ]
        headings_ok = len(present_headings) >= 2

        # 5. Contact info check
        header = content.get("header") or {}
        has_name = bool(str(header.get("full_name") or "").strip())
        has_email = bool(re.search(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(header.get("email") or "")))
        has_phone = bool(str(header.get("phone") or "").strip())
        has_link = any(str(header.get(k) or "").strip() for k in ("linkedin", "github", "website"))
        contact_ok = has_name and has_email and (has_phone or has_link)

        # 6. Date consistency check
        date_issues: list[str] = []
        for idx, exp in enumerate(content.get("experiences") or [], start=1):
            s_raw = str(exp.get("start_date") or "").strip()
            e_raw = str(exp.get("end_date") or "").strip()
            if not s_raw:
                date_issues.append(f"Experience #{idx} ({exp.get('role', 'Role')}) is missing a start date.")
                continue
            s_ym = _parse_year_month(s_raw)
            e_ym = _parse_year_month(e_raw) if e_raw else None
            if s_ym and e_ym and s_ym > e_ym:
                date_issues.append(
                    f"Experience #{idx} ({exp.get('role', 'Role')}) has start date after end date ({s_raw} > {e_raw})."
                )
        for idx, edu in enumerate(content.get("education") or [], start=1):
            g_raw = str(edu.get("graduation_date") or "").strip()
            if not g_raw:
                date_issues.append(f"Education #{idx} ({edu.get('institution', 'School')}) is missing a graduation date.")

        dates_ok = len(date_issues) == 0

        # Deterministic composite summary (informational only)
        checks = [
            {"name": "Standard section headings", "passed": headings_ok, "detail": f"Found {len(present_headings)} standard sections"},
            {"name": "Contact information", "passed": contact_ok, "detail": "Name, email, and phone/link verified" if contact_ok else "Missing name, valid email, or phone/profile link"},
            {"name": "Date consistency", "passed": dates_ok, "detail": "All experience/education dates consistent" if dates_ok else "; ".join(date_issues)},
            {"name": "Reading order", "passed": bool(pdf_report.get("reading_order_ok", True)), "detail": "Single-column top-to-bottom order"},
            {"name": "PDF text extraction", "passed": bool(pdf_report.get("ats_text_extractable")) if pdf_bytes else True, "detail": f"{pdf_report.get('extracted_char_count', 0)} chars extracted" if pdf_bytes else "Pending PDF compilation"},
            {"name": "Font embedding", "passed": bool(pdf_report.get("fonts_embedded")) if pdf_bytes else True, "detail": f"{len(pdf_report.get('fonts', []))} embedded fonts" if pdf_bytes else "Pending PDF compilation"},
            {"name": "Page length", "passed": not bool(pdf_report.get("page_overflow")), "detail": f"{pdf_report.get('page_count', 0)} page(s)" if pdf_bytes else "Pending PDF compilation"},
        ]

        kw_total = len(jd_keywords)
        kw_match_pct = round((len(matched_keywords) / kw_total) * 100) if kw_total else 100

        # Composite 0-100 ATS readiness score (60 pts structural/PDF + 40 pts content/keyword)
        check_weights = [10, 10, 10, 10, 8, 6, 6]
        structural_score = sum(
            w for chk, w in zip(checks, check_weights) if chk["passed"]
        )

        if kw_total > 0 or req_list:
            req_pct = (len(req_matched) / len(req_list) * 100) if req_list else kw_match_pct
            kw_component = (kw_match_pct * 0.5 + req_pct * 0.5) if req_list else kw_match_pct
            content_score = round((kw_component / 100.0) * 40.0)
        else:
            has_summary = bool(section_texts.get("summary", "").strip())
            skill_count = len(content.get("skills") or [])
            has_exp_or_proj = bool((content.get("experiences") or []) or (content.get("projects") or []))
            has_edu = bool(content.get("education") or [])
            content_score = (
                (10 if has_summary else 0)
                + (10 if skill_count >= 5 else round((skill_count / 5.0) * 10))
                + (12 if has_exp_or_proj else 0)
                + (8 if has_edu else 0)
            )

        ats_score = max(0, min(100, int(round(structural_score + content_score))))
        ats_ready_90_plus = ats_score >= 90

        recommendations: list[str] = []
        for chk in checks:
            if not chk["passed"]:
                recommendations.append(f"Fix {chk['name']}: {chk['detail']}")
        if req_missing:
            recommendations.append(
                f"Add supported evidence for missing required skills if applicable: {', '.join(req_missing[:5])}"
            )
        elif missing_keywords and ats_score < 90:
            recommendations.append(
                f"Consider weaving in relevant JD terms where accurate: {', '.join(missing_keywords[:5])}"
            )

        return {
            "disclaimer": ATS_DISCLAIMER,
            "ats_score": ats_score,
            "ats_ready_90_plus": ats_ready_90_plus,
            "ats_recommendations": recommendations,
            "keyword_match_percent": kw_match_pct,
            "matched_keywords": matched_keywords,
            "missing_keywords": missing_keywords,
            "required_skills_matched": req_matched,
            "required_skills_missing": req_missing,
            "preferred_skills_matched": pref_matched,
            "preferred_skills_missing": pref_missing,
            "present_headings": present_headings,
            "contact_ok": contact_ok,
            "dates_ok": dates_ok,
            "date_issues": date_issues,
            "pdf_checks": pdf_report,
            "checks": checks,
        }
