from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.models.profile import Education, Experience
from app.schemas.automation import ApplicationFieldMetadata
from app.services.form_mapping_service import (
    BatchAmbiguousFieldClassification,
    FormMappingService,
)


class _MultiSectionDB:
    def __init__(self, edus: list[SimpleNamespace], exps: list[SimpleNamespace]):
        self._edus = edus
        self._exps = exps

    def scalar(self, *args, **kwargs):
        return None

    def scalars(self, stmt, *args, **kwargs):
        txt = str(stmt)
        if "education" in txt.lower():
            return self._edus
        if "experience" in txt.lower():
            return self._exps
        return []


@pytest.mark.asyncio
async def test_repeatable_education_and_experience_sections_map_by_index():
    edus = [
        SimpleNamespace(
            institution="BIET Hyderabad",
            degree="B.Tech",
            field_of_study="CSE",
            graduation_date="2028-03",
            source_fact_ids=["edu-0"],
        ),
        SimpleNamespace(
            institution="State Junior College",
            degree="Intermediate",
            field_of_study="MPC",
            graduation_date="2024-05",
            source_fact_ids=["edu-1"],
        ),
    ]
    exps = [
        SimpleNamespace(
            organization="VeMa Nexus Solutions",
            role="Web Development Intern",
            source_fact_ids=["exp-0"],
        ),
        SimpleNamespace(
            organization="Summer of AI",
            role="AI Developer Intern",
            source_fact_ids=["exp-1"],
        ),
    ]
    db = _MultiSectionDB(edus, exps)
    fields = [
        ApplicationFieldMetadata(
            field_id="edu_0_school",
            label="University",
            section_kind="education",
            section_index=0,
        ),
        ApplicationFieldMetadata(
            field_id="edu_1_school",
            label="University",
            section_kind="education",
            section_index=1,
        ),
        ApplicationFieldMetadata(
            field_id="emp_0_company",
            label="Current Company",
            section_kind="experience",
            section_index=0,
        ),
        ApplicationFieldMetadata(
            field_id="emp_1_company",
            label="Current Company",
            section_kind="experience",
            section_index=1,
        ),
    ]

    with patch(
        "app.services.form_mapping_service.OpenRouterService.complete_structured",
        new_callable=AsyncMock,
        return_value=BatchAmbiguousFieldClassification(items=[]),
    ):
        mappings = await FormMappingService.map_fields(db, user_id=uuid4(), fields=fields)

    by_id = {m.field_id: m for m in mappings}
    assert by_id["edu_0_school"].proposed_value == "BIET Hyderabad"
    assert by_id["edu_1_school"].proposed_value == "State Junior College"
    assert by_id["emp_0_company"].proposed_value == "VeMa Nexus Solutions"
    assert by_id["emp_1_company"].proposed_value == "Summer of AI"
