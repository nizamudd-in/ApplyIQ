from typing import Any

import pytest
from app.models.outreach import EmailDiscoveryStatus, EmailOrigin
from app.schemas.discovery import (
    DiscoveredJobItem,
    DiscoverySearchResponse,
    ProviderExecutionReport,
)
from app.services.outreach.providers import (
    ContactDiscoveryProvider,
    DiscoveredContactCandidate,
    DiscoveredEmailCandidate,
    EmailFinderProvider,
    EmailVerificationProvider,
    VerificationCandidateResult,
)
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Discovery Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_phase2_company_contact_email_discovery_and_verification(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "phase2_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Company discovery reuses DiscoveryService.search_jobs and deduplicates
    async def fake_search_jobs(db: Any, user_id: Any, req: Any) -> DiscoverySearchResponse:
        return DiscoverySearchResponse(
            primary_role="AI Engineer",
            expanded_queries=["AI Engineer"],
            total_results=2,
            duplicates_removed=0,
            provider_reports={
                "jobspy": ProviderExecutionReport(provider="jobspy", status="success", count=2)
            },
            jobs=[
                DiscoveredJobItem(
                    fingerprint="fp1",
                    title="AI Engineer",
                    company="Nova Labs",
                    location="Remote",
                    source_url="https://novalabs.ai/jobs/1",
                    canonical_url="https://novalabs.ai/apply/1",
                    providers=["jobspy"],
                ),
                DiscoveredJobItem(
                    fingerprint="fp2",
                    title="ML Engineer",
                    company="Nova Labs",
                    location="Remote",
                    source_url="https://novalabs.ai/jobs/2",
                    canonical_url="https://novalabs.ai/apply/2",
                    providers=["firecrawl"],
                ),
            ],
        )

    monkeypatch.setattr(
        "app.services.discovery.discovery_service.DiscoveryService.search_jobs",
        fake_search_jobs,
    )

    comp_res = client.post(
        "/api/v1/outreach/companies/discover",
        headers=headers,
        json={"role": "AI Engineer", "location": "Remote", "limit": 10},
    )
    assert comp_res.status_code == 200
    companies = comp_res.json()["companies"]
    assert len(companies) == 1
    assert companies[0]["name"] == "Nova Labs"
    assert companies[0]["normalized_domain"] == "novalabs.ai"

    # 2. Create a job and find contacts with one failing provider + one working provider
    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "title": "AI Engineer",
            "company": "Nova Labs",
            "location": "Remote",
            "job_url": "https://novalabs.ai/jobs/1",
            "description": "Build LLM agents in Python.",
        },
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    class FailingContactProv(ContactDiscoveryProvider):
        name = "failing_prov"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            raise RuntimeError("Upstream 503")

    class WorkingContactProv(ContactDiscoveryProvider):
        name = "hunter"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            return [
                DiscoveredContactCandidate(
                    full_name="Priya Nair",
                    designation="Talent Acquisition Specialist",
                    company_name="Nova Labs",
                    email="priya@novalabs.ai",
                    source_url="https://novalabs.ai/team",
                    provider="hunter",
                    confidence_score=0.9,
                )
            ]

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [FailingContactProv(), WorkingContactProv()],
    )

    fc_res = client.post(
        f"/api/v1/outreach/jobs/{job_id}/find-contacts",
        headers=headers,
        json={"limit": 5},
    )
    assert fc_res.status_code == 200
    fc_data = fc_res.json()
    assert len(fc_data["contacts"]) == 1
    assert fc_data["contacts"][0]["full_name"] == "Priya Nair"
    assert fc_data["contacts"][0]["role_priority_tier"] == 2
    assert len(fc_data["provider_errors"]) == 1
    contact_id = fc_data["contacts"][0]["id"]

    # 3. Email Finder
    class WorkingEmailFinder(EmailFinderProvider):
        name = "prospeo"

        def is_configured(self) -> bool:
            return True

        async def find_email(self, **kwargs: Any) -> list[DiscoveredEmailCandidate]:
            return [
                DiscoveredEmailCandidate(
                    email="priya.nair@novalabs.ai",
                    origin=EmailOrigin.PROVIDER,
                    status=EmailDiscoveryStatus.DISCOVERED,
                    confidence_score=0.82,
                    provider="prospeo",
                )
            ]

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_email_finder_providers",
        lambda: [WorkingEmailFinder()],
    )

    ef_res = client.post(
        "/api/v1/outreach/emails/find",
        headers=headers,
        json={"contact_id": contact_id},
    )
    assert ef_res.status_code == 200
    emails = ef_res.json()["emails"]
    assert len(emails) == 1
    assert emails[0]["email"] == "priya.nair@novalabs.ai"
    assert emails[0]["status"] == "DISCOVERED"
    email_id = emails[0]["id"]

    # 4. Email Verification: unconfigured -> UNKNOWN (never fake VERIFIED)
    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_email_verification_providers",
        lambda: [],
    )
    v_unknown = client.post(
        "/api/v1/outreach/emails/verify",
        headers=headers,
        json={"email": "priya.nair@novalabs.ai", "professional_email_id": email_id},
    )
    assert v_unknown.status_code == 200
    assert v_unknown.json()["result"] == "UNKNOWN"

    # 5. Email Verification: configured provider -> VERIFIED
    class WorkingVerifier(EmailVerificationProvider):
        name = "zerobounce"

        def is_configured(self) -> bool:
            return True

        async def verify_email(self, *, email: str) -> VerificationCandidateResult:
            return VerificationCandidateResult(
                email=email,
                provider="zerobounce",
                result=EmailDiscoveryStatus.VERIFIED,
                confidence_score=0.98,
                metadata={"status": "valid"},
            )

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_email_verification_providers",
        lambda: [WorkingVerifier()],
    )
    v_ok = client.post(
        "/api/v1/outreach/emails/verify",
        headers=headers,
        json={"email": "priya.nair@novalabs.ai", "professional_email_id": email_id},
    )
    assert v_ok.status_code == 200
    assert v_ok.json()["result"] == "VERIFIED"
    assert v_ok.json()["provider"] == "zerobounce"

    # Contact's verification_status updated
    c_get = client.get(f"/api/v1/outreach/contacts/{contact_id}", headers=headers)
    assert c_get.status_code == 200
    assert c_get.json()["verification_status"] == "VERIFIED"


