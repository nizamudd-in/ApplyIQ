import base64
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.core.config import get_settings
from app.models.outreach import FollowupTask, ReplyClassification
from app.services.outreach.providers import ContactDiscoveryProvider, DiscoveredContactCandidate
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Campaign Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_phase5_campaigns_followups_reply_sync_and_classification(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "csec")
    get_settings.cache_clear()

    token = _register(client, "phase5_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Zara Ali", "email": "zara@example.com"},
    )
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "Python"})

    # Discover contact
    class MockProv(ContactDiscoveryProvider):
        name = "hunter"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            return [
                DiscoveredContactCandidate(
                    full_name="Elena Rostova",
                    designation="Technical Recruiter",
                    company_name="DeepScale",
                    email="elena@deepscale.ai",
                    provider="hunter",
                    confidence_score=0.92,
                )
            ]

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [MockProv()],
    )
    contact_id = client.post(
        "/api/v1/outreach/contacts/discover",
        headers=headers,
        json={"company_name": "DeepScale", "domain": "deepscale.ai"},
    ).json()["contacts"][0]["id"]

    # Create campaign
    camp = client.post(
        "/api/v1/outreach/campaigns",
        headers=headers,
        json={
            "name": "DeepScale Outreach",
            "target_role": "AI Engineer",
            "contact_ids": [contact_id],
            "followup_delays_days": [4, 9],
        },
    ).json()
    camp_id = camp["id"]

    # Preview before draft approval -> ineligible
    prev1 = client.get(f"/api/v1/outreach/campaigns/{camp_id}/preview", headers=headers).json()
    assert prev1["eligible_count"] == 0
    assert "No approved draft" in prev1["contacts"][0]["reasons"]

    # Generate & approve draft
    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        task = kwargs["task"]
        schema = kwargs["response_schema"]
        if task == "email_personalization":
            return schema(
                subject="AI Engineer at DeepScale",
                body="Hi Elena...",
                alternatives=[],
                personalization_explanation="Matched Python.",
                used_fact_ids=[],
            )
        if task == "followup_generation":
            return schema(subject="Re: AI Engineer at DeepScale", body="Quick follow-up...")
        return schema(
            classification=ReplyClassification.UNSUBSCRIBE,
            suggested_reply="Understood, I will not follow up further.",
            reason="Explicit opt-out.",
        )

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )
    draft = client.post(
        "/api/v1/outreach/drafts/generate",
        headers=headers,
        json={"contact_id": contact_id, "campaign_id": camp_id},
    ).json()
    client.patch(f"/api/v1/outreach/drafts/{draft['id']}", headers=headers, json={"approved": True})
    client.post(f"/api/v1/outreach/campaigns/{camp_id}/approve", headers=headers)

    # Preview now eligible
    prev2 = client.get(f"/api/v1/outreach/campaigns/{camp_id}/preview", headers=headers).json()
    assert prev2["eligible_count"] == 1

    # Mock Gmail API for connect, send, and thread reply sync
    reply_b64 = base64.urlsafe_b64encode(b"Please remove me from your list.").decode("ascii")

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

        def json(self) -> dict[str, Any]:
            return self._payload

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> FakeResp:
            if "oauth2.googleapis.com/token" in url:
                return FakeResp(
                    200,
                    {
                        "access_token": "acc",
                        "refresh_token": "ref",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly",
                    },
                )
            if "messages/send" in url:
                return FakeResp(200, {"id": "sent_1", "threadId": "thr_1"})
            return FakeResp(404, {})

        async def get(self, url: str, **kwargs: Any) -> FakeResp:
            if "userinfo" in url:
                return FakeResp(200, {"email": "zara.gmail@gmail.com"})
            if "threads/thr_1" in url:
                return FakeResp(
                    200,
                    {
                        "id": "thr_1",
                        "messages": [
                            {"id": "sent_1"},
                            {
                                "id": "reply_1",
                                "snippet": "Please remove me from your list.",
                                "payload": {
                                    "mimeType": "text/plain",
                                    "headers": [
                                        {"name": "From", "value": "elena@deepscale.ai"},
                                        {
                                            "name": "Subject",
                                            "value": "Re: AI Engineer at DeepScale",
                                        },
                                    ],
                                    "body": {"data": reply_b64},
                                },
                            },
                        ],
                    },
                )
            return FakeResp(404, {})

    monkeypatch.setattr("app.services.outreach.gmail_service.httpx.AsyncClient", FakeClient)
    monkeypatch.setattr(
        "app.services.outreach.campaign_and_reply_service.httpx.AsyncClient", FakeClient
    )

    client.post(
        "/api/v1/outreach/gmail/connect",
        headers=headers,
        json={"code": "code-1", "include_reply_scope": True},
    )

    msg_id = client.post(f"/api/v1/outreach/drafts/{draft['id']}/queue", headers=headers).json()[
        "id"
    ]
    client.post(f"/api/v1/outreach/messages/{msg_id}/send", headers=headers)

    # Schedule follow-ups -> 2 tasks
    sched = client.post(f"/api/v1/outreach/campaigns/{camp_id}/schedule-followups", headers=headers)
    assert sched.status_code == 200
    assert sched.json()["scheduled_count"] == 2

    # Make step 1 due & process -> creates unapproved followup draft
    t1 = db_session.query(FollowupTask).filter(FollowupTask.step_number == 1).one()
    t1.scheduled_for = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()

    proc = client.post("/api/v1/outreach/followups/process", headers=headers)
    assert proc.status_code == 200
    assert proc.json()["drafts_created"] == 1

    # Sync inbox -> detects reply_1 & cancels remaining pending step 2 followup
    sync_res = client.post("/api/v1/outreach/inbox/sync", headers=headers)
    assert sync_res.status_code == 200
    replies = sync_res.json()["new_replies"]
    assert len(replies) == 1
    reply_id = replies[0]["id"]

    t2 = db_session.query(FollowupTask).filter(FollowupTask.step_number == 2).one()
    assert t2.status == "CANCELLED"

    # Classify reply -> UNSUBSCRIBE adds SuppressionRecord
    cls_res = client.post(f"/api/v1/outreach/replies/{reply_id}/classify", headers=headers)
    assert cls_res.status_code == 200
    assert cls_res.json()["classification"] == "UNSUBSCRIBE"

    analytics = client.get("/api/v1/outreach/analytics", headers=headers).json()
    assert analytics["total_sent"] == 1
    assert analytics["total_replies"] == 1
    assert analytics["suppressed_count"] == 1
    assert analytics["pending_followups"] == 0

    get_settings.cache_clear()
