import asyncio
import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai import AISetting, AIUsageLog
from app.schemas.ai import AISettingUpdateRequest, StructuredJobExtraction
from app.schemas.automation import ApplicationFieldMetadata, ExtractedPageContentPayload
from app.services.answer_generation_service import AnswerGenerationService
from app.services.form_mapping_service import FormMappingService
from app.services.jd_extraction_service import JdExtractionService
from app.services.job_analysis_service import JobAnalysisService
from app.services.openrouter_service import OpenRouterService


def _register(client: TestClient, email: str) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Pipeline Tester"},
    )
    assert res.status_code == 201
    data = res.json()
    return str(data["access_token"]), str(data["user"]["id"])


@pytest.mark.asyncio
async def test_mapping_with_gpt4o_mini_and_gemma_includes_json_keyword(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, uid_str = _register(client, "map_models@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")

    seen_models: list[str] = []

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            seen_models.append(json["model"])
            # Enforce OpenAI/Azure json_object rule
            all_msg = " ".join(m["content"] for m in json["messages"]).lower()
            assert "json" in all_msg
            return httpx.Response(
                200,
                headers={"x-request-id": "req-map-1"},
                json={
                    "id": "gen-map-1",
                    "model": json["model"],
                    "usage": {"prompt_tokens": 90, "completion_tokens": 20},
                    "choices": [
                        {
                            "message": {
                                "content": '{"normalized_key": "linkedin_url", "confidence": 0.91, "reason": "Profile link label"}'
                            }
                        }
                    ],
                },
            )

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    field = ApplicationFieldMetadata(
        field_id="custom_link_1",
        tag="input",
        type="text",
        label="Professional Profile URL",
        placeholder="https://...",
    )

    # 1. GPT-4o-mini
    OpenRouterService.update_task_setting(
        db_session, uid, AISettingUpdateRequest(task="mapping", model="openai/gpt-4o-mini")
    )
    res_gpt = await FormMappingService._ai_classify_ambiguous_field(db_session, user_id=uid, field=field)
    assert res_gpt is not None
    assert res_gpt.semantic_field == "linkedin_url"

    # 2. Gemma 4 31B preserved as configurable alternative
    OpenRouterService.update_task_setting(
        db_session, uid, AISettingUpdateRequest(task="mapping", model="google/gemma-4-31b-it:free")
    )
    res_gemma = await FormMappingService._ai_classify_ambiguous_field(db_session, user_id=uid, field=field)
    assert res_gemma is not None
    assert res_gemma.semantic_field == "linkedin_url"
    assert seen_models == ["openai/gpt-4o-mini", "google/gemma-4-31b-it:free"]


@pytest.mark.asyncio
async def test_extraction_deterministic_skips_llm_and_fallback_uses_gpt4o_mini(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, uid_str = _register(client, "extract_layers@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")

    call_count = 0

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            all_msg = " ".join(m["content"] for m in json["messages"]).lower()
            assert "json" in all_msg
            return httpx.Response(
                200,
                json={
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 180, "completion_tokens": 60},
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"job_title":"Backend Engineer","company_name":"Acme",'
                                    '"location":"Remote","work_mode":"Remote","employment_type":"Full-time",'
                                    '"salary":"","experience_requirements":"3+ years",'
                                    '"responsibilities":["Build APIs"],"required_skills":["Python"],'
                                    '"preferred_skills":[],"qualifications":[],"missing_fields":["salary"],'
                                    '"evidence":{"required_skills":"Python"}}'
                                )
                            }
                        }
                    ],
                },
            )

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    # Layer 1 (JSON-LD): reliable deterministic extraction MUST NOT call LLM
    det_payload = ExtractedPageContentPayload(
        job_title="Software Engineer",
        company_name="Example",
        job_description="Build Python services and APIs.\nRequirements:\n- Python\n- SQL",
        extraction_source="json_ld",
        jd_status="EXTRACTED",
        completeness_score=0.85,
        responsibilities=["Build Python services"],
        required_skills=["Python", "SQL"],
    )
    norm_det, ai_used_det = await JdExtractionService.enrich_if_needed(db_session, uid, det_payload)
    assert ai_used_det is False
    assert call_count == 0
    assert norm_det["required_skills"] == ["Python", "SQL"]

    # Layer 5 (LLM fallback): PARTIAL & incomplete -> calls openai/gpt-4o-mini
    partial_payload = ExtractedPageContentPayload(
        job_title="",
        company_name="",
        job_description="We need someone awesome to join our engineering group for backend work in Python.",
        extraction_source="visible_text",
        jd_status="PARTIAL",
        completeness_score=0.30,
    )
    norm_ai, ai_used = await JdExtractionService.enrich_if_needed(db_session, uid, partial_payload)
    assert ai_used is True
    assert call_count == 1
    assert norm_ai["job_title"] == "Backend Engineer"


