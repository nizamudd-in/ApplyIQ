from typing import Any

import pytest
from app.services.outreach.providers import ContactDiscoveryProvider, DiscoveredContactCandidate
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Draft Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_phase3_company_research_caching_and_grounded_email_draft(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "phase3_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Verify candidate profile & skill
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Aarav Mehta", "email": "aarav@example.com"},
    )
    sk = client.post("/api/v1/profile/skills", headers=headers, json={"name": "PyTorch"})
    assert sk.status_code == 201
    fact_id = sk.json()["source_fact_ids"][0]

    # Create company + contact
    comp = client.post(
        "/api/v1/outreach/companies",
        headers=headers,
        json={"name": "VectorForge", "website_url": "https://vectorforge.ai"},
    ).json()

    class MockContactProv(ContactDiscoveryProvider):
        name = "hunter"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            return [
                DiscoveredContactCandidate(
                    full_name="Rohan Kapoor",
                    designation="Head of Engineering",
                    company_name="VectorForge",
                    email="rohan@vectorforge.ai",
                    provider="hunter",
                    confidence_score=0.9,
                )
            ]

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [MockContactProv()],
    )
    contacts = client.post(
        "/api/v1/outreach/contacts/discover",
        headers=headers,
        json={"company_id": comp["id"]},
    ).json()["contacts"]
    contact_id = contacts[0]["id"]

    llm_calls = {"research": 0, "email": 0}

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        task = kwargs["task"]
        schema = kwargs["response_schema"]
        if task == "company_research":
            llm_calls["research"] += 1
            return schema(
                industry="AI Infrastructure",
                summary="Builds distributed vector databases.",
                products=["ForgeDB"],
                technologies=["Rust", "PyTorch"],
                open_roles=["AI Engineer"],
                announcements=[],
            )
        llm_calls["email"] += 1
        return schema(
            subject="AI Engineer inquiry — PyTorch & distributed systems",
            body="Hi Rohan, I noticed VectorForge is building ForgeDB. I have verified PyTorch experience.",
            alternatives=[
                {"label": "Short", "subject": "Quick AI Engineer note", "body": "Hi Rohan..."}
            ],
            personalization_explanation="Referenced ForgeDB and candidate's PyTorch skill.",
            used_fact_ids=[fact_id, "hallucinated-fact-id-999"],
        )

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )

    # First research call hits LLM
    r1 = client.post(
        "/api/v1/outreach/research/company",
        headers=headers,
        json={"company_id": comp["id"]},
    )
    assert r1.status_code == 200
    assert r1.json()["products_json"] == ["ForgeDB"]
    assert llm_calls["research"] == 1

    # Second research call hits cache
    r2 = client.post(
        "/api/v1/outreach/research/company",
        headers=headers,
        json={"company_id": comp["id"]},
    )
    assert r2.status_code == 200
    assert llm_calls["research"] == 1

    # Generate email draft -> filters out hallucinated fact ID and keeps approved=False
    draft_res = client.post(
        "/api/v1/outreach/drafts/generate",
        headers=headers,
        json={
            "contact_id": contact_id,
            "purpose": "hiring_manager_outreach",
            "tone": "professional",
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()
    assert draft["approved"] is False
    assert draft["used_fact_ids_json"] == [fact_id]
    assert "hallucinated-fact-id-999" not in draft["used_fact_ids_json"]

    # Approve draft via PATCH
    patch_res = client.patch(
        f"/api/v1/outreach/drafts/{draft['id']}",
        headers=headers,
        json={"approved": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["approved"] is True
