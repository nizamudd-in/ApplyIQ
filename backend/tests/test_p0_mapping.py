from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.schemas.automation import ApplicationFieldMetadata
from app.services.form_mapping_service import (
    BatchAmbiguousFieldClassification,
    BatchFieldClassificationItem,
    FormMappingService,
)


class _DummyDB:
    def scalar(self, *args, **kwargs):
        return None

    def scalars(self, *args, **kwargs):
        return []


@pytest.mark.asyncio
async def test_eeo_and_consent_blocked_from_ai_and_autofill():
    fields = [
        ApplicationFieldMetadata(
            field_id="eeo_gender",
            tag="select",
            type="select",
            label="Gender (Voluntary Self-Identification)",
            options=["Male", "Female", "Decline to self-identify"],
        ),
        ApplicationFieldMetadata(
            field_id="consent_box",
            tag="input",
            type="checkbox",
            label="I consent to the privacy policy and background check",
        ),
    ]

    with patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
    ) as mock_llm, patch(
        "app.services.form_mapping_service.AnswerGenerationService.resolve_or_generate",
        new_callable=AsyncMock,
    ) as mock_ans:
        mappings = await FormMappingService.map_fields(
            _DummyDB(), user_id=uuid4(), fields=fields
        )

    assert mock_llm.call_count == 0
    assert mock_ans.call_count == 0
    assert len(mappings) == 2
    for m in mappings:
        assert m.mapping_source == "policy_blocked"
        assert m.proposed_value == ""
        assert m.status == "NEEDS_USER_INPUT"
        assert m.mapping_status == "NEEDS_REVIEW"


@pytest.mark.asyncio
async def test_bipartite_assignment_prevents_unique_key_collision():
    profile = SimpleNamespace(
        full_name="Mohammed Nizamuddin",
        email="nizam@example.com",
        phone="+91 9391817663",
        location="Hyderabad",
        links_json={},
    )
    fields = [
        ApplicationFieldMetadata(
            field_id="weak_first",
            tag="input",
            type="text",
            label="Nickname",
            nearby_text="First Name",
        ),
        ApplicationFieldMetadata(
            field_id="real_first",
            tag="input",
            type="text",
            label="First Name",
            autocomplete="given-name",
        ),
    ]

    db = _DummyDB()
    db.scalar = lambda *a, **kw: profile  # type: ignore[method-assign]

    with patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
        return_value=BatchAmbiguousFieldClassification(items=[]),
    ):
        mappings = await FormMappingService.map_fields(db, user_id=uuid4(), fields=fields)

    by_id = {m.field_id: m for m in mappings}
    assert by_id["real_first"].semantic_field == "first_name"
    assert by_id["real_first"].proposed_value == "Mohammed"
    assert by_id["weak_first"].semantic_field != "first_name"


@pytest.mark.asyncio
async def test_ambiguous_fields_batched_into_single_llm_call():
    fields = [
        ApplicationFieldMetadata(field_id="f1", tag="input", type="text", label="Custom Alpha"),
        ApplicationFieldMetadata(field_id="f2", tag="input", type="text", label="Custom Beta"),
        ApplicationFieldMetadata(field_id="f3", tag="input", type="text", label="Custom Gamma"),
    ]
    batch_resp = BatchAmbiguousFieldClassification(
        items=[
            BatchFieldClassificationItem(
                field_id="f1", normalized_key="city", confidence=0.72, reason="Looks like city"
            ),
            BatchFieldClassificationItem(
                field_id="f2", normalized_key="UNMAPPED", confidence=0.2, reason="Unknown"
            ),
        ]
    )

    with patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
        return_value=batch_resp,
    ) as mock_llm:
        mappings = await FormMappingService.map_fields(
            _DummyDB(), user_id=uuid4(), fields=fields
        )

    assert mock_llm.call_count == 1
    by_id = {m.field_id: m for m in mappings}
    assert by_id["f1"].mapping_status == "NEEDS_REVIEW"
    assert by_id["f1"].semantic_field == "city"
    assert by_id["f2"].mapping_status == "UNMAPPED"
    assert by_id["f3"].mapping_status == "UNMAPPED"