@pytest.mark.asyncio
async def test_429_retry_after_and_fallback_without_mutating_user_settings(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, uid_str = _register(client, "fallback_429@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")
    monkeypatch.setattr(settings, "openrouter_default_model", "openai/gpt-4o-mini")

    OpenRouterService.update_task_setting(
        db_session, uid, AISettingUpdateRequest(task="analysis", model="z-ai/glm-5.3:free")
    )

    called_models: list[str] = []

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            called_models.append(json["model"])
            if json["model"] == "z-ai/glm-5.3:free":
                return httpx.Response(
                    429,
                    headers={"retry-after": "0.2", "x-request-id": "req-429"},
                    json={
                        "error": {
                            "message": "Provider returned error",
                            "code": 429,
                            "metadata": {
                                "raw": "z-ai/glm-5.3:free is temporarily rate-limited upstream",
                                "provider_error_code": "overloaded",
                            },
                        }
                    },
                )
            return httpx.Response(
                200,
                headers={"x-request-id": "req-fb-ok"},
                json={
                    "id": "gen-fb-ok",
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 110, "completion_tokens": 35},
                    "choices": [{"message": {"content": '{"title": "Engineer"}'}}],
                },
            )

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    out = await OpenRouterService.complete_structured(
        db=db_session,
        user_id=uid,
        task="analysis",
        system_prompt="Return JSON.",
        user_prompt="Extract title.",
        response_schema=StructuredJobExtraction,
        max_retries=2,
    )
    assert out.title == "Engineer"
    # Should NOT repeatedly retry the unavailable :free model when fallback is available
    assert called_models == ["z-ai/glm-5.3:free", "openai/gpt-4o-mini"]

    # User's AISetting must remain untouched
    setting = db_session.scalar(
        select(AISetting).where(AISetting.user_id == uid, AISetting.task == "analysis")
    )
    assert setting is not None
    assert setting.model == "z-ai/glm-5.3:free"

    logs = list(db_session.scalars(select(AIUsageLog).where(AIUsageLog.user_id == uid)))
    statuses = {l.status for l in logs}
    assert "RATE_LIMITED" in statuses
    assert "SUCCESS" in statuses
    success_log = next(l for l in logs if l.status == "SUCCESS")
    assert success_log.configured_model == "z-ai/glm-5.3:free"
    assert success_log.actual_model == "openai/gpt-4o-mini"
    assert success_log.fallback_used is True


