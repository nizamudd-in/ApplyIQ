import subprocess

import fitz
import pytest
from fastapi.testclient import TestClient

from app.services.latex_resume_service import (
    LatexCompilationError,
    LatexResumeService,
    escape_latex,
)


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "LaTeX Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_latex_special_character_escaping_and_unicode() -> None:
    raw = r"C++ & Python_3: 100% #1 $50 ~ ^ {test} \path"
    escaped = escape_latex(raw)
    assert r"\&" in escaped
    assert r"\_" in escaped
    assert r"\%" in escaped
    assert r"\#" in escaped
    assert r"\$" in escaped
    assert r"\textasciitilde{}" in escaped
    assert r"\textasciicircum{}" in escaped
    assert r"\{" in escaped and r"\}" in escaped
    assert r"\textbackslash{}" in escaped

    tex = LatexResumeService.render_tex(
        header={
            "full_name": "José García-Müller",
            "email": "jose@example.com",
            "phone": "+1-555-0100",
            "linkedin": "https://linkedin.com/in/jose_gm",
        },
        content={
            "skills": [{"name": "C++ & Python_3"}],
            "experiences": [
                {
                    "organization": "Acme & Co.",
                    "role": "Backend Engineer",
                    "start_date": "2024",
                    "end_date": "Present",
                    "bullets": [{"text": "Reduced latency by 35% & saved $10k."}],
                }
            ],
            "projects": [],
            "education": [],
            "certifications": [],
        },
    )
    assert "Jake Ryan" not in tex
    assert "Southwestern University" not in tex
    assert "License : MIT" in tex
    assert "José García-Müller" in tex
    assert r"\section{Projects}" not in tex


def test_real_latex_compiler_one_page_and_two_page_pdf_extraction() -> None:
    if LatexResumeService.resolve_compiler() is None:
        pytest.skip("No LaTeX compiler installed in environment")

    # 1-page resume
    tex_1p = LatexResumeService.render_tex(
        header={
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "phone": "+1-555-0199",
            "linkedin": "https://linkedin.com/in/alex",
            "github": "https://github.com/alex",
        },
        content={
            "education": [
                {
                    "institution": "State Institute of Technology",
                    "degree": "B.Tech",
                    "field_of_study": "Computer Science",
                    "graduation_date": "May 2026",
                }
            ],
            "experiences": [
                {
                    "organization": "Acme Cloud",
                    "role": "Software Engineering Intern",
                    "start_date": "May 2025",
                    "end_date": "Aug 2025",
                    "bullets": [{"text": "Built FastAPI services and PostgreSQL migrations."}],
                }
            ],
            "projects": [
                {
                    "name": "ApplyIQ",
                    "technologies": ["Python", "FastAPI", "React"],
                    "bullets": [{"text": "Implemented grounded LaTeX resume generation."}],
                }
            ],
            "skills": [{"name": "Python"}, {"name": "FastAPI"}, {"name": "PostgreSQL"}],
        },
    )
    pdf_bytes, report = LatexResumeService.compile_pdf(tex_1p)
    assert report["pdf_valid"] is True
    assert report["page_count"] == 1
    assert report["ats_text_extractable"] is True

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        text = "\n".join(p.get_text("text") for p in doc)
    assert "Alex Rivera" in text
    assert "Acme Cloud" in text
    assert "ApplyIQ" in text

    # 2-page resume when content is extensive
    many_exps = [
        {
            "organization": f"Company {i}",
            "role": "Senior Engineer",
            "start_date": "2020",
            "end_date": "2025",
            "bullets": [
                {
                    "text": f"Led distributed systems architecture project {i}.{j} with high throughput."
                }
                for j in range(5)
            ],
        }
        for i in range(8)
    ]
    tex_2p = LatexResumeService.render_tex(
        header={"full_name": "Alex Rivera", "email": "alex@example.com"},
        content={"experiences": many_exps, "skills": [{"name": "Python"}]},
    )
    _, report_2p = LatexResumeService.compile_pdf(tex_2p)
    assert report_2p["page_count"] >= 2


def test_latex_timeout_and_failure_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="pdflatex", timeout=1)

    monkeypatch.setattr(subprocess, "run", fake_timeout)
    with pytest.raises(LatexCompilationError, match="timed out"):
        LatexResumeService.compile_pdf(
            r"\documentclass{article}\begin{document}x\end{document}", timeout_seconds=1
        )


def test_generate_resume_endpoints_pdf_tex_source_and_ownership(client: TestClient) -> None:
    if LatexResumeService.resolve_compiler() is None:
        pytest.skip("No LaTeX compiler installed in environment")

    alice = _register(client, "latex_alice@example.com")
    bob = _register(client, "latex_bob@example.com")
    headers = {"Authorization": f"Bearer {alice}"}

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Alice Candidate", "email": "alice@example.com", "phone": "+1-555-0123"},
    )
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "Python"})
    client.post(
        "/api/v1/profile/experiences",
        headers=headers,
        json={
            "organization": "Acme Corp",
            "role": "Backend Engineer",
            "start_date": "2024",
            "end_date": "Present",
            "description": "Developed FastAPI microservices & PostgreSQL schemas.",
        },
    )

    # Generate general-purpose resume (no JD required)
    gen_res = client.post(
        "/api/v1/resumes/generate",
        headers=headers,
        json={"template": "jakes_resume"},
    )
    assert gen_res.status_code == 200
    data = gen_res.json()
    rid = data["id"]
    assert data["has_tex"] is True
    assert data["has_pdf"] is True
    assert data["validation_report_json"]["layout_validation"]["page_count"] == 1

    # Download PDF and inspect with PyMuPDF
    pdf_res = client.get(f"/api/v1/resumes/generated/{rid}/download?format=pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    with fitz.open(stream=pdf_res.content, filetype="pdf") as doc:
        assert "Alice Candidate" in doc[0].get_text("text")

    # Get editable LaTeX source
    src_res = client.get(f"/api/v1/resumes/generated/{rid}/source", headers=headers)
    assert src_res.status_code == 200
    assert r"\documentclass[letterpaper,11pt]{article}" in src_res.json()["tex_source"]

    # Ownership isolation
    bob_headers = {"Authorization": f"Bearer {bob}"}
    assert client.get(f"/api/v1/resumes/generated/{rid}", headers=bob_headers).status_code == 404
    assert (
        client.get(f"/api/v1/resumes/generated/{rid}/source", headers=bob_headers).status_code
        == 404
    )
    assert client.delete(f"/api/v1/resumes/generated/{rid}", headers=bob_headers).status_code == 404

    # Alice can delete her generated resume
    assert client.delete(f"/api/v1/resumes/generated/{rid}", headers=headers).status_code == 204
