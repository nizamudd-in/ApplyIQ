from typing import Any

import pytest
from app.core.config import get_settings
from app.services.discovery.query_expansion import expand_search_queries
from fastapi.testclient import TestClient


class FakeFrame:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self.empty = len(rows) == 0

    def to_dict(self, orient: str = "records") -> list[dict[str, Any]]:
        return list(self._rows)


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Discovery Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_automatic_query_expansion_and_exclusions() -> None:
    generated, active = expand_search_queries(
        primary_role="AI Engineer",
        experience_level="internship",
        employment_type="internship",
        excluded_terms=["LLM Engineer"],
        custom_terms=["AI Research Intern"],
    )
    assert "AI Engineer" in generated
    assert "AI/ML Engineer" in generated
    assert "Machine Learning Engineer" in generated
    assert "AI Engineer Intern" in generated
    assert "LLM Engineer" not in active
    assert len(active) <= 6


def test_search_preference_persistence(client: TestClient) -> None:
    token = _register(client, "prefs@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    initial = client.get("/api/v1/discovery/preferences", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["primary_role"] == ""

    updated = client.put(
        "/api/v1/discovery/preferences",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Hyderabad",
            "experience_level": "entry",
            "employment_type": "full_time",
            "work_mode": "hybrid",
            "excluded_terms": ["AI Developer"],
            "custom_terms": ["Applied ML Engineer"],
            "enabled_providers": ["jobspy", "firecrawl"],
            "jobspy_sites": ["indeed", "linkedin"],
            "results_per_provider": 10,
        },
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["primary_role"] == "AI Engineer"
    assert data["location"] == "Hyderabad"
    assert data["work_mode"] == "hybrid"

    fetched = client.get("/api/v1/discovery/preferences", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["primary_role"] == "AI Engineer"


def test_jobspy_only_search_and_caching(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "jobspy@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    calls: list[str] = []

    def fake_scrape(**kwargs: Any) -> FakeFrame:
        calls.append(kwargs["search_term"])
        return FakeFrame(
            [
                {
                    "id": "in-101",
                    "site": "indeed",
                    "title": "AI Engineer",
                    "company": "Acme AI",
                    "location": "Hyderabad",
                    "job_url": "https://indeed.com/viewjob?jk=101&utm_source=test",
                    "job_url_direct": "",
                    "description": "Build LLM and Python backend pipelines.",
                    "job_type": "fulltime",
                    "is_remote": False,
                    "date_posted": "2026-12-10",
                }
            ]
        )

    monkeypatch.setattr("app.services.discovery.jobspy_provider._call_jobspy_scrape", fake_scrape)

    res = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Hyderabad",
            "experience_level": "entry",
            "employment_type": "full_time",
            "work_mode": "any",
            "enabled_providers": ["jobspy"],
            "results_per_provider": 10,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total_results"] == 1
    assert body["saved_count"] == 1
    assert body["jobs"][0]["saved_job_id"] is not None
    assert body["jobs"][0]["providers"] == ["jobspy"]
    assert body["jobs"][0]["external_job_id"] == "in-101"
    assert body["provider_reports"]["jobspy"]["status"] == "success"
    assert body["provider_reports"]["firecrawl"]["status"] == "skipped"
    assert len(calls) >= 1

    # Verify results were auto-saved to /jobs and /discovery/latest
    saved_jobs = client.get("/api/v1/jobs", headers=headers)
    assert saved_jobs.status_code == 200
    assert any(j["title"] == "AI Engineer" and j["company"] == "Acme AI" for j in saved_jobs.json())

    latest = client.get("/api/v1/discovery/latest", headers=headers)
    assert latest.status_code == 200
    assert latest.json()["total_results"] == 1

    # Second identical search should hit cache
    prev_calls = len(calls)
    res2 = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Hyderabad",
            "experience_level": "entry",
            "employment_type": "full_time",
            "work_mode": "any",
            "enabled_providers": ["jobspy"],
            "results_per_provider": 10,
        },
    )
    assert res2.status_code == 200
    assert res2.json()["provider_reports"]["jobspy"]["cached"] is True
    assert len(calls) == prev_calls


def test_firecrawl_only_search_validates_job_postings(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "firecrawl@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test-key")
    get_settings.cache_clear()

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self) -> dict[str, Any]:
            return self._payload

    async def fake_post(self: Any, url: str, **kwargs: Any) -> FakeResp:
        if url.endswith("/search"):
            return FakeResp(
                200,
                {
                    "data": [
                        {
                            "url": "https://boards.greenhouse.io/openai/jobs/12345",
                            "title": "Applied AI Engineer at OpenAI",
                            "markdown": (
                                "Responsibilities: Build production AI systems.\n"
                                "Requirements: Python, FastAPI, LLMs.\nLocation: Remote"
                            ),
                        },
                        {
                            "url": "https://example.com/blog/how-to-become-ai-engineer",
                            "title": "Top 10 Ways to Become an AI Engineer",
                            "markdown": "A general career blog post.",
                        },
                    ]
                },
            )
        return FakeResp(200, {"data": {"markdown": ""}})

    monkeypatch.setattr("httpx.AsyncClient.post", fake_post)

    res = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Remote",
            "experience_level": "any",
            "employment_type": "full_time",
            "work_mode": "remote",
            "enabled_providers": ["firecrawl"],
            "results_per_provider": 10,
        },
    )
    get_settings.cache_clear()
    assert res.status_code == 200
    body = res.json()
    assert body["total_results"] == 1
    assert body["jobs"][0]["title"] == "Applied AI Engineer"
    assert body["jobs"][0]["company"] == "OpenAI"
    assert body["jobs"][0]["providers"] == ["firecrawl"]
    assert body["provider_reports"]["jobspy"]["status"] == "skipped"
    assert body["provider_reports"]["firecrawl"]["status"] == "success"


