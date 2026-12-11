from typing import Any

import pytest
from app.schemas.automation import ApplicationFieldMetadata
from app.services.form_mapping_service import FormMappingService
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Alex Rivera"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


@pytest.mark.asyncio
async def test_semantic_mapping_distinguishes_fields_and_emits_evidence_and_statuses(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _register(client, "sem_v2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "phone": "+91-9876543210",
            "location": "Hyderabad, Telangana, India",
            "links_json": {
                "linkedin": "https://linkedin.com/in/alex",
                "github": "https://github.com/alex",
                "website": "https://alex.dev",
            },
        },
    )

    from app.models.user import User

    user = db_session.query(User).filter(User.email == "sem_v2@example.com").one()

    async def fake_ai(*args: Any, **kwargs: Any) -> Any:
        schema = kwargs["response_schema"]
        if schema.__name__ == "AmbiguousFieldClassification":
            return schema(
                normalized_key="portfolio_url",
                confidence=0.7,
                reason="Looks like a personal link field.",
            )
        return schema(answer="", status="NEEDS_USER_INPUT", missing_reason="Unknown")

    monkeypatch.setattr(
        "app.services.openrouter_service.OpenRouterService.complete_structured", fake_ai
    )

    fields = [
        ApplicationFieldMetadata(
            field_id="rec-form_1",
            tag="select",
            type="select",
            control_type="Select dropdown",
            label="Salutation",
            label_evidence="Associated HTML label",
            group_role="salutation",
        ),
        ApplicationFieldMetadata(
            field_id="rec-form_2",
            tag="input",
            type="text",
            control_type="Text input",
            label="First Name",
            label_evidence="Associated HTML label",
            group_role="primary",
        ),
        ApplicationFieldMetadata(
            field_id="inputId",
            tag="input",
            type="text",
            control_type="Text input",
            label="Previous Company",
            label_evidence="nearby_visible_label",
        ),
        ApplicationFieldMetadata(
            field_id="field-9",
            tag="input",
            type="url",
            control_type="URL input",
            label="Personal Showcase Link",
            label_evidence="Placeholder",
        ),
        ApplicationFieldMetadata(
            field_id="rec-form_99",
            tag="input",
            type="text",
            control_type="Text input",
            label="",
            label_evidence="none",
        ),
    ]

    mappings = await FormMappingService.map_fields(db_session, user_id=user.id, fields=fields)
    by_id = {m.field_id: m for m in mappings}

    assert by_id["rec-form_1"].normalized_key == "salutation"
    assert by_id["rec-form_2"].normalized_key == "first_name"
    assert by_id["rec-form_2"].mapping_status == "MAPPED"
    assert by_id["rec-form_2"].confidence_label == "High"
    assert by_id["rec-form_2"].proposed_value == "Alex"

    # Previous company is NOT mapped to current_company
    assert by_id["inputId"].normalized_key == "previous_company"

    # AI-assisted ambiguous field is marked NEEDS_REVIEW, never MAPPED/deterministic
    assert by_id["field-9"].normalized_key == "portfolio_url"
    assert by_id["field-9"].mapping_status == "NEEDS_REVIEW"
    assert by_id["field-9"].mapping_source == "ai_assisted"

    # Field with no visible label & generated ID remains UNMAPPED
    assert by_id["rec-form_99"].mapping_status == "UNMAPPED"
