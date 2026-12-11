from typing import Any

import app.services.preparation_service as prep_mod
import pytest
from app.schemas.automation import ExtractedPageContentPayload
from app.services.jd_extraction_service import JdExtractionService
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Extraction Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_separated_status_concepts_and_profile_only_never_ready_to_autofill(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(prep_mod, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    token = _register(client, "status1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Page with NO JD and NO form fields -> must be NOT_FOUND, PROFILE_ONLY, NOT_DETECTED
    res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://apply.example.com/empty",
            "page_title": "Application",
            "extracted_page_content": {
                "job_title": "Application",
                "job_description": "",
                "jd_status": "NOT_FOUND",
            },
            "application_fields": [],
            "idempotency_key": "sep-status-1",
        },
    )
    assert res.status_code == 202
    prep_id = res.json()["preparation_id"]
    poll = client.get(f"/api/v1/automation/preparations/{prep_id}", headers=headers)
    assert poll.status_code == 200
    body = poll.json()
    assert body["jd_status"] == "NOT_FOUND"
    assert body["analysis_status"] == "SKIPPED_NO_JD"
    assert body["prep_status"] == "PROFILE_ONLY"
    assert body["form_status"] == "NOT_DETECTED"


def test_cross_domain_recovery_and_mismatch_protection(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(prep_mod, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    token = _register(client, "recover1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Seed verified profile fact so tailoring works
    prof = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    assert prof.status_code == 201
    client.post(
        "/api/v1/profile/verify",
        headers=headers,
        json={"entity_type": "skill", "entity_id": prof.json()["id"], "status": "VERIFIED"},
    )

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        if schema.__name__ == "JobAnalysisExtraction":
            return schema(
                required_skills=["Python"],
                preferred_skills=[],
                responsibilities=["Build APIs"],
                requirements=["Python"],
            )
        if schema.__name__ == "TailoredResumeContent":
            return schema(summary="Python Engineer", skills=[], experiences=[], projects=[])
        return schema(answer="", status="NEEDS_USER_INPUT", missing_reason="Not in profile")

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )

    # 2. Save JD context on Job Details page
    ctx_res = client.post(
        "/api/v1/automation/contexts",
        headers=headers,
        json={
            "source_url": "https://linkedin.com/jobs/view/42",
            "tab_key": "tab_42",
            "job_title": "Backend Python Engineer",
            "company": "Acme Corp",
            "job_description": (
                "Responsibilities: Build Python FastAPI backend services. "
                "Requirements: 2+ years Python."
            ),
            "extraction_source": "platform_adapter",
            "extraction_confidence": 0.9,
        },
    )
    assert ctx_res.status_code == 201
    ctx_id = ctx_res.json()["id"]

    # 3. Navigate cross-domain to Greenhouse application page with NO JD on form page
    prep_res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://boards.greenhouse.io/acmecorp/jobs/42",
            "page_title": "Apply for Backend Python Engineer",
            "context_id": ctx_id,
            "tab_key": "tab_42",
            "extracted_page_content": {
                "job_title": "Backend Python Engineer",
                "company_name": "Acme Corp",
                "job_description": "",
                "jd_status": "NOT_FOUND",
            },
            "application_fields": [
                {
                    "field_id": "email",
                    "tag": "input",
                    "type": "email",
                    "label": "Email",
                    "required": True,
                }
            ],
            "idempotency_key": "recover-cross-domain-1",
        },
    )
    assert prep_res.status_code == 202
    poll = client.get(
        f"/api/v1/automation/preparations/{prep_res.json()['preparation_id']}",
        headers=headers,
    )
    body = poll.json()
    assert body["jd_status"] == "RECOVERED"
    assert body["context_source"] == "PREVIOUS_JOB_PAGE"
    assert body["analysis_status"] == "COMPLETED"
    assert body["form_status"] == "READY_TO_AUTOFILL"

    # 4. Different tab with a DIFFERENT company must NOT recover Acme Corp's context
    mismatch = client.get(
        "/api/v1/automation/contexts/resolve",
        headers=headers,
        params={
            "url": "https://jobs.lever.co/othercompany/999",
            "tab_key": "tab_99",
            "job_title": "Frontend Designer",
            "company": "OtherCompany",
        },
    )
    assert mismatch.status_code == 200
    assert mismatch.json()["has_jd"] is False


@pytest.mark.asyncio
async def test_ai_extraction_enrichment_preserves_raw_and_never_invents(
    db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = ExtractedPageContentPayload(
        job_title="AI Engineer",
        company_name="",
        job_description=(
            "Build Python LLM pipelines for customer support. Requires SQL and FastAPI."
        ),
        jd_status="PARTIAL",
        completeness_score=0.4,
    )
    assert JdExtractionService.needs_ai_enrichment(payload) is True

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        return schema(
            job_title="AI Engineer",
            company_name="",
            responsibilities=["Build Python LLM pipelines for customer support"],
            required_skills=["Python", "SQL", "FastAPI"],
            missing_fields=["company_name", "salary"],
            evidence={"required_skills": "Requires SQL and FastAPI"},
        )

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )
    normalized, ai_used = await JdExtractionService.enrich_if_needed(
        db_session,
        user_id=db_session.info.get("uid") or __import__("uuid").uuid4(),
        payload=payload,
    )
    assert ai_used is True
    assert normalized["required_skills"] == ["Python", "SQL", "FastAPI"]
    assert "salary" in normalized["missing_fields"]