def test_concurrent_execution_deduplication_and_partial_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "both@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test-key")
    get_settings.cache_clear()

    def fake_scrape(**kwargs: Any) -> FakeFrame:
        return FakeFrame(
            [
                {
                    "id": "ln-1",
                    "site": "linkedin",
                    "title": "AI Engineer",
                    "company": "VectorLabs",
                    "location": "Bangalore",
                    "job_url": "https://linkedin.com/jobs/view/1",
                    "job_url_direct": "https://boards.greenhouse.io/vectorlabs/jobs/999",
                    "description": "Short JD",
                    "job_type": "fulltime",
                    "is_remote": False,
                },
                {
                    "id": "ln-2",
                    "site": "indeed",
                    "title": "ML Engineer",
                    "company": "DataCorp",
                    "location": "Hyderabad",
                    "job_url": "https://indeed.com/viewjob?jk=2",
                    "job_url_direct": "",
                    "description": "Work on ML pipelines.",
                    "job_type": "fulltime",
                    "is_remote": False,
                },
            ]
        )

    class FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.status_code = 200
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    async def fake_post(self: Any, url: str, **kwargs: Any) -> FakeResp:
        if url.endswith("/search"):
            return FakeResp(
                {
                    "data": [
                        {
                            "url": "https://boards.greenhouse.io/vectorlabs/jobs/999?utm_source=fc",
                            "title": "AI Engineer at VectorLabs",
                            "markdown": (
                                "Responsibilities: Design LLM agents and RAG systems.\n"
                                "Requirements: Python, PyTorch, SQL.\nLocation: Bangalore"
                            ),
                        },
                        {
                            "url": "https://jobs.lever.co/novatech/abc-123",
                            "title": "Generative AI Engineer - NovaTech",
                            "markdown": (
                                "Responsibilities: Build GenAI workflows.\n"
                                "Requirements: Python, FastAPI, APIs.\nLocation: Remote"
                            ),
                        },
                    ]
                }
            )
        return FakeResp({"data": {"markdown": ""}})

    monkeypatch.setattr("app.services.discovery.jobspy_provider._call_jobspy_scrape", fake_scrape)
    monkeypatch.setattr("httpx.AsyncClient.post", fake_post)

    res = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Bangalore",
            "experience_level": "any",
            "employment_type": "full_time",
            "work_mode": "any",
            "enabled_providers": ["jobspy", "firecrawl"],
            "results_per_provider": 10,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["duplicates_removed"] >= 1
    vector_jobs = [j for j in body["jobs"] if j["company"] == "VectorLabs"]
    assert len(vector_jobs) == 1
    assert set(vector_jobs[0]["providers"]) == {"jobspy", "firecrawl"}
    assert "Responsibilities: Design LLM agents" in vector_jobs[0]["description"]

    # Now test partial failure: Firecrawl fails while JobSpy succeeds
    async def failing_post(self: Any, url: str, **kwargs: Any) -> Any:
        raise RuntimeError("Firecrawl outage")

    monkeypatch.setattr("httpx.AsyncClient.post", failing_post)
    res_partial = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Bangalore",
            "experience_level": "any",
            "employment_type": "full_time",
            "work_mode": "any",
            "enabled_providers": ["jobspy", "firecrawl"],
            "force_refresh": True,
            "results_per_provider": 10,
        },
    )
    get_settings.cache_clear()
    assert res_partial.status_code == 200
    p_body = res_partial.json()
    assert p_body["provider_reports"]["jobspy"]["status"] == "success"
    assert p_body["provider_reports"]["firecrawl"]["status"] == "failed"
    assert p_body["total_results"] == 2

    # Save a discovered job into the user's Jobs table
    save_res = client.post(
        "/api/v1/discovery/save",
        headers=headers,
        json={
            "title": p_body["jobs"][0]["title"],
            "company": p_body["jobs"][0]["company"],
            "location": p_body["jobs"][0]["location"],
            "employment_type": p_body["jobs"][0]["employment_type"],
            "description": p_body["jobs"][0]["description"],
            "source_url": p_body["jobs"][0]["source_url"],
            "providers": p_body["jobs"][0]["providers"],
        },
    )
    assert save_res.status_code == 201
    assert save_res.json()["extraction_source"] in ("jobspy", "jobspy+firecrawl")


