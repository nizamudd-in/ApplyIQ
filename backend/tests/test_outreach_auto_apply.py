from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.models.outreach import EmailDiscoveryStatus, GmailIntegration, OutreachEmailDraft
from app.models.user import User
from app.services.outreach.auto_outreach_service import AutoOutreachService
from app.services.outreach.crypto import encrypt_secret
from app.services.outreach.providers import (
    ContactDiscoveryProvider,
    DiscoveredContactCandidate,
    EmailVerificationProvider,
    VerificationCandidateResult,
)


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Auto Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


@pytest.mark.asyncio
async def test_auto_outreach_on_apply_draft_and_autosend(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "auto_apply@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    user = db_session.query(User).filter(User.email == "auto_apply@example.com").one()

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Kiran Rao", "email": "kiran@example.com"},
    )
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "Python"})

    job = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "title": "AI Engineer",
            "company": "AutoCo",
            "job_url": "https://autoco.ai/jobs/1",
            "description": "Python + LLM agents.",
        },
    ).json()

    class MockContactProv(ContactDiscoveryProvider):
        name = "apollo"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            return [
                DiscoveredContactCandidate(
                    full_name="Meera Shah",
                    designation="Technical Recruiter",
                    company_name="AutoCo",
                    email="meera@autoco.ai",
                    provider="apollo",
                    confidence_score=0.9,
                )
            ]

    class MockVerifier(EmailVerificationProvider):
        name = "zerobounce"

        def is_configured(self) -> bool:
            return True

        async def verify_email(self, *, email: str) -> VerificationCandidateResult:
            return VerificationCandidateResult(
                email=email,
                provider="zerobounce",
                result=EmailDiscoveryStatus.VERIFIED,
                confidence_score=0.97,
            )

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        return schema(
            subject="AI Engineer — Kiran Rao",
            body="Hi Meera, I just applied for the AI Engineer role at AutoCo.",
            alternatives=[],
            personalization_explanation="Matched Python.",
            used_fact_ids=[],
        )

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return self._payload

    class FakeGmailClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeGmailClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> FakeResp:
            return FakeResp(200, {"id": "auto_gm_1", "threadId": "auto_thr_1"})

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [MockContactProv()],
    )
    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_email_verification_providers",
        lambda: [MockVerifier()],
    )
    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )
    monkeypatch.setattr("app.services.outreach.gmail_service.httpx.AsyncClient", FakeGmailClient)

    # 1. Default mode: draft-only (no auto-send)
    res_draft = await AutoOutreachService.run_for_applied_job(
        db_session, user_id=user.id, job_id=UUID(job["id"])
    )
    assert res_draft["status"] == "draft_created"
    d = db_session.query(OutreachEmailDraft).first()
    assert d is not None and d.approved is False

    # 2. Enable auto-send + connect Gmail -> sends automatically
    put_res = client.put(
        "/api/v1/outreach/auto-settings",
        headers=headers,
        json={"auto_outreach_on_apply": True, "auto_send_on_apply": True, "daily_limit": 5},
    )
    assert put_res.status_code == 200
    assert put_res.json()["auto_send_on_apply"] is True

    db_session.add(
        GmailIntegration(
            user_id=user.id,
            google_email="kiran@gmail.com",
            scopes_json=["https://www.googleapis.com/auth/gmail.send"],
            encrypted_access_token=encrypt_secret("ya29.tok"),
            token_expires_at=datetime.now(UTC) + timedelta(hours=1),
            is_active=True,
        )
    )
    db_session.commit()

    res_send = await AutoOutreachService.run_for_applied_job(
        db_session, user_id=user.id, job_id=UUID(job["id"])
    )
    assert res_send["status"] == "sent"
