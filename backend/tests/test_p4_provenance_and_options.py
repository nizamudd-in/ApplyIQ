from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.schemas.automation import ApplicationFieldMetadata
from app.services.form_mapping_service import (
    BatchOptionResolution,
    BatchOptionResolutionItem,
    FormMappingService,
)


class _DummyDB:
    def __init__(self, profile=None, edu=None):
        self._profile = profile
        self._edu = edu

    def scalar(self, *args, **kwargs):
        return self._profile

    def scalars(self, stmt, *args, **kwargs):
        txt = str(stmt).lower()
        if "education" in txt and self._edu is not None:
            return [self._edu]
        return []


@pytest.mark.asyncio
async def test_provenance_tags_and_batched_option_resolution():
    profile = SimpleNamespace(
        full_name="Mohammed Nizamuddin",
        email="nizam@example.com",
        phone="+91 9391817663",
        location="Hyderabad, Telangana, India",
        links_json={},
    )
    edu = SimpleNamespace(
        institution="BIET Hyderabad",
        degree="B.Tech",
        field_of_study="CSE",
        graduation_date="2028-03",
        source_fact_ids=["fact-edu-1"],
    )
    fields = [
        ApplicationFieldMetadata(
            field_id="email_inp",
            tag="input",
            type="email",
            label="Email",
        ),
        ApplicationFieldMetadata(
            field_id="degree_sel",
            tag="select",
            type="select",
            label="Degree",
            options=["Bachelor of Science", "Bachelor of Technology", "Master of Science"],
        ),
        ApplicationFieldMetadata(
            field_id="eeo_vet",
            tag="select",
            type="select",
            label="Veteran Status",
            options=["Yes", "No", "Prefer not to say"],
        ),
    ]

    mock_resp = BatchOptionResolution(
        items=[
            BatchOptionResolutionItem(
                field_id="degree_sel",
                matched_option="Bachelor of Technology",
                confidence=0.88,
                reason="B.Tech maps to Bachelor of Technology.",
            )
        ]
    )

    with patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
        return_value=mock_resp,
    ) as mock_llm:
        mappings = await FormMappingService.map_fields(
            _DummyDB(profile=profile, edu=edu), user_id=uuid4(), fields=fields
        )

    assert mock_llm.call_count == 1
    by_id = {m.field_id: m for m in mappings}

    assert by_id["email_inp"].provenance == "VERIFIED"
    assert by_id["degree_sel"].proposed_value == "Bachelor of Technology"
    assert by_id["degree_sel"].provenance == "INFERRED"
    assert by_id["degree_sel"].mapping_status == "NEEDS_REVIEW"
    assert by_id["eeo_vet"].provenance == "POLICY_BLOCKED"
    assert by_id["eeo_vet"].proposed_value == ""