def test_empty_results_handled_cleanly(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    token = _register(client, "empty@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(
        "app.services.discovery.jobspy_provider._call_jobspy_scrape",
        lambda **kwargs: FakeFrame([]),
    )
    res = client.post(
        "/api/v1/discovery/search",
        headers=headers,
        json={
            "primary_role": "AI Engineer",
            "location": "Remote",
            "enabled_providers": ["jobspy"],
        },
    )
    assert res.status_code == 200
    assert res.json()["total_results"] == 0
    assert res.json()["jobs"] == []


def test_discovery_history_persists_dates_and_lifecycle_statuses(client: TestClient) -> None:
    token = _register(client, "history_tabs@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Save two discovered jobs (simulating auto-saved searched jobs)
    j1 = client.post(
        "/api/v1/discovery/save",
        headers=headers,
        json={
            "title": "AI Engineer",
            "company": "Alpha Labs",
            "location": "Remote",
            "employment_type": "full_time",
            "description": "Build LLM apps",
            "source_url": "https://alphalabs.ai/jobs/1",
            "providers": ["jobspy"],
        },
    )
    assert j1.status_code == 201
    j1_id = j1.json()["id"]

    j2 = client.post(
        "/api/v1/discovery/save",
        headers=headers,
        json={
            "title": "ML Intern",
            "company": "Beta AI",
            "location": "Hyderabad",
            "employment_type": "internship",
            "description": "Train models",
            "source_url": "https://beta.ai/jobs/2",
            "providers": ["firecrawl"],
        },
    )
    assert j2.status_code == 201
    j2_id = j2.json()["id"]

    # Mark j2 as APPLIED
    app_res = client.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "job_id": j2_id,
            "company": "Beta AI",
            "role_title": "ML Intern",
            "job_url": "https://beta.ai/jobs/2",
            "status": "APPLIED",
        },
    )
    assert app_res.status_code == 201

    hist = client.get("/api/v1/discovery/history", headers=headers)
    assert hist.status_code == 200
    data = hist.json()
    assert data["total_count"] == 2
    by_id = {item["job_id"]: item for item in data["jobs"]}
    assert by_id[j1_id]["lifecycle_status"] == "SEARCHED"
    assert by_id[j1_id]["searched_at"] is not None
    assert by_id[j1_id]["applied_at"] is None

    assert by_id[j2_id]["lifecycle_status"] == "APPLIED"
    assert by_id[j2_id]["searched_at"] is not None
    assert by_id[j2_id]["applied_at"] is not None
