from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.schemas.automation import ApplicationFieldMetadata
from app.services.form_mapping_service import (
    BatchQuestionAnswer,
    BatchQuestionAnswerItem,
    FormMappingService,
)


class _ProfileDB:
    def __init__(self, profile, edu=None, exp=None, skills=None):
        self._profile = profile
        self._edu = edu
        self._exp = exp
        self._skills = skills or []

    def scalar(self, *args, **kwargs):
        return self._profile

    def scalars(self, stmt, *args, **kwargs):
        txt = str(stmt).lower()
        if "education" in txt and self._edu:
            return [self._edu]
        if "experience" in txt and self._exp:
            return [self._exp]
        if "skill" in txt:
            return self._skills
        return []


@pytest.mark.asyncio
async def test_unanswered_questions_drafted_with_ai_while_eeo_stays_blocked():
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
    skills = [SimpleNamespace(name="Python", source_fact_ids=["fact-sk-1"])]
    db = _ProfileDB(profile=profile, edu=edu, skills=skills)

    fields = [
        ApplicationFieldMetadata(
            field_id="avail_q",
            tag="textarea",
            type="textarea",
            label="When would you be available to join?",
        ),
        ApplicationFieldMetadata(
            field_id="lang_q",
            tag="input",
            type="radio",
            label="Select the programming language you are most comfortable with",
            options=["C++", "java", "Javascript", "Python"],
        ),
        ApplicationFieldMetadata(
            field_id="eeo_q",
            tag="select",
            type="select",
            label="Gender (Voluntary Self-Identification)",
            options=["Male", "Female"],
        ),
    ]

    mock_answer_obj = SimpleNamespace(
        id=uuid4(),
        answer="",
        confidence=0.0,
        source_type="ai_generated",
        status=SimpleNamespace(value="NEEDS_USER_INPUT"),
        supporting_fact_ids=[],
    )
    mock_batch = BatchQuestionAnswer(
        items=[
            BatchQuestionAnswerItem(
                field_id="avail_q",
                answer="Immediately available for internship / part-time; graduating March 2028.",
                confidence=0.75,
                reason="Drafted from graduation timeline.",
            ),
            BatchQuestionAnswerItem(
                field_id="lang_q",
                answer="Python",
                confidence=0.9,
                reason="Matches verified Python skill.",
            ),
        ]
    )

    with patch(
        "app.services.form_mapping_service.AnswerGenerationService.resolve_or_generate",
        new_callable=AsyncMock,
        return_value=mock_answer_obj,
    ), patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
        return_value=mock_batch,
    ):
        mappings = await FormMappingService.map_fields(db, user_id=uuid4(), fields=fields)

    by_id = {m.field_id: m for m in mappings}
    assert by_id["avail_q"].status == "READY"
    assert by_id["avail_q"].mapping_status == "MAPPED"
    assert "Immediately" in by_id["avail_q"].proposed_value
    assert by_id["lang_q"].status == "READY"
    assert by_id["lang_q"].proposed_value == "Python"
    assert by_id["eeo_q"].mapping_source == "policy_blocked"
    assert by_id["eeo_q"].proposed_value == ""
