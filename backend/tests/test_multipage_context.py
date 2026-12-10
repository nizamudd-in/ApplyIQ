import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.services.preparation_service as prep_mod
from app.core.config import get_settings


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Context Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def _setup_test_prep_env(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    TestSessionLocal = sessionmaker(
        bind=db_session.get_bind(), autocommit=False, autoflush=False, expire_on_commit=False
    )
    monkeypatch.setattr(prep_mod, "SessionLocal", TestSessionLocal)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "sk-or-test-key")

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
                    "title": "Backend Intern",
                    "company": "Acme",
                    "location": "Remote",
                    "employment_type": "Internship",
                    "responsibilities": ["Build APIs"],
                    "required_skills": ["Python"],
                    "preferred_skills": [],
                    "education_requirements": [],
                    "experience_requirements": [],
                    "relevant_keywords": ["Python"],
                    "extraction_uncertainties": [],
                }
            elif "expert ATS resume editor" in sys_msg:
                payload = {
                    "summary": "Python engineer.",
                    "summary_fact_ids": [],
                    "skills": [],
                    "experiences": [],
                    "projects": [],
                    "education": [],
                    "certifications": [],
                    "unsupported_requirements": [],
                }
            else:
                payload = {
                    "answer": "",
                    "confidence": 0.0,
                    "status": "NEEDS_USER_INPUT",
                    "supporting_fact_ids": [],
                    "missing_information": ["job_specific_context"],
                }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json_dumps(payload)}}],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 20},
                },
            )

    json_dumps = json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)


def test_1_form_with_no_jd_uses_profile_only(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_test_prep_env(db_session, monkeypatch)
    token = _register(client, "nojd@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Alex Rivera", "phone": "+1-555-0100"},
    )

    res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://apply.example.com/form-only",
            "page_title": "Application Form",
            "extracted_page_content": {
                "job_title": "",
                "company_name": "",
                "job_description": "",
            },
            "application_fields": [
                {"field_id": "full_name", "tag": "input", "type": "text", "label": "Full Name"},
                {
                    "field_id": "work_auth",
                    "tag": "select",
                    "type": "select",
                    "label": "Work Authorization",
                },
            ],
        },
    )
    assert res.status_code == 202
    prep = client.get(
        f"/api/v1/automation/preparations/{res.json()['preparation_id']}", headers=headers
    ).json()
    assert prep["status"] == "READY_TO_AUTOFILL"
    assert prep["context_source"] == "PROFILE_ONLY"
    assert prep["preparation_mode"] == "PROFILE_ONLY"
    assert prep["has_jd"] is False
    assert prep["job"] is None
    assert prep["tailored_resume"] is None
    mappings = {m["field_id"]: m for m in prep["field_mappings"]}
    assert mappings["full_name"]["proposed_value"] == "Alex Rivera"
    assert mappings["work_auth"]["status"] == "NEEDS_USER_INPUT"


def test_2_and_3_and_5_jd_page_then_cross_domain_form_and_refresh(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_test_prep_env(db_session, monkeypatch)
    token = _register(client, "multipage@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "Python"})

    # Page 1: JD on company careers site
    ctx_res = client.post(
        "/api/v1/automation/contexts",
        headers=headers,
        json={
            "source_url": "https://careers.acme.com/jobs/101",
            "tab_key": "tab_42",
            "job_title": "Backend Intern",
            "company": "Acme",
            "job_description": "Build Python FastAPI services and PostgreSQL schemas for Acme.",
            "extraction_confidence": 0.9,
        },
    )
    assert ctx_res.status_code == 201
    ctx_id = ctx_res.json()["id"]
    assert ctx_res.json()["has_jd"] is True

    # Page 2: Cross-domain redirect to Greenhouse application form (no JD on form page)
    assoc_res = client.post(
        f"/api/v1/automation/contexts/{ctx_id}/associate",
        headers=headers,
        json={"application_url": "https://boards.greenhouse.io/acme/jobs/999", "tab_key": "tab_42"},
    )
    assert assoc_res.status_code == 200
    assert assoc_res.json()["context_source"] == "PREVIOUS_JOB_PAGE"

    # Simulate browser refresh on application page: resolve by tab_key + url
    resolved = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://boards.greenhouse.io/acme/jobs/999", "tab_key": "tab_42"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["has_jd"] is True
    assert resolved.json()["job_id"] == ctx_res.json()["job_id"]

    prep_res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://boards.greenhouse.io/acme/jobs/999",
            "context_id": ctx_id,
            "tab_key": "tab_42",
            "extracted_page_content": {"job_description": ""},
            "application_fields": [
                {"field_id": "email", "tag": "input", "type": "email", "label": "Email"}
            ],
        },
    )
    assert prep_res.status_code == 202
    prep = client.get(
        f"/api/v1/automation/preparations/{prep_res.json()['preparation_id']}", headers=headers
    ).json()
    assert prep["preparation_mode"] == "JOB_SPECIFIC"
    assert prep["context_source"] == "PREVIOUS_JOB_PAGE"
    assert prep["has_jd"] is True
    assert prep["job"]["title"] == "Backend Intern"


