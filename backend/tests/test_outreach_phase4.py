from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models.outreach import GmailIntegration
from app.services.outreach.providers import ContactDiscoveryProvider, DiscoveredContactCandidate


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Gmail Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_phase4_gmail_oauth_draft_queue_and_idempotent_send(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    get_settings.cache_clear()

    token = _register(client, "phase4_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Verify profile + skill
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"full_name": "Nadia Khan", "email": "nadia@example.com"},
    )
    client.post("/api/v1/profile/skills", headers=headers, json={"name": "FastAPI"})

    # 1. Incremental OAuth URL
    auth_send_only = client.get("/api/v1/outreach/gmail/auth-url", headers=headers)
    assert auth_send_only.status_code == 200
    assert "gmail.send" in auth_send_only.json()["auth_url"]
    assert "gmail.readonly" not in auth_send_only.json()["auth_url"]

    auth_with_read = client.get(
        "/api/v1/outreach/gmail/auth-url?include_reply_scope=true", headers=headers
    )
    assert "gmail.readonly" in auth_with_read.json()["auth_url"]

    # 2. Connect Gmail via code exchange (mock httpx.AsyncClient)
    send_calls = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self) -> dict[str, Any]:
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> FakeResp:
            if "oauth2.googleapis.com/token" in url:
                return FakeResp(
                    200,
                    {
                        "access_token": "ya29.test-access",
                        "refresh_token": "1//test-refresh",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/gmail.send",
                    },
                )
            if "gmail/v1/users/me/messages/send" in url:
                send_calls["count"] += 1
                return FakeResp(200, {"id": "gm_msg_101", "threadId": "gm_thr_202"})
            return FakeResp(404, {})

        async def get(self, url: str, **kwargs: Any) -> FakeResp:
            if "oauth2/v2/userinfo" in url:
                return FakeResp(200, {"email": "nadia.gmail@gmail.com"})
            return FakeResp(404, {})

    monkeypatch.setattr("app.services.outreach.gmail_service.httpx.AsyncClient", FakeAsyncClient)

    conn = client.post(
        "/api/v1/outreach/gmail/connect",
        headers=headers,
        json={"code": "auth-code-123"},
    )
    assert conn.status_code == 200
    assert conn.json()["connected"] is True
    assert conn.json()["google_email"] == "nadia.gmail@gmail.com"
    assert "refresh" not in conn.text

    # Encrypted token stored in DB
    gi = db_session.query(GmailIntegration).one()
    assert gi.encrypted_refresh_token.startswith("v1:")
    assert "1//test-refresh" not in gi.encrypted_refresh_token

    # 3. Create contact & draft
    class MockProv(ContactDiscoveryProvider):
        name = "hunter"

        def is_configured(self) -> bool:
            return True

        async def discover_contacts(self, **kwargs: Any) -> list[DiscoveredContactCandidate]:
            return [
                DiscoveredContactCandidate(
                    full_name="Samir Patel",
                    designation="Engineering Manager",
                    company_name="CloudNine",
                    email="samir@cloudnine.io",
                    provider="hunter",
                    confidence_score=0.9,
                )
            ]

    monkeypatch.setattr(
        "app.services.outreach.discovery_orchestrator.get_contact_providers",
        lambda: [MockProv()],
    )
    contacts = client.post(
        "/api/v1/outreach/contacts/discover",
        headers=headers,
        json={"company_name": "CloudNine", "domain": "cloudnine.io"},
    ).json()["contacts"]
    contact_id = contacts[0]["id"]

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        return schema(
            subject="FastAPI Engineer — CloudNine",
            body="Hi Samir, excited about CloudNine.",
            alternatives=[],
            personalization_explanation="Matched FastAPI.",
            used_fact_ids=[],
        )

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )
    draft = client.post(
        "/api/v1/outreach/drafts/generate",
        headers=headers,
        json={"contact_id": contact_id},
    ).json()

    # Unapproved draft cannot be queued
    q_unapproved = client.post(f"/api/v1/outreach/drafts/{draft['id']}/queue", headers=headers)
    assert q_unapproved.status_code == 400

    # Approve and queue
    client.patch(f"/api/v1/outreach/drafts/{draft['id']}", headers=headers, json={"approved": True})
    q1 = client.post(f"/api/v1/outreach/drafts/{draft['id']}/queue", headers=headers)
    assert q1.status_code == 201
    msg_id = q1.json()["id"]

    # Duplicate queue returns same message (idempotent)
    q2 = client.post(f"/api/v1/outreach/drafts/{draft['id']}/queue", headers=headers)
    assert q2.status_code == 201
    assert q2.json()["id"] == msg_id

    # 4. Send message & verify idempotency
    s1 = client.post(f"/api/v1/outreach/messages/{msg_id}/send", headers=headers)
    assert s1.status_code == 200
    assert s1.json()["gmail_message_id"] == "gm_msg_101"
    assert s1.json()["gmail_thread_id"] == "gm_thr_202"
    assert send_calls["count"] == 1

    # Second send call returns existing sent message without hitting Gmail API again
    s2 = client.post(f"/api/v1/outreach/messages/{msg_id}/send", headers=headers)
    assert s2.status_code == 200
    assert send_calls["count"] == 1

    # Inbox now shows the thread
    inbox = client.get("/api/v1/outreach/inbox", headers=headers)
    assert inbox.status_code == 200
    assert len(inbox.json()) == 1
    assert inbox.json()[0]["gmail_thread_id"] == "gm_thr_202"

    get_settings.cache_clear()