def test_phase2_firecrawl_domain_resolution_and_grounded_ai_contact_extraction(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "phase2_fc@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    from app.core.config import get_settings

    get_settings.cache_clear()

    async def fake_resolve(name: str) -> str:
        return "acmeai.io"

    async def fake_snippets(**kwargs: Any) -> list[tuple[str, str]]:
        return [
            (
                "https://acmeai.io/team",
                "Leadership: Ananya Verma is Head of Talent Acquisition at Acme AI (ananya@acmeai.io).",
            )
        ]

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        return schema(
            contacts=[
                {
                    "full_name": "Ananya Verma",
                    "designation": "Head of Talent Acquisition",
                    "email": "ananya@acmeai.io",
                    "source_url": "https://acmeai.io/team",
                },
                {
                    "full_name": "Fake Hallucinated Person",
                    "designation": "CTO",
                    "email": "fake@acmeai.io",
                    "source_url": "https://acmeai.io/team",
                },
            ]
        )

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator._resolve_company_domain_via_firecrawl",
        fake_resolve,
    )
    monkeypatch.setattr(
        "app.services.outreach.contact_providers.PublicTeamPageContactProvider.fetch_public_snippets",
        fake_snippets,
    )
    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [],
    )
    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured",
        fake_ai,
    )

    res = client.post(
        "/api/v1/outreach/contacts/discover",
        headers=headers,
        json={"company_name": "Acme AI"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["resolved_domain"] == "acmeai.io"
    assert len(data["contacts"]) == 1
    assert data["contacts"][0]["full_name"] == "Ananya Verma"
    get_settings.cache_clear()