def test_4_direct_application_url_without_context_and_saved_job_match(client: TestClient) -> None:
    token = _register(client, "direct@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Direct unknown URL -> PROFILE_ONLY
    r1 = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://unknown.ats.test/apply/555"},
    )
    assert r1.status_code == 200
    assert r1.json()["context_source"] == "PROFILE_ONLY"
    assert r1.json()["has_jd"] is False

    # Saved job URL -> SAVED_JOB
    client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": "https://saved.ats.test/apply/777",
            "title": "Platform Engineer",
            "company": "SavedCo",
            "description": "A" * 80,
        },
    )
    r2 = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://saved.ats.test/apply/777"},
    )
    assert r2.status_code == 200
    assert r2.json()["context_source"] == "SAVED_JOB"
    assert r2.json()["has_jd"] is True


def test_6_multiple_tabs_isolated(client: TestClient) -> None:
    token = _register(client, "tabs@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/v1/automation/contexts",
        headers=headers,
        json={
            "source_url": "https://a.test/job1",
            "tab_key": "tab_1",
            "job_title": "Job One",
            "company": "Alpha",
            "job_description": "D" * 80,
        },
    )
    client.post(
        "/api/v1/automation/contexts",
        headers=headers,
        json={
            "source_url": "https://b.test/job2",
            "tab_key": "tab_2",
            "job_title": "Job Two",
            "company": "Beta",
            "job_description": "E" * 80,
        },
    )

    r1 = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://a.test/apply", "tab_key": "tab_1"},
    ).json()
    r2 = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://b.test/apply", "tab_key": "tab_2"},
    ).json()
    assert r1["job_title"] == "Job One"
    assert r2["job_title"] == "Job Two"


def test_7_expired_context_rejected_and_cleaned(client: TestClient, db_session: Session) -> None:
    from app.models.automation import ApplicationContext

    token = _register(client, "expired@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    ctx_res = client.post(
        "/api/v1/automation/contexts",
        headers=headers,
        json={
            "source_url": "https://exp.test/job",
            "tab_key": "tab_exp",
            "job_title": "Expired Role",
            "company": "ExpCo",
            "job_description": "F" * 80,
        },
    )
    ctx_id = ctx_res.json()["id"]

    # Expire it in DB
    from uuid import UUID

    row = db_session.get(ApplicationContext, UUID(ctx_id))
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()

    resolved = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={"url": "https://exp.test/apply", "context_id": ctx_id, "tab_key": "tab_exp"},
    ).json()
    assert resolved["expired"] is True
    assert resolved["context_source"] == "PROFILE_ONLY"
    assert resolved["has_jd"] is False

    cleaned = client.delete("/api/v1/automation/contexts/expired", headers=headers).json()
    assert cleaned["removed"] == 1


def test_8_unauthenticated_and_unauthorized_context_access(client: TestClient) -> None:
    assert (
        client.get(
            "/api/v1/automation/contexts/resolve", params={"url": "https://x.test"}
        ).status_code
        == 401
    )

    alice = _register(client, "ctx_alice@example.com")
    bob = _register(client, "ctx_bob@example.com")

    ctx_res = client.post(
        "/api/v1/automation/contexts",
        headers={"Authorization": f"Bearer {alice}"},
        json={
            "source_url": "https://alice.test/j",
            "job_title": "Alice Job",
            "job_description": "G" * 80,
        },
    )
    ctx_id = ctx_res.json()["id"]

    # Bob cannot associate or resolve Alice's context_id
    assert (
        client.post(
            f"/api/v1/automation/contexts/{ctx_id}/associate",
            headers={"Authorization": f"Bearer {bob}"},
            json={"application_url": "https://bob.test/apply"},
        ).status_code
        == 404
    )


def test_10_ambiguous_job_matching_falls_back_to_profile_only(client: TestClient) -> None:
    token = _register(client, "ambig@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for i in (1, 2):
        client.post(
            "/api/v1/jobs",
            headers=headers,
            json={
                "job_url": f"https://ambig.test/jobs/{i}",
                "title": "Software Engineer",
                "company": "SameCo",
                "description": "H" * 80,
            },
        )

    res = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={
            "url": "https://other.test/apply",
            "job_title": "Software Engineer",
            "company": "SameCo",
        },
    ).json()
    assert res["ambiguous"] is True
    assert res["context_source"] == "PROFILE_ONLY"
    assert res["has_jd"] is False
