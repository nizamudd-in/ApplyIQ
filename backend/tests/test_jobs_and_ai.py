import json

import httpx
import pytest
from app.core.config import get_settings
from app.services.job_service import normalize_job_url
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Job Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_url_normalization_and_job_deduplication(client: TestClient) -> None:
    assert (
        normalize_job_url("HTTPS://Example.com/jobs/123/?utm_source=linkedin#apply")
        == "https://example.com/jobs/123"
    )

    token = _register(client, "job_norm@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": "https://example.com/jobs/123?utm_source=x",
            "title": "Backend Engineer",
            "company": "Acme",
            "description": "Short JD",
        },
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": "https://example.com/jobs/123/",
            "title": "Backend Engineer",
            "company": "Acme",
            "description": "Longer updated job description with Python and FastAPI.",
        },
    )
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert "Longer updated" in second.json()["description"]

    # Ownership isolation
    bob_token = _register(client, "job_bob@example.com")
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    assert client.get(f"/api/v1/jobs/{first.json()['id']}", headers=bob_headers).status_code == 404


def test_analyze_job_with_mocked_openrouter_and_evidence_matching(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "analyzer@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Add one verified skill (Python) and one unverified fact (Docker)
    sk_res = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    assert sk_res.status_code == 201

    # Configure fake backend-only OpenRouter key and allowlisted free model for test
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")
    monkeypatch.setattr(settings, "openrouter_analysis_model", "google/gemma-4-31b-it:free")
    monkeypatch.setattr(settings, "openrouter_default_model", "")
    monkeypatch.setattr(settings, "openrouter_fallback_model", "")

    call_count = 0

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            nonlocal call_count
            call_count += 1
            # First call simulates 429 rate limit to test bounded retry
            if call_count == 1:
                return httpx.Response(429, json={"error": "rate_limit"})

            payload = {
                "title": "Backend Intern",
                "company": "Acme",
                "location": "Remote",
                "employment_type": "Internship",
                "responsibilities": ["Build APIs"],
                "required_skills": ["Python", "Kubernetes"],
                "preferred_skills": ["PostgreSQL"],
                "education_requirements": [],
                "experience_requirements": [],
                "relevant_keywords": ["Python", "Kubernetes", "PostgreSQL"],
                "extraction_uncertainties": [],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json_dumps(payload)}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 45},
                },
            )

    json_dumps = json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": "https://example.com/jobs/backend-intern",
            "title": "Backend Intern",
            "company": "Acme",
            "description": "Looking for Python and Kubernetes. PostgreSQL is a plus.",
        },
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    analyze_res = client.post(
        "/api/v1/ai/analyze-job",
        headers=headers,
        json={"job_id": job_id},
    )
    assert analyze_res.status_code == 200
    data = analyze_res.json()
    assert call_count == 2  # 1 retry after 429

    # Python is SUPPORTED (verified), Kubernetes and PostgreSQL are MISSING
    matched_reqs = [m["requirement"] for m in data["matches_json"]]
    missing_reqs = [m["requirement"] for m in data["missing_json"]]
    assert "Python" in matched_reqs
    assert "Kubernetes" in missing_reqs
    assert "PostgreSQL" in missing_reqs
    assert len(data["matches_json"][0]["supporting_fact_ids"]) == 1

    # Usage log recorded without secrets
    usage_res = client.get("/api/v1/ai/usage", headers=headers)
    assert usage_res.status_code == 200
    logs = usage_res.json()
    assert len(logs) == 1
    assert logs[0]["task"] == "analysis"
    assert logs[0]["status"] == "SUCCESS"
    assert logs[0]["prompt_tokens"] == 120


def test_ai_settings_update(client: TestClient) -> None:
    token = _register(client, "aisettings@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Paid model is blocked by ZERO_COST_MODE=true
    blocked_res = client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={
            "task": "analysis",
            "model": "anthropic/claude-3.5-sonnet",
            "temperature": 0.2,
            "max_tokens": 3000,
        },
    )
    assert blocked_res.status_code == 403

    put_res = client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={
            "task": "analysis",
            "model": "meta-llama/llama-3.3-70b-instruct:free",
            "temperature": 0.2,
            "max_tokens": 3000,
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["model"] == "meta-llama/llama-3.3-70b-instruct:free"
    assert put_res.json()["is_custom"] is True

    models_res = client.get("/api/v1/ai/models", headers=headers)
    assert models_res.status_code == 200
    analysis_task = next(t for t in models_res.json()["tasks"] if t["task"] == "analysis")
    assert analysis_task["model"] == "meta-llama/llama-3.3-70b-instruct:free"
