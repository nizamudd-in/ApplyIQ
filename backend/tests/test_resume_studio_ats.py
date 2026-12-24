import fitz
from fastapi.testclient import TestClient

from app.services.ats_analysis_service import ATS_DISCLAIMER, ATSAnalysisService
from app.services.latex_resume_service import LatexResumeService
from app.services.resume_tailoring_service import build_resume_filename


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Studio Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def _make_sample_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    page.insert_text((50, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_multitemplate_latex_layout_customization_and_escaping() -> None:
    header = {
        "full_name": "Alex Rivera",
        "email": "alex@example.com",
        "phone": "+1-555-0100",
        "linkedin": "https://linkedin.com/in/alex",
    }
    content = {
        "summary": r"Backend engineer \write18{rm -rf /} experienced in Python & FastAPI.",
        "skills": [{"name": "Python"}, {"name": "FastAPI"}],
        "experiences": [
            {
                "organization": "Acme Corp",
                "role": "Software Engineer",
                "start_date": "2023",
                "end_date": "Present",
                "bullets": [{"text": "Reduced p95 latency by 40%."}],
            }
        ],
        "projects": [],
        "education": [],
        "certifications": [],
        "layout": {
            "paper_size": "a4",
            "font_size_pt": 10,
            "font_family": "sans",
            "margin_in": 0.45,
            "line_spacing": 1.1,
            "section_order": ["skills", "experience", "summary", "education", "projects", "certifications"],
            "hidden_sections": ["summary"],
        },
    }

    for tpl in ("jakes_resume", "modern_ats", "classic_executive"):
        tex = LatexResumeService.render_tex(header=header, content=content, template_name=tpl)
        assert r"\documentclass[a4paper,10pt]{article}" in tex
        assert "margin=0.45in" in tex
        assert r"\setstretch{1.10}" in tex
        # Hidden section omitted; escaped injection never raw
        assert r"\section{Summary}" not in tex
        assert r"\write18{" not in tex
        # Skills appears before Experience per section_order
        assert tex.index(r"\section{Technical Skills}") < tex.index(r"\section{Experience}")


def test_deterministic_ats_analysis_with_pdf_and_date_checks() -> None:
    content = {
        "header": {
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "phone": "+1-555-0100",
            "linkedin": "https://linkedin.com/in/alex",
        },
        "summary": "Backend Engineer specializing in Python and FastAPI.",
        "skills": [{"name": "Python"}, {"name": "FastAPI"}, {"name": "PostgreSQL"}],
        "experiences": [
            {
                "organization": "Acme",
                "role": "Engineer",
                "start_date": "2025",
                "end_date": "2022",  # Inverted date range!
                "bullets": [{"text": "Built FastAPI microservices and PostgreSQL schemas."}],
            }
        ],
        "education": [
            {"institution": "State Univ", "degree": "BS", "field_of_study": "CS", "graduation_date": "2022"}
        ],
        "projects": [],
        "certifications": [],
    }
    pdf_bytes = _make_sample_pdf_bytes(
        "Alex Rivera\nalex@example.com\nBackend Engineer Python FastAPI PostgreSQL Acme"
    )
    report = ATSAnalysisService.analyze(
        content=content,
        job_description="Looking for a Python FastAPI engineer. Docker preferred.",
        required_skills=["Python", "FastAPI", "Kubernetes"],
        preferred_skills=["Docker"],
        pdf_bytes=pdf_bytes,
    )

    assert report["disclaimer"] == ATS_DISCLAIMER
    assert "Python" in report["required_skills_matched"]
    assert "Kubernetes" in report["required_skills_missing"]
    assert "Docker" in report["preferred_skills_missing"]
    assert report["contact_ok"] is True
    assert report["dates_ok"] is False
    assert len(report["date_issues"]) == 1
    assert report["pdf_checks"]["pdf_valid"] is True
    assert report["pdf_checks"]["page_size"] == "A4"
    assert report["pdf_checks"]["fonts_embedded"] is True
    assert report["pdf_checks"]["reading_order_ok"] is True


def test_studio_edit_versioning_ats_endpoint_and_access_control(client: TestClient) -> None:
    alice = _register(client, "studio_alice@example.com")
    bob = _register(client, "studio_bob@example.com")
    alice_headers = {"Authorization": f"Bearer {alice}"}
    bob_headers = {"Authorization": f"Bearer {bob}"}

    client.put(
        "/api/v1/profile",
        headers=alice_headers,
        json={"full_name": "Alice Studio", "email": "alice@example.com", "phone": "+1-555-0199"},
    )
    sk = client.post("/api/v1/profile/skills", headers=alice_headers, json={"name": "Python"})
    sk_fact_id = sk.json()["source_fact_ids"][0]
    exp = client.post(
        "/api/v1/profile/experiences",
        headers=alice_headers,
        json={
            "organization": "Acme",
            "role": "Backend Engineer",
            "start_date": "2023",
            "end_date": "Present",
            "description": "Built Python APIs.",
        },
    )
    exp_fact_id = exp.json()["source_fact_ids"][0]

    gen = client.post(
        "/api/v1/resumes/generate",
        headers=alice_headers,
        json={"template": "modern_ats", "layout": {"paper_size": "a4", "font_family": "sans"}},
    )
    assert gen.status_code == 200
    v1 = gen.json()
    rid = v1["id"]
    assert v1["version"] == 1
    assert v1["template"] == "modern_ats"
    assert "baseline" in v1["content_json"]
    assert "ats_analysis" in v1["validation_report_json"]

    # Edit & save as new version (v2) with an ungrounded claim flagged
    edited_content = dict(v1["content_json"])
    edited_content["summary"] = "Manually edited summary"
    edited_content["summary_fact_ids"] = []
    edited_content["skills"] = [
        {"name": "Python", "source_fact_ids": [sk_fact_id]},
        {"name": "UnverifiedClaim", "source_fact_ids": []},
    ]
    edited_content["experiences"] = [
        {
            "organization": "Acme",
            "role": "Backend Engineer",
            "start_date": "2023",
            "end_date": "Present",
            "bullets": [{"text": "Built Python APIs.", "source_fact_ids": [exp_fact_id], "edit_reason": ""}],
        }
    ]

    upd = client.put(
        f"/api/v1/resumes/generated/{rid}",
        headers=alice_headers,
        json={
            "template": "classic_executive",
            "content_json": edited_content,
            "save_as_new_version": True,
            "job_description": "Python FastAPI engineer",
        },
    )
    assert upd.status_code == 200
    v2 = upd.json()
    assert v2["id"] != rid
    assert v2["version"] == 2
    assert v2["template"] == "classic_executive"
    assert len(v2["validation_report_json"]["claims_needing_review"]) >= 2

    # ATS analyze endpoint
    ats_res = client.post(
        f"/api/v1/resumes/generated/{v2['id']}/ats-analyze",
        headers=alice_headers,
        json={"job_description": "Need Python and Docker", "required_skills": ["Python", "Docker"]},
    )
    assert ats_res.status_code == 200
    ats_data = ats_res.json()
    assert "Python" in ats_data["required_skills_matched"]
    assert "Docker" in ats_data["required_skills_missing"]

    # Cross-user access control: Bob cannot edit or analyze Alice's resume
    bob_upd = client.put(
        f"/api/v1/resumes/generated/{rid}",
        headers=bob_headers,
        json={"content_json": edited_content},
    )
    assert bob_upd.status_code == 404
    bob_ats = client.post(
        f"/api/v1/resumes/generated/{rid}/ats-analyze",
        headers=bob_headers,
        json={"job_description": "Python"},
    )
    assert bob_ats.status_code == 404


def test_resume_download_filename_uses_company_and_post(client: TestClient) -> None:
    assert (
        build_resume_filename("Acme Corp.", "Senior Backend Engineer (Python)", 2, "pdf")
        == "Acme_Corp_Senior_Backend_Engineer_Python_v2.pdf"
    )
    assert build_resume_filename("", "Data Analyst", 1, "docx") == "Data_Analyst_v1.docx"
    assert build_resume_filename("Stripe", "", 1, "tex") == "Stripe_Resume_v1.tex"
    assert build_resume_filename("", "", 1, "pdf") == "Resume_v1.pdf"

    token = _register(client, "fname_test@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Alex", "email": "alex@example.com", "phone": "555-0100"},
    )
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "Python"})

    gen = client.post(
        "/api/v1/resumes/generate",
        headers=headers,
        json={
            "job_title": "Staff Backend Engineer",
            "company": "TargetCo Inc.",
            "template": "jakes_resume",
        },
    )
    assert gen.status_code == 200
    data = gen.json()
    assert data["job_title"] == "Staff Backend Engineer"
    assert data["company"] == "TargetCo Inc."

    dl = client.get(f"/api/v1/resumes/generated/{data['id']}/download?format=docx", headers=headers)
    assert dl.status_code == 200
    cd = dl.headers.get("content-disposition", "")
    assert "TargetCo_Inc_Staff_Backend_Engineer_v1.docx" in cd


