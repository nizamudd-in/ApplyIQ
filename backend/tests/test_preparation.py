import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.services.preparation_service as prep_mod
from app.core.config import get_settings


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Alex Rivera"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_one_click_prepare_application_and_autofill_result(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "oneclick@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Populate verified profile
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Alex Rivera",
            "phone": "+1-555-0101",
            "location": "Hyderabad",
            "links_json": {
                "linkedin": "https://linkedin.com/in/alex",
                "github": "https://github.com/alex",
            },
        },
    )
    sk_res = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    skill_fact_id = sk_res.json()["source_fact_ids"][0]

    proj_res = client.post(
        "/api/v1/profile/projects",
        headers=headers,
        json={"name": "JobPilot", "description": "Built FastAPI services."},
    )
    proj_fact_id = proj_res.json()["source_fact_ids"][0]

    # Route PreparationService's SessionLocal to the test SQLite engine
    TestSessionLocal = sessionmaker(
        bind=db_session.get_bind(), autocommit=False, autoflush=False, expire_on_commit=False
    )
    monkeypatch.setattr(prep_mod, "SessionLocal", TestSessionLocal)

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
            sys_msg = json["messages"][0]["content"]
            if "Extract structured job requirements" in sys_msg:
                payload = {
                    "title": "Software Engineering Intern",
                    "company": "Example Corp",
                    "location": "Hyderabad",
                    "employment_type": "Internship",
                    "responsibilities": ["Build backend APIs"],
                    "required_skills": ["Python"],
                    "preferred_skills": ["Docker"],
                    "education_requirements": [],
                    "experience_requirements": [],
                    "relevant_keywords": ["Python"],
                    "extraction_uncertainties": [],
                }
            elif "expert ATS resume editor" in sys_msg:
                payload = {
                    "summary": "Python engineer.",
                    "summary_fact_ids": [proj_fact_id],
                    "skills": [{"name": "Python", "source_fact_ids": [skill_fact_id]}],
                    "experiences": [],
                    "projects": [
                        {
                            "name": "JobPilot",
                            "description": "Built FastAPI services.",
                            "technologies": ["Python"],
                            "bullets": [
                                {
                                    "text": "Built FastAPI services in Python.",
                                    "source_fact_ids": [proj_fact_id],
                                    "edit_reason": "Matches backend role",
                                }
                            ],
                        }
                    ],
                    "education": [],
                    "certifications": [],
                    "unsupported_requirements": ["Docker"],
                }
            else:
                payload = {
                    "answer": "I built FastAPI services in Python and want to contribute to Example Corp.",
                    "confidence": 0.88,
                    "status": "READY_FOR_REVIEW",
                    "supporting_fact_ids": [proj_fact_id],
                    "missing_information": [],
                }

            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json_dumps(payload)}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                },
            )

    json_dumps = json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    prep_res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "http://localhost:5173/mock-job.html",
            "page_title": "Software Engineering Intern",
            "extracted_page_content": {
                "job_title": "Software Engineering Intern",
                "company_name": "Example Corp",
                "job_description": "Looking for Python intern. Docker is a plus.",
            },
            "application_fields": [
                {"field_id": "full_name", "tag": "input", "type": "text", "label": "Full Name"},
                {"field_id": "email", "tag": "input", "type": "email", "label": "Email"},
                {
                    "field_id": "why_role",
                    "tag": "textarea",
                    "type": "textarea",
                    "label": "Why this role?",
                },
                {
                    "field_id": "work_auth",
                    "tag": "select",
                    "type": "select",
                    "label": "Are you legally authorized to work?",
                },
                {
                    "field_id": "resume_file",
                    "tag": "input",
                    "type": "file",
                    "label": "Resume",
                    "is_file_input": True,
                },
            ],
        },
    )
    assert prep_res.status_code == 202
    prep_id = prep_res.json()["preparation_id"]

    # BackgroundTasks runs before TestClient returns
    status_res = client.get(f"/api/v1/automation/preparations/{prep_id}", headers=headers)
    assert status_res.status_code == 200
    data = status_res.json()
    assert data["status"] == "READY_TO_AUTOFILL"
    assert data["job"]["title"] == "Software Engineering Intern"
    assert data["tailored_resume"]["has_docx"] is True

    mappings = {m["field_id"]: m for m in data["field_mappings"]}
    assert mappings["full_name"]["proposed_value"] == "Alex Rivera"
    assert mappings["email"]["status"] == "READY"
    assert mappings["why_role"]["status"] == "READY"
    assert mappings["work_auth"]["status"] == "NEEDS_USER_INPUT"
    assert mappings["resume_file"]["status"] == "USER_ACTION_REQUIRED"

    # Record autofill result
    af_res = client.post(
        f"/api/v1/automation/preparations/{prep_id}/autofill-result",
        headers=headers,
        json={
            "filled": ["full_name", "email", "why_role"],
            "skipped": [],
            "failed": [],
            "needs_user_input": ["work_auth"],
            "resume_attachment": "USER_ACTION_REQUIRED",
            "submission_performed": False,
        },
    )
    assert af_res.status_code == 200
    assert af_res.json()["status"] == "REVIEW_REQUIRED"

    # Ownership isolation
    bob_token = _register(client, "prep_bob@example.com")
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    assert (
        client.get(f"/api/v1/automation/preparations/{prep_id}", headers=bob_headers).status_code
        == 404
    )


def test_preparation_idempotency_and_cancellation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "idem_cancel@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Prevent background task from advancing before cancel test by mocking run_preparation
    async def noop_run(*args, **kwargs):
        return None

    monkeypatch.setattr(prep_mod.PreparationService, "run_preparation", noop_run)

    req_body = {
        "page_url": "http://localhost:5173/mock-job.html",
        "page_title": "Intern",
        "idempotency_key": "idem-key-123",
        "extracted_page_content": {
            "job_title": "Intern",
            "company_name": "Acme",
            "job_description": "JD",
        },
        "application_fields": [],
    }
    first = client.post("/api/v1/automation/prepare-application", headers=headers, json=req_body)
    second = client.post("/api/v1/automation/prepare-application", headers=headers, json=req_body)
    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["preparation_id"] == second.json()["preparation_id"]

    cancel_res = client.post(
        f"/api/v1/automation/preparations/{first.json()['preparation_id']}/cancel",
        headers=headers,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"