@pytest.mark.asyncio
async def test_distinct_error_statuses_for_invalid_json_schema_auth_and_invalid_request(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, uid_str = _register(client, "err_cats@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")
    monkeypatch.setattr(settings, "openrouter_default_model", "openai/gpt-4o-mini")

    mode = "invalid_json"
    attempts = 0

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            if mode == "invalid_json":
                return httpx.Response(
                    200,
                    json={
                        "model": "openai/gpt-4o-mini",
                        "usage": {"prompt_tokens": 50, "completion_tokens": 10},
                        "choices": [{"message": {"content": "NOT_JSON_AT_ALL"}}],
                    },
                )
            if mode == "schema_fail":
                return httpx.Response(
                    200,
                    json={
                        "model": "openai/gpt-4o-mini",
                        "usage": {"prompt_tokens": 50, "completion_tokens": 10},
                        "choices": [{"message": {"content": '{"required_skills": "not_a_list"}'}}],
                    },
                )
            if mode == "auth_401":
                return httpx.Response(401, json={"error": {"message": "Invalid Bearer sk-secretkey12345"}})
            return httpx.Response(400, json={"error": {"message": "Bad request param", "code": 400}})

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    for m, expected_status in (
        ("invalid_json", "RESPONSE_PARSE_ERROR"),
        ("schema_fail", "RESPONSE_PARSE_ERROR"),
        ("auth_401", "AUTH_ERROR"),
        ("bad_400", "INVALID_REQUEST"),
    ):
        mode = m
        attempts = 0
        with pytest.raises(Exception):
            await OpenRouterService.complete_structured(
                db=db_session,
                user_id=uid,
                task="mapping",
                system_prompt="Return JSON.",
                user_prompt="Test",
                response_schema=StructuredJobExtraction,
                max_retries=2,
            )
        # Non-transient errors must NOT retry
        assert attempts == 1
        latest = list(
            db_session.scalars(select(AIUsageLog).where(AIUsageLog.user_id == uid))
        )[-1]
        assert latest is not None
        assert latest.status == expected_status
        assert "sk-secretkey12345" not in latest.provider_error_message


@pytest.mark.asyncio
async def test_analysis_cache_deduplication_and_token_reduction(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, uid_str = _register(client, "cache_opt@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    headers = {"Authorization": f"Bearer {token}"}
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")

    # Seed many skills & experiences to verify Answer token reduction
    for i in range(25):
        client.post("/api/v1/profile/skills", headers=headers, json={"name": f"Skill_{i}_Extra"})
    for i in range(6):
        client.post(
            "/api/v1/profile/experiences",
            headers=headers,
            json={
                "organization": f"Company {i}",
                "role": f"Engineer {i}",
                "start_date": "2020",
                "end_date": "2024",
                "description": ("Built scalable Python FastAPI services. " * 25),
            },
        )

    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "job_url": f"https://example.com/jobs/{uuid4()}",
            "title": "Backend Python Engineer",
            "company": "TargetCo",
            "description": "Python FastAPI PostgreSQL. " * 100,
        },
    )
    assert job_res.status_code == 201
    job_id = UUID(job_res.json()["id"])

    openrouter_calls = 0
    captured_prompts: list[str] = []

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            nonlocal openrouter_calls
            openrouter_calls += 1
            captured_prompts.append(json["messages"][1]["content"])
            await asyncio.sleep(0.02)
            if "responsibilities" in json["messages"][0]["content"]:
                content = '{"title":"Backend Python Engineer","required_skills":["Python"]}'
            else:
                content = '{"answer":"I have Python experience.","confidence":0.9,"status":"READY_FOR_REVIEW","supporting_fact_ids":[],"missing_information":[]}'
            return httpx.Response(
                200,
                json={
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 450, "completion_tokens": 40},
                    "choices": [{"message": {"content": content}}],
                },
            )

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    # Concurrent duplicate analysis calls -> only 1 OpenRouter call
    a1, a2 = await asyncio.gather(
        JobAnalysisService.analyze_job(db_session, uid, job_id),
        JobAnalysisService.analyze_job(db_session, uid, job_id),
    )
    assert a1.id == a2.id
    assert openrouter_calls == 1

    # Cached repeat call -> still 1 OpenRouter call
    a3 = await JobAnalysisService.analyze_job(db_session, uid, job_id)
    assert a3.id == a1.id
    assert openrouter_calls == 1

    # Answer generation uses compact relevant context (well under 4000 chars vs 30k+ raw)
    await AnswerGenerationService.resolve_or_generate(
        db_session, user_id=uid, question="Why are you a fit for Python FastAPI?", job_id=job_id
    )
    answer_prompt = captured_prompts[-1]
    assert len(answer_prompt) < 4000


@pytest.mark.asyncio
async def test_402_credit_limit_reduces_max_tokens_and_retries(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, uid_str = _register(client, "credit_402@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test-key")

    OpenRouterService.update_task_setting(
        db_session,
        uid,
        AISettingUpdateRequest(task="resume", model="openai/gpt-4o-mini", max_tokens=2000),
    )

    seen_max_tokens: list[int] = []

    class MockClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockClient":
            return self

        async def __aexit__(self, *args: Any) -> bool:
            return False

        async def post(self, url: str, headers: dict, json: dict) -> httpx.Response:
            seen_max_tokens.append(int(json["max_tokens"]))
            if json["max_tokens"] > 1865:
                return httpx.Response(
                    402,
                    json={
                        "error": {
                            "code": 402,
                            "message": (
                                "This request requires more credits, or fewer max_tokens. "
                                "You requested up to 2000 tokens, but can only afford 1865."
                            ),
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 100, "completion_tokens": 40},
                    "choices": [{"message": {"content": '{"title": "Backend Engineer"}'}}],
                },
            )

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", MockClient)

    out = await OpenRouterService.complete_structured(
        db=db_session,
        user_id=uid,
        task="resume",
        system_prompt="Return JSON.",
        user_prompt="Test",
        response_schema=StructuredJobExtraction,
    )
    assert out.title == "Backend Engineer"
    assert seen_max_tokens == [2000, 1765]