def test_ats_90_plus_scoring_synonyms_and_grounded_optimizer() -> None:
    from app.schemas.tailored_resume import GroundedSkill, TailoredResumeContent
    from app.services.resume_tailoring_service import ResumeTailoringService

    raw_content = TailoredResumeContent(
        summary="",
        summary_fact_ids=[],
        skills=[GroundedSkill(name="Python", source_fact_ids=["f1"])],
    )
    context = {
        "skills": [
            {"name": "Python", "fact_ids": ["f1"]},
            {"name": "PostgreSQL", "fact_ids": ["f2"]},
            {"name": "Kubernetes", "fact_ids": ["f3"]},
            {"name": "FastAPI", "fact_ids": ["f4"]},
        ],
        "experiences": [
            {
                "role": "Backend Engineer",
                "organization": "Acme Corp",
                "start_date": "2022",
                "end_date": "Present",
                "fact_ids": ["f5"],
            }
        ],
    }
    jd = (
        "We are looking for a passionate candidate with strong communication skills "
        "to join our fast paced team. Required: Python, Postgres, K8s, FastAPI."
    )
    optimized = ResumeTailoringService._optimize_grounded_ats_content(
        raw_content,
        context=context,
        job_description=jd,
        required_skills=["Python", "Postgres", "K8s", "FastAPI"],
        preferred_skills=[],
    )
    skill_names = {s.name for s in optimized.skills}
    assert {"Python", "PostgreSQL", "Kubernetes", "FastAPI"} <= skill_names
    assert optimized.summary != ""
    assert len(optimized.summary_fact_ids) >= 1

    content_dict = optimized.model_dump()
    content_dict["header"] = {
        "full_name": "Alex Rivera",
        "email": "alex@example.com",
        "phone": "+1-555-0100",
        "linkedin": "https://linkedin.com/in/alex",
    }
    content_dict["experiences"] = [
        {
            "organization": "Acme Corp",
            "role": "Backend Engineer",
            "start_date": "2022",
            "end_date": "Present",
            "bullets": [{"text": "Built FastAPI services backed by PostgreSQL and Kubernetes."}],
        }
    ]
    content_dict["education"] = [
        {"institution": "State Univ", "degree": "BS", "field_of_study": "CS", "graduation_date": "2021"}
    ]
    pdf_bytes = _make_sample_pdf_bytes(
        "Alex Rivera alex@example.com Backend Engineer Python FastAPI PostgreSQL Kubernetes Acme Corp"
    )
    report = ATSAnalysisService.analyze(
        content=content_dict,
        job_description=jd,
        required_skills=["Python", "Postgres", "K8s", "FastAPI"],
        pdf_bytes=pdf_bytes,
    )
    assert report["ats_score"] >= 90
    assert report["ats_ready_90_plus"] is True
    assert report["required_skills_missing"] == []
