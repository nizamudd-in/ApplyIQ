import asyncio
import json
import time
from typing import TypeVar
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai import AISetting, AIUsageLog
from app.schemas.ai import AIModelsResponse, AISettingResponse, AISettingUpdateRequest, AITaskName

SchemaT = TypeVar("SchemaT", bound=BaseModel)

TASK_NAMES: tuple[AITaskName, ...] = ("extraction", "analysis", "resume", "answer", "mapping")


class OpenRouterService:
    @staticmethod
    def resolve_task_config(db: Session, user_id: UUID, task: AITaskName) -> tuple[str, float, int]:
        settings = get_settings()
        custom = db.scalar(
            select(AISetting).where(AISetting.user_id == user_id, AISetting.task == task)
        )
        if custom is not None:
            return custom.model, custom.temperature, custom.max_tokens

        env_map: dict[AITaskName, str] = {
            "extraction": settings.openrouter_extraction_model,
            "analysis": settings.openrouter_analysis_model,
            "resume": settings.openrouter_resume_model,
            "answer": settings.openrouter_answer_model,
            "mapping": settings.openrouter_mapping_model,
        }
        model = env_map[task].strip() or settings.openrouter_default_model.strip()
        return model, 0.1, 2000

    @staticmethod
    def get_models_summary(db: Session, user_id: UUID) -> AIModelsResponse:
        settings = get_settings()
        custom_rows = {
            row.task: row
            for row in db.scalars(select(AISetting).where(AISetting.user_id == user_id))
        }
        tasks: list[AISettingResponse] = []
        for task in TASK_NAMES:
            if task in custom_rows:
                row = custom_rows[task]
                tasks.append(
                    AISettingResponse(
                        task=task,
                        model=row.model,
                        temperature=row.temperature,
                        max_tokens=row.max_tokens,
                        is_custom=True,
                    )
                )
            else:
                model, temp, max_tok = OpenRouterService.resolve_task_config(db, user_id, task)
                tasks.append(
                    AISettingResponse(
                        task=task,
                        model=model,
                        temperature=temp,
                        max_tokens=max_tok,
                        is_custom=False,
                    )
                )
        return AIModelsResponse(
            openrouter_configured=bool(settings.openrouter_api_key.strip()),
            tasks=tasks,
        )

    @staticmethod
    def update_task_setting(
        db: Session, user_id: UUID, payload: AISettingUpdateRequest
    ) -> AISettingResponse:
        existing = db.scalar(
            select(AISetting).where(AISetting.user_id == user_id, AISetting.task == payload.task)
        )
        if existing is None:
            existing = AISetting(
                user_id=user_id,
                task=payload.task,
                model=payload.model.strip(),
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
            db.add(existing)
        else:
            existing.model = payload.model.strip()
            existing.temperature = payload.temperature
            existing.max_tokens = payload.max_tokens
        db.commit()
        db.refresh(existing)
        return AISettingResponse(
            task=existing.task,
            model=existing.model,
            temperature=existing.temperature,
            max_tokens=existing.max_tokens,
            is_custom=True,
        )

    @staticmethod
    async def complete_structured(
        db: Session,
        user_id: UUID,
        task: AITaskName,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        max_retries: int = 2,
        timeout_seconds: float = 30.0,
    ) -> SchemaT:
        settings = get_settings()
        api_key = settings.openrouter_api_key.strip()
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENROUTER_API_KEY is not configured on the backend.",
            )

        model, temperature, max_tokens = OpenRouterService.resolve_task_config(db, user_id, task)
        if not model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No model configured for AI task '{task}'.",
            )

        url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.frontend_url,
            "X-Title": "AI JobPilot",
        }
        body = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        start = time.monotonic()
        last_error = "UNKNOWN_ERROR"
        prompt_tokens = 0
        completion_tokens = 0

        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                    resp = await client.post(url, headers=headers, json=body)

                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP_{resp.status_code}"
                    if attempt < max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    OpenRouterService._log_usage(
                        db,
                        user_id=user_id,
                        task=task,
                        model=model,
                        prompt_tokens=0,
                        completion_tokens=0,
                        latency_ms=int((time.monotonic() - start) * 1000),
                        status_label="RATE_LIMITED"
                        if resp.status_code == 429
                        else "PROVIDER_ERROR",
                    )
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"AI provider returned status {resp.status_code}.",
                    )

                if resp.status_code >= 400:
                    OpenRouterService._log_usage(
                        db,
                        user_id=user_id,
                        task=task,
                        model=model,
                        prompt_tokens=0,
                        completion_tokens=0,
                        latency_ms=int((time.monotonic() - start) * 1000),
                        status_label="CLIENT_ERROR",
                    )
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"AI provider rejected request ({resp.status_code}).",
                    )

                data = resp.json()
                usage = data.get("usage") or {}
                prompt_tokens = int(usage.get("prompt_tokens") or 0)
                completion_tokens = int(usage.get("completion_tokens") or 0)
                content = data["choices"][0]["message"]["content"]
                parsed_json = OpenRouterService._extract_json_object(content)
                validated = response_schema.model_validate(parsed_json)

                OpenRouterService._log_usage(
                    db,
                    user_id=user_id,
                    task=task,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    status_label="SUCCESS",
                )
                return validated

            except (httpx.TimeoutException, httpx.RequestError):
                last_error = "TIMEOUT_OR_NETWORK"
                if attempt < max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                OpenRouterService._log_usage(
                    db,
                    user_id=user_id,
                    task=task,
                    model=model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    status_label="TIMEOUT",
                )
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="AI provider request timed out or failed to connect.",
                ) from None

            except (KeyError, IndexError, json.JSONDecodeError, ValidationError) as exc:
                OpenRouterService._log_usage(
                    db,
                    user_id=user_id,
                    task=task,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    status_label="INVALID_OUTPUT",
                )
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="AI provider returned invalid structured output.",
                ) from exc

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI provider request failed ({last_error}).",
        )

    @staticmethod
    def _extract_json_object(raw_content: str) -> dict:
        text = raw_content.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        loaded = json.loads(text)
        if not isinstance(loaded, dict):
            raise ValueError("Expected JSON object")
        return loaded

    @staticmethod
    def _log_usage(
        db: Session,
        *,
        user_id: UUID,
        task: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        status_label: str,
    ) -> None:
        log = AIUsageLog(
            user_id=user_id,
            task=task,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            estimated_cost=0.0,
            status=status_label,
        )
        db.add(log)
        db.commit()
