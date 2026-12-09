import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Answer Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_sensitive_questions_blocked_and_marked_needs_user_input(client: TestClient) -> None:
    token = _register(client, "sensitive@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for q in (
        "Are you legally authorized to work in the United States?",
        "Will you require visa sponsorship now or in the future?",
        "What are your salary expectations?",
    ):
        res = client.post("/api/v1/ai/generate-answer", headers=headers, json={"question": q})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "NEEDS_USER_INPUT"
        assert data["answer"] == ""
        assert len(data["missing_information"]) >= 1


def test_deterministic_profile_and_ai_pending_then_approved_reuse(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "ans_flow@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Update profile with LinkedIn & add verified project
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Alex Rivera",
            "phone": "+1-555-0199",
            "links_json": {"linkedin": "https://linkedin.com/in/alexrivera"},
        },
    )
    proj_res = client.post(
        "/api/v1/profile/projects",
        headers=headers,
        json={"name": "JobPilot", "description": "Built an ATS resume engine in Python."},
    )
    assert proj_res.status_code == 201
    proj_fact_id = proj_res.json()["source_fact_ids"][0]

    # Deterministic profile resolution (no AI call needed)
    li_res = client.post(
        "/api/v1/ai/generate-answer",
        headers=headers,
        json={"question": "LinkedIn Profile URL"},
    )
    assert li_res.status_code == 200
    assert li_res.json()["answer"] == "https://linkedin.com/in/alexrivera"
    assert li_res.json()["source_type"] == "verified_profile:linkedin"

    # AI-generated answer for open-ended question -> saved as PENDING
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")
    ai_calls = 0

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            nonlocal ai_calls
            ai_calls += 1
            payload = {
                "answer": "I built JobPilot in Python to automate ATS resume preparation.",
                "confidence": 0.9,
                "status": "READY_FOR_REVIEW",
                "supporting_fact_ids": [proj_fact_id],
                "missing_information": [],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json_dumps(payload)}}],
                    "usage": {"prompt_tokens": 90, "completion_tokens": 30},
                },
            )

    json_dumps = json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    gen_res = client.post(
        "/api/v1/ai/generate-answer",
        headers=headers,
        json={"question": "Tell us about a relevant Python project you built."},
    )
    assert gen_res.status_code == 200
    ans = gen_res.json()
    assert ans["status"] == "PENDING"
    assert ans["requires_user_confirmation"] is True
    assert ai_calls == 1

    # Approve the answer
    upd_res = client.put(
        f"/api/v1/answers/{ans['id']}",
        headers=headers,
        json={"answer": "I built JobPilot in Python to prepare ATS resumes.", "status": "APPROVED"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["status"] == "APPROVED"

    # Asking the same question again reuses approved saved answer without calling AI
    reuse_res = client.post(
        "/api/v1/ai/generate-answer",
        headers=headers,
        json={"question": "Tell us about a relevant Python project you built."},
    )
    assert reuse_res.status_code == 200
    assert reuse_res.json()["source_type"] == "approved_saved_answer"
    assert ai_calls == 1
