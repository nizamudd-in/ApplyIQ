import io
import json

import docx
import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.schemas.tailored_resume import GroundedSkill, TailoredResumeContent
from app.services.resume_tailoring_service import ResumeTailoringService


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Tailor Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_claim_validator_strips_ungrounded_claims() -> None:
    content = TailoredResumeContent(
        summary="Python engineer",
        summary_fact_ids=["valid-fact-1"],
        skills=[
            GroundedSkill(name="Python", source_fact_ids=["valid-fact-1"]),
            GroundedSkill(name="HallucinatedSkill", source_fact_ids=["fake-fact-999"]),
            GroundedSkill(name="NoEvidenceSkill", source_fact_ids=[]),
        ],
    )
    filtered, report = ResumeTailoringService.validate_and_filter_claims(content, {"valid-fact-1"})
    assert report["valid"] is False
    assert len(report["ungrounded_claims_stripped"]) == 2
    assert [s.name for s in filtered.skills] == ["Python"]


def test_tailor_resume_versioning_docx_download_and_ownership(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "tailor@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Add verified profile facts
    sk_res = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    assert sk_res.status_code == 201
    skill_fact_id = sk_res.json()["source_fact_ids"][0]

    exp_res = client.post(
        "/api/v1/profile/experiences",
        headers=headers,
        json={
            "organization": "Acme Corp",
            "role": "Backend Engineer",
            "start_date": "2023",
            "end_date": "2025",
            "description": "Built FastAPI services.",
        },
    )
    assert exp_res.status_code == 201
    exp_fact_id = exp_res.json()["source_fact_ids"][0]

    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": "https://example.com/jobs/456",
            "title": "Senior Python Engineer",
            "company": "TargetCo",
            "description": "Need Python and FastAPI experience.",
        },
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            payload = {
                "summary": "Backend Engineer experienced in Python and FastAPI.",
                "summary_fact_ids": [exp_fact_id],
                "skills": [
                    {"name": "Python", "source_fact_ids": [skill_fact_id]},
                    {"name": "InventedK8s", "source_fact_ids": ["nonexistent-id"]},
                ],
                "experiences": [
                    {
                        "organization": "Acme Corp",
                        "role": "Backend Engineer",
                        "start_date": "2023",
                        "end_date": "2025",
                        "bullets": [
                            {
                                "text": "Engineered FastAPI microservices at Acme Corp.",
                                "source_fact_ids": [exp_fact_id],
                                "edit_reason": "Aligned with backend JD",
                            }
                        ],
                    }
                ],
                "projects": [],
                "education": [],
                "certifications": [],
                "unsupported_requirements": ["Kubernetes"],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json_dumps(payload)}}],
                    "usage": {"prompt_tokens": 200, "completion_tokens": 110},
                },
            )

    json_dumps = json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    tailor_res = client.post(
        "/api/v1/ai/tailor-resume",
        headers=headers,
        json={"job_id": job_id},
    )
    assert tailor_res.status_code == 200
    tr = tailor_res.json()
    assert tr["version"] == 1
    assert tr["has_docx"] is True
    assert [s["name"] for s in tr["content_json"]["skills"]] == ["Python"]
    assert len(tr["validation_report_json"]["ungrounded_claims_stripped"]) == 1

    # Download DOCX and verify readable with python-docx
    dl_res = client.get(
        f"/api/v1/tailored-resumes/{tr['id']}/download?format=docx", headers=headers
    )
    assert dl_res.status_code == 200
    doc = docx.Document(io.BytesIO(dl_res.content))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Acme Corp" in full_text
    assert "Python" in full_text
    assert "InventedK8s" not in full_text

    # Regenerate increments version to 2
    regen_res = client.post(f"/api/v1/tailored-resumes/{tr['id']}/regenerate", headers=headers)
    assert regen_res.status_code == 200
    assert regen_res.json()["version"] == 2

    # Ownership isolation
    bob_token = _register(client, "tailor_bob@example.com")
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    assert (
        client.get(f"/api/v1/tailored-resumes/{tr['id']}", headers=bob_headers).status_code == 404
    )
    assert (
        client.get(f"/api/v1/tailored-resumes/{tr['id']}/download", headers=bob_headers).status_code
        == 404
    )
