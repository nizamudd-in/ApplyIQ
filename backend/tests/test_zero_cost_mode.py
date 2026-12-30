from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.models.ai import AISetting, AIUsageLog
from app.models.user import User
from app.services.openrouter_service import OpenRouterService


class _DemoSchema(BaseModel):
    ok: bool


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "ZeroCost Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def _configure_zero_cost_env(monkeypatch: pytest.MonkeyPatch, **extra: str) -> None:
    monkeypatch.setenv("ZERO_COST_MODE", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-zero-cost")
    monkeypatch.setenv("OPENROUTER_DEFAULT_MODEL", "")
    monkeypatch.setenv("OPENROUTER_FALLBACK_MODEL", "")
    for k, v in extra.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_1_allowlisted_free_model_succeeds_normally(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(monkeypatch)
    token = _register(client, "zc_ok@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    user = db_session.query(User).filter(User.email == "zc_ok@example.com").one()

    put = client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={"task": "analysis", "model": "google/gemma-4-31b-it:free", "max_tokens": 500},
    )
    assert put.status_code == 200
    assert put.json()["is_zero_cost_allowed"] is True

    called_models: list[str] = []

    class FakeResp:
        status_code = 200
        headers: dict[str, str] = {}

        def json(self) -> dict[str, Any]:
            return {
                "model": "google/gemma-4-31b-it:free",
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
                "choices": [{"message": {"content": '{"ok": true}'}}],
            }

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> FakeResp:
            called_models.append(kwargs["json"]["model"])
            return FakeResp()

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", FakeClient)

    result = await OpenRouterService.complete_structured(
        db=db_session,
        user_id=user.id,
        task="analysis",
        system_prompt="Return json",
        user_prompt="ping",
        response_schema=_DemoSchema,
        max_retries=0,
    )
    assert result.ok is True
    assert called_models == ["google/gemma-4-31b-it:free"]
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_2_free_model_429_never_triggers_paid_fallback(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(
        monkeypatch,
        OPENROUTER_FALLBACK_MODEL="openai/gpt-4o-mini",
        OPENROUTER_DEFAULT_MODEL="openai/gpt-4o-mini",
    )
    token = _register(client, "zc_429@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    user = db_session.query(User).filter(User.email == "zc_429@example.com").one()

    client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={"task": "resume", "model": "google/gemma-4-31b-it:free", "max_tokens": 1000},
    )

    called_models: list[str] = []

    class Fake429Resp:
        status_code = 429
        headers: dict[str, str] = {}
        text = '{"error":{"message":"Rate limit exceeded"}}'

        def json(self) -> dict[str, Any]:
            return {"error": {"message": "Rate limit exceeded", "code": 429}}

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> Fake429Resp:
            called_models.append(kwargs["json"]["model"])
            return Fake429Resp()

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", FakeClient)

    with pytest.raises(HTTPException) as exc:
        await OpenRouterService.complete_structured(
            db=db_session,
            user_id=user.id,
            task="resume",
            system_prompt="Return json",
            user_prompt="ping",
            response_schema=_DemoSchema,
            max_retries=0,
        )
    assert exc.value.status_code == 429
    assert called_models == ["google/gemma-4-31b-it:free"]
    assert "openai/gpt-4o-mini" not in called_models
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_3_free_model_402_stops_without_paid_retry(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(
        monkeypatch,
        OPENROUTER_FALLBACK_MODEL="meta-llama/llama-3.3-70b-instruct:free",
    )
    token = _register(client, "zc_402@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    user = db_session.query(User).filter(User.email == "zc_402@example.com").one()

    client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={"task": "answer", "model": "google/gemma-4-26b-a4b-it:free", "max_tokens": 800},
    )
    called_models: list[str] = []

    class Fake402Resp:
        status_code = 402
        headers: dict[str, str] = {}
        text = '{"error":{"message":"can only afford 400 tokens"}}'

        def json(self) -> dict[str, Any]:
            return {"error": {"message": "can only afford 400 tokens", "code": 402}}

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> Fake402Resp:
            called_models.append(kwargs["json"]["model"])
            return Fake402Resp()

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", FakeClient)

    with pytest.raises(HTTPException) as exc:
        await OpenRouterService.complete_structured(
            db=db_session,
            user_id=user.id,
            task="answer",
            system_prompt="Return json",
            user_prompt="ping",
            response_schema=_DemoSchema,
            max_retries=1,
        )
    assert exc.value.status_code == 502
    assert called_models == ["google/gemma-4-26b-a4b-it:free"]
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_4_missing_config_does_not_activate_paid_default(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(monkeypatch)
    s = get_settings()
    assert s.openrouter_default_model == ""
    assert s.openrouter_fallback_model == ""

    token = _register(client, "zc_missing@example.com")
    user = db_session.query(User).filter(User.email == "zc_missing@example.com").one()

    http_called = False

    class ForbiddenClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            nonlocal http_called
            http_called = True

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", ForbiddenClient)

    with pytest.raises(HTTPException) as exc:
        await OpenRouterService.complete_structured(
            db=db_session,
            user_id=user.id,
            task="extraction",
            system_prompt="Return json",
            user_prompt="ping",
            response_schema=_DemoSchema,
        )
    assert exc.value.status_code == 403
    assert http_called is False
    get_settings.cache_clear()


def test_5_and_6_all_five_tasks_and_unapproved_free_suffix_blocked_via_api(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(monkeypatch)
    token = _register(client, "zc_tasks@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for task in ("extraction", "analysis", "resume", "answer", "mapping"):
        # Paid model rejected via direct API
        r_paid = client.put(
            "/api/v1/ai/settings",
            headers=headers,
            json={"task": task, "model": "openai/gpt-4o-mini"},
        )
        assert r_paid.status_code == 403

        # Unapproved model ending in :free STILL rejected (suffix is not sufficient!)
        r_fake_free = client.put(
            "/api/v1/ai/settings",
            headers=headers,
            json={"task": task, "model": "unknown-vendor/fake-model:free"},
        )
        assert r_fake_free.status_code == 403

    logs = db_session.query(AIUsageLog).filter(AIUsageLog.status == "ZERO_COST_BLOCKED").all()
    assert len(logs) == 10
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_7_db_paid_model_override_blocked_before_http(
    client: TestClient, db_session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_zero_cost_env(monkeypatch)
    token = _register(client, "zc_db_override@example.com")
    user = db_session.query(User).filter(User.email == "zc_db_override@example.com").one()

    # Simulate pre-existing paid model in DB
    db_session.add(
        AISetting(
            user_id=user.id,
            task="mapping",
            model="openai/gpt-4o-mini",
            temperature=0.1,
            max_tokens=500,
        )
    )
    db_session.commit()

    http_called = False

    class ForbiddenClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            nonlocal http_called
            http_called = True

    monkeypatch.setattr("app.services.openrouter_service.httpx.AsyncClient", ForbiddenClient)

    with pytest.raises(HTTPException) as exc:
        await OpenRouterService.complete_structured(
            db=db_session,
            user_id=user.id,
            task="mapping",
            system_prompt="Return json",
            user_prompt="ping",
            response_schema=_DemoSchema,
        )
    assert exc.value.status_code == 403
    assert http_called is False
    get_settings.cache_clear()
