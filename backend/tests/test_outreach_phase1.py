import pytest
from fastapi.testclient import TestClient

from app.services.outreach.crypto import decrypt_secret, encrypt_secret
from app.services.outreach.providers import get_role_priority_tier


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Outreach Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_aes_gcm_token_encryption_roundtrip() -> None:
    secret = "ya29.a0AfH6SMBx_sample_refresh_token"
    encrypted = encrypt_secret(secret)
    assert encrypted.startswith("v1:")
    assert secret not in encrypted
    assert decrypt_secret(encrypted) == secret
    assert decrypt_secret("") == ""
    with pytest.raises(ValueError):
        decrypt_secret("invalid-format")


def test_role_priority_tier_ordering() -> None:
    assert get_role_priority_tier("HR Manager") < get_role_priority_tier("Engineering Manager")
    assert get_role_priority_tier("Talent Acquisition Specialist") < get_role_priority_tier("CTO")
    assert get_role_priority_tier("Co-founder & CEO") == 10


def test_outreach_foundation_endpoints_and_user_isolation(client: TestClient) -> None:
    alice = _register(client, "outreach_alice@example.com")
    bob = _register(client, "outreach_bob@example.com")
    alice_h = {"Authorization": f"Bearer {alice}"}
    bob_h = {"Authorization": f"Bearer {bob}"}

    # AI settings include new outreach tasks
    models_res = client.get("/api/v1/ai/models", headers=alice_h)
    assert models_res.status_code == 200
    task_names = {t["task"] for t in models_res.json()["tasks"]}
    assert {
        "contact_research",
        "company_research",
        "email_personalization",
        "reply_classification",
        "followup_generation",
    } <= task_names

    # Company creation deduplicates by normalized domain per user
    c1 = client.post(
        "/api/v1/outreach/companies",
        headers=alice_h,
        json={"name": "Acme AI", "website_url": "https://www.acme.ai/careers"},
    )
    assert c1.status_code == 201
    assert c1.json()["normalized_domain"] == "acme.ai"

    c2 = client.post(
        "/api/v1/outreach/companies",
        headers=alice_h,
        json={"name": "Acme AI Duplicate", "normalized_domain": "acme.ai"},
    )
    assert c2.status_code == 201
    assert c2.json()["id"] == c1.json()["id"]

    # Bob cannot see Alice's companies
    bob_companies = client.get("/api/v1/outreach/companies", headers=bob_h)
    assert bob_companies.status_code == 200
    assert bob_companies.json() == []

    # Campaign lifecycle + followup config
    camp = client.post(
        "/api/v1/outreach/campaigns",
        headers=alice_h,
        json={"name": "AI Internships Q1", "target_role": "AI Engineer", "daily_limit": 15},
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]
    assert camp.json()["status"] == "DRAFT"
    assert camp.json()["approval_mode"] == "HUMAN_APPROVAL"

    paused = client.post(f"/api/v1/outreach/campaigns/{camp_id}/pause", headers=alice_h)
    assert paused.status_code == 200
    assert paused.json()["status"] == "PAUSED"
    assert paused.json()["is_globally_paused"] is True

    resumed = client.post(f"/api/v1/outreach/campaigns/{camp_id}/resume", headers=alice_h)
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "ACTIVE"

    fup = client.post(
        f"/api/v1/outreach/followups/{camp_id}/configure",
        headers=alice_h,
        json={"delays_days": [3, 7, 14], "stop_on_reply": True},
    )
    assert fup.status_code == 200
    assert fup.json()["delays_days"] == [3, 7, 14]

    # Suppression & Dashboard
    sup = client.post(
        "/api/v1/outreach/suppressions",
        headers=alice_h,
        json={"email": "optout@acme.ai", "reason": "UNSUBSCRIBE"},
    )
    assert sup.status_code == 201

    dash = client.get("/api/v1/outreach/dashboard", headers=alice_h)
    assert dash.status_code == 200
    assert dash.json()["companies_count"] == 1
    assert dash.json()["campaigns_count"] == 1
    assert dash.json()["gmail_connected"] is False
