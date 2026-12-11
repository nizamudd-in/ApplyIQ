from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.services.preparation_service as prep_mod


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Cover Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def _seed_verified_skill(client: TestClient, headers: dict[str, str]) -> None:
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Cover Tester", "email": "cover@example.com", "location": "Hyderabad"},
    )
    sk = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    assert sk.status_code == 201
    client.post(
        "/api/v1/profile/verify",
        headers=headers,
        json={"entity_type": "skill", "entity_id": sk.json()["id"], "status": "VERIFIED"},
    )


def test_cover_letter_auto_generated_for_form_textarea_and_file_input(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(prep_mod, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    token = _register(client, "cl_form@example.com")
    other_token = _register(client, "cl_other@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    _seed_verified_skill(client, headers)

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
        return schema(answer="", status="NEEDS_USER_INPUT", missing_reason="N/A")

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )

    res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://boards.greenhouse.io/acme/jobs/101",
            "page_title": "Backend Engineer",
            "extracted_page_content": {
                "job_title": "Backend Engineer",
                "company_name": "Acme",
                "job_description": (
                    "Responsibilities: Build Python FastAPI APIs. Requirements: 2+ years Python."
                ),
            },
            "application_fields": [
                {
                    "field_id": "cl_text",
                    "tag": "textarea",
                    "type": "textarea",
                    "label": "Cover Letter",
                    "required": False,
                },
                {
                    "field_id": "cl_file",
                    "tag": "input",
                    "type": "file",
                    "label": "Upload Cover Letter",
                    "is_file_input": True,
                },
            ],
            "idempotency_key": "cl-form-1",
        },
    )
    assert res.status_code == 202
    prep_id = res.json()["preparation_id"]

    poll = client.get(f"/api/v1/automation/preparations/{prep_id}", headers=headers)
    assert poll.status_code == 200
    body = poll.json()
    assert body["cover_letter"] is not None
    assert body["cover_letter"]["generated_reason"] == "form_detected"
    assert "Python" in body["cover_letter"]["text"]

    by_id = {m["field_id"]: m for m in body["field_mappings"]}
    assert by_id["cl_text"]["semantic_field"] == "cover_letter"
    assert by_id["cl_text"]["status"] == "READY"
    assert by_id["cl_text"]["proposed_value"] == body["cover_letter"]["text"]
    assert by_id["cl_file"]["semantic_field"] == "cover_letter_file"
    assert by_id["cl_file"]["status"] == "USER_ACTION_REQUIRED"

    if body["cover_letter"]["has_pdf"]:
        dl = client.get(
            f"/api/v1/automation/preparations/{prep_id}/cover-letter/download",
            headers=headers,
        )
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"
        assert dl.content[:4] == b"%PDF"

        # Cross-user download blocked
        dl_other = client.get(
            f"/api/v1/automation/preparations/{prep_id}/cover-letter/download",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert dl_other.status_code == 404


def test_cover_letter_generated_when_user_selects_option(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(prep_mod, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    token = _register(client, "cl_opt@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    _seed_verified_skill(client, headers)

    res = client.post(
        "/api/v1/automation/prepare-application",
        headers=headers,
        json={
            "page_url": "https://apply.example.com/profile-only",
            "page_title": "Application",
            "extracted_page_content": {"job_title": "Application", "job_description": ""},
            "application_fields": [
                {"field_id": "email", "tag": "input", "type": "email", "label": "Email"}
            ],
            "user_preferences": {"include_cover_letter": True},
            "idempotency_key": "cl-user-selected-1",
        },
    )
    assert res.status_code == 202
    poll = client.get(
        f"/api/v1/automation/preparations/{res.json()['preparation_id']}", headers=headers
    )
    body = poll.json()
    assert body["cover_letter"] is not None
    assert body["cover_letter"]["generated_reason"] == "user_selected"
    assert "Python" in body["cover_letter"]["text"]
