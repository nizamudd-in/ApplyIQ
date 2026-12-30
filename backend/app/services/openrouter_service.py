import asyncio
import json
import random
import re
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

TASK_NAMES: tuple[AITaskName, ...] = (
    "extraction",
    "analysis",
    "resume",
    "answer",
    "mapping",
    "contact_research",
    "company_research",
    "email_personalization",
    "reply_classification",
    "followup_generation",
)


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
            "contact_research": settings.openrouter_contact_research_model,
            "company_research": settings.openrouter_company_research_model,
            "email_personalization": settings.openrouter_email_personalization_model,
            "reply_classification": settings.openrouter_reply_classification_model,
            "followup_generation": settings.openrouter_followup_generation_model,
        }
        default_tokens_map: dict[AITaskName, int] = {
            "mapping": 300,
            "extraction": 900,
            "analysis": 1000,
            "answer": 800,
            "resume": 1400,
            "contact_research": 900,
            "company_research": 1200,
            "email_personalization": 1000,
            "reply_classification": 400,
            "followup_generation": 800,
        }
        model = env_map[task].strip() or settings.openrouter_default_model.strip()
        return model, 0.1, default_tokens_map.get(task, 1000)

    @staticmethod
    def is_model_allowed_zero_cost(model_id: str) -> bool:
        """Explicit allowlist check — ending in ':free' alone is NOT sufficient."""
        settings = get_settings()
        cleaned = (model_id or "").strip()
        if not cleaned:
            return False
        return cleaned in settings.approved_free_models

    @staticmethod
    def _reject_zero_cost(
        db: Session,
        *,
        user_id: UUID,
        task: str,
        configured_model: str,
        blocked_model: str,
        fallback_used: bool = False,
    ) -> None:
        OpenRouterService._log_usage(
            db,
            user_id=user_id,
            task=task,
            configured_model=configured_model,
            actual_model=blocked_model,
            http_status=None,
            provider_error_code="ZERO_COST_BLOCKED",
            provider_error_message=(
                f"Blocked non-allowlisted model '{blocked_model}' under ZERO_COST_MODE=true."
            ),
            request_id="",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=0,
            retry_count=0,
            fallback_used=fallback_used,
            error_category="ZERO_COST_BLOCKED",
            status_label="ZERO_COST_BLOCKED",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Model '{blocked_model}' is blocked by ZERO_COST_MODE. "
                "Only explicitly allowlisted free models are permitted."
            ),
        )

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
                        is_zero_cost_allowed=OpenRouterService.is_model_allowed_zero_cost(
                            row.model
                        ),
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
                        is_zero_cost_allowed=OpenRouterService.is_model_allowed_zero_cost(model),
                    )
                )
        return AIModelsResponse(
            openrouter_configured=bool(settings.openrouter_api_key.strip()),
            zero_cost_mode=settings.zero_cost_mode,
            approved_free_models=sorted(settings.approved_free_models),
            tasks=tasks,
        )

    @staticmethod
    def update_task_setting(
        db: Session, user_id: UUID, payload: AISettingUpdateRequest
    ) -> AISettingResponse:
        settings = get_settings()
        model_id = payload.model.strip()
        if settings.zero_cost_mode and not OpenRouterService.is_model_allowed_zero_cost(model_id):
            OpenRouterService._reject_zero_cost(
                db,
                user_id=user_id,
                task=payload.task,
                configured_model=model_id,
                blocked_model=model_id,
            )
        existing = db.scalar(
            select(AISetting).where(AISetting.user_id == user_id, AISetting.task == payload.task)
        )
        if existing is None:
            existing = AISetting(
                user_id=user_id,
                task=payload.task,
                model=model_id,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
            db.add(existing)
        else:
            existing.model = model_id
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
            is_zero_cost_allowed=OpenRouterService.is_model_allowed_zero_cost(existing.model),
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

        configured_model, temperature, max_tokens = OpenRouterService.resolve_task_config(
            db, user_id, task
        )
        if not configured_model:
            if settings.zero_cost_mode:
                OpenRouterService._reject_zero_cost(
                    db,
                    user_id=user_id,
                    task=task,
                    configured_model="",
                    blocked_model="",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No model configured for AI task '{task}'.",
            )

        if settings.zero_cost_mode and not OpenRouterService.is_model_allowed_zero_cost(
            configured_model
        ):
            OpenRouterService._reject_zero_cost(
                db,
                user_id=user_id,
                task=task,
                configured_model=configured_model,
                blocked_model=configured_model,
            )

        candidate_models = [configured_model]
        for fb in (
            settings.openrouter_fallback_model.strip(),
            settings.openrouter_default_model.strip(),
        ):
            if not fb or fb in candidate_models:
                continue
            if settings.zero_cost_mode and not OpenRouterService.is_model_allowed_zero_cost(fb):
                # Never fall back to a non-allowlisted / paid model
                continue
            candidate_models.append(fb)

        # OpenAI/Azure reject response_format=json_object unless "json" appears in messages
        effective_system_prompt = system_prompt
        if "json" not in effective_system_prompt.lower() and "json" not in user_prompt.lower():
            effective_system_prompt = (
                f"{system_prompt.rstrip()}\n\nReturn a valid JSON object matching the requested schema."
            )

        url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.frontend_url,
            "X-Title": "AI JobPilot",
        }

        last_error = "UNKNOWN_ERROR"
        total_retries = 0

        for model_idx, active_model in enumerate(candidate_models):
            fallback_used = model_idx > 0
            # Final defense-in-depth gate right before any HTTP call leaves the backend
            if settings.zero_cost_mode and not OpenRouterService.is_model_allowed_zero_cost(
                active_model
            ):
                OpenRouterService._reject_zero_cost(
                    db,
                    user_id=user_id,
                    task=task,
                    configured_model=configured_model,
                    blocked_model=active_model,
                    fallback_used=fallback_used,
                )
            body = {
                "model": active_model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": effective_system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            start = time.monotonic()
            attempts_for_model = (max_retries + 1) if model_idx == 0 else 1
            retried_for_402 = False
            attempt = 0

            while attempt < attempts_for_model:
                prompt_tokens = 0
                completion_tokens = 0
                try:
                    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                        resp = await client.post(url, headers=headers, json=body)

                    req_id = (
                        resp.headers.get("x-request-id")
                        or resp.headers.get("openrouter-request-id")
                        or ""
                    )

                    if resp.status_code == 402 and not retried_for_402 and not settings.zero_cost_mode:
                        _, err_msg = OpenRouterService._parse_provider_error(resp)
                        m_afford = re.search(r"can only afford\s+(\d+)", err_msg, re.I)
                        if m_afford:
                            affordable = int(m_afford.group(1))
                            reduced = max(150, affordable - 100)
                            if affordable >= 250 and reduced < int(body["max_tokens"]):
                                retried_for_402 = True
                                total_retries += 1
                                body["max_tokens"] = reduced
                                continue

                    if resp.status_code == 429 or resp.status_code >= 500:
                        last_error = f"HTTP_{resp.status_code}"
                        err_code, err_msg = OpenRouterService._parse_provider_error(resp)
                        is_free_rate_limited = (
                            resp.status_code == 429
                            and active_model.endswith(":free")
                            and model_idx < len(candidate_models) - 1
                        )
                        if attempt < attempts_for_model - 1 and not is_free_rate_limited:
                            total_retries += 1
                            retry_after_raw = resp.headers.get("retry-after", "")
                            try:
                                base_delay = min(max(float(retry_after_raw), 0.2), 3.0)
                            except ValueError:
                                base_delay = 0.4 * (2**attempt)
                            jitter = random.uniform(0.05, 0.25)
                            await asyncio.sleep(base_delay + jitter)
                            attempt += 1
                            continue

                        status_label = "RATE_LIMITED" if resp.status_code == 429 else "PROVIDER_ERROR"
                        OpenRouterService._log_usage(
                            db,
                            user_id=user_id,
                            task=task,
                            configured_model=configured_model,
                            actual_model=active_model,
                            http_status=resp.status_code,
                            provider_error_code=err_code,
                            provider_error_message=err_msg,
                            request_id=req_id,
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=int((time.monotonic() - start) * 1000),
                            retry_count=total_retries,
                            fallback_used=fallback_used,
                            error_category=status_label,
                            status_label=status_label,
                        )
                        if model_idx < len(candidate_models) - 1:
                            break
                        if resp.status_code == 429:
                            raise HTTPException(
                                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                                detail=(
                                    f"AI model '{active_model}' is currently rate-limited (429). "
                                    "Please wait a moment or switch to another model in AI Settings."
                                ),
                            )
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"AI provider returned status {resp.status_code}.",
                        )

                    if resp.status_code >= 400:
                        err_code, err_msg = OpenRouterService._parse_provider_error(resp)
                        if resp.status_code in (401, 403):
                            status_label = "AUTH_ERROR"
                        elif resp.status_code in (400, 422):
                            status_label = "INVALID_REQUEST"
                        else:
                            status_label = "CLIENT_ERROR"
                        OpenRouterService._log_usage(
                            db,
                            user_id=user_id,
                            task=task,
                            configured_model=configured_model,
                            actual_model=active_model,
                            http_status=resp.status_code,
                            provider_error_code=err_code,
                            provider_error_message=err_msg,
                            request_id=req_id,
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=int((time.monotonic() - start) * 1000),
                            retry_count=total_retries,
                            fallback_used=fallback_used,
                            error_category=status_label,
                            status_label=status_label,
                        )
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"AI provider rejected request ({resp.status_code}): {err_msg}",
                        )

                    data = resp.json()
                    req_id = req_id or str(data.get("id") or "")
                    actual_model = str(data.get("model") or active_model)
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
                        configured_model=configured_model,
                        actual_model=actual_model,
                        http_status=resp.status_code,
                        provider_error_code="",
                        provider_error_message="",
                        request_id=req_id,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        latency_ms=int((time.monotonic() - start) * 1000),
                        retry_count=total_retries,
                        fallback_used=fallback_used,
                        error_category="",
                        status_label="SUCCESS",
                    )
                    return validated

                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    last_error = "TIMEOUT_OR_NETWORK"
                    if attempt < attempts_for_model - 1:
                        total_retries += 1
                        await asyncio.sleep(0.4 * (2**attempt) + random.uniform(0.05, 0.25))
                        attempt += 1
                        continue
                    OpenRouterService._log_usage(
                        db,
                        user_id=user_id,
                        task=task,
                        configured_model=configured_model,
                        actual_model=active_model,
                        http_status=None,
                        provider_error_code=type(exc).__name__,
                        provider_error_message=OpenRouterService._sanitize_error_message(str(exc)),
                        request_id="",
                        prompt_tokens=0,
                        completion_tokens=0,
                        latency_ms=int((time.monotonic() - start) * 1000),
                        retry_count=total_retries,
                        fallback_used=fallback_used,
                        error_category="TIMEOUT",
                        status_label="TIMEOUT",
                    )
                    if model_idx < len(candidate_models) - 1:
                        break
                    raise HTTPException(
                        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                        detail="AI provider request timed out or failed to connect.",
                    ) from None

                except (KeyError, IndexError, ValueError, json.JSONDecodeError, ValidationError) as exc:
                    OpenRouterService._log_usage(
                        db,
                        user_id=user_id,
                        task=task,
                        configured_model=configured_model,
                        actual_model=active_model,
                        http_status=200,
                        provider_error_code=type(exc).__name__,
                        provider_error_message=OpenRouterService._sanitize_error_message(str(exc)),
                        request_id="",
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        latency_ms=int((time.monotonic() - start) * 1000),
                        retry_count=total_retries,
                        fallback_used=fallback_used,
                        error_category="RESPONSE_PARSE_ERROR",
                        status_label="RESPONSE_PARSE_ERROR",
                    )
                    if model_idx < len(candidate_models) - 1:
                        last_error = "RESPONSE_PARSE_ERROR"
                        break
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="AI provider returned invalid structured output.",
                    ) from exc

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI provider request failed ({last_error}).",
        )

    @staticmethod
    def _sanitize_error_message(msg: str) -> str:
        cleaned = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "sk-***", msg or "")
        cleaned = re.sub(r"Bearer\s+[A-Za-z0-9._-]+", "Bearer ***", cleaned, flags=re.I)
        return cleaned.strip()[:480]

    @staticmethod
    def _parse_provider_error(resp: httpx.Response) -> tuple[str, str]:
        try:
            payload = resp.json()
            err = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(err, dict):
                meta = err.get("metadata") if isinstance(err.get("metadata"), dict) else {}
                code = str(meta.get("provider_error_code") or err.get("code") or "")[:80]
                raw = str(meta.get("raw") or err.get("message") or resp.text)
                return code, OpenRouterService._sanitize_error_message(raw)
        except Exception:
            pass
        return str(resp.status_code), OpenRouterService._sanitize_error_message(resp.text)

    @staticmethod
    def _repair_truncated_json(text: str) -> str:
        s = re.sub(r",\s*([}\]])", r"\1", text.strip())
        in_str = False
        escaped = False
        stack: list[str] = []
        for ch in s:
            if escaped:
                escaped = False
                continue
            if ch == "\\" and in_str:
                escaped = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch in "{[":
                    stack.append("}" if ch == "{" else "]")
                elif ch in "}]" and stack and stack[-1] == ch:
                    stack.pop()
        if in_str:
            s += '"'
        s = re.sub(r",\s*$", "", s)
        while stack:
            s += stack.pop()
        return s

    @staticmethod
    def _extract_json_object(raw_content: str) -> dict:
        text = re.sub(r"<(?:think|thought)>[\s\S]*?</(?:think|thought)>", "", raw_content, flags=re.I).strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            loaded = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            if start == -1:
                raise
            end = text.rfind("}")
            candidate = text[start : end + 1] if end > start else text[start:]
            try:
                loaded = json.loads(re.sub(r",\s*([}\]])", r"\1", candidate))
            except json.JSONDecodeError:
                repaired = OpenRouterService._repair_truncated_json(candidate)
                loaded = json.loads(repaired)
        if not isinstance(loaded, dict):
            raise ValueError("Expected JSON object")
        return loaded

    @staticmethod
    def _log_usage(
        db: Session,
        *,
        user_id: UUID,
        task: str,
        configured_model: str,
        actual_model: str,
        http_status: int | None,
        provider_error_code: str,
        provider_error_message: str,
        request_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        retry_count: int,
        fallback_used: bool,
        error_category: str,
        status_label: str,
    ) -> None:
        log = AIUsageLog(
            user_id=user_id,
            task=task,
            model=actual_model or configured_model,
            configured_model=configured_model,
            actual_model=actual_model,
            http_status=http_status,
            provider_error_code=provider_error_code[:80],
            provider_error_message=provider_error_message[:500],
            request_id=request_id[:120],
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            retry_count=retry_count,
            fallback_used=fallback_used,
            error_category=error_category[:64],
            estimated_cost=0.0,
            status=status_label,
        )
        db.add(log)
        db.commit()
