from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limit_ai_requests
from app.models.ai import AIUsageLog
from app.models.user import User
from app.schemas.ai import (
    AIModelsResponse,
    AISettingResponse,
    AISettingUpdateRequest,
    AIUsageLogResponse,
    AnalyzeJobRequest,
)
from app.schemas.answer import ApplicationAnswerResponse, GenerateAnswerRequest
from app.schemas.automation import FieldMappingItem, MapFieldsRequest
from app.schemas.job import JobAnalysisResponse
from app.schemas.tailored_resume import TailoredResumeResponse, TailorResumeRequest
from app.services.answer_generation_service import AnswerGenerationService
from app.services.form_mapping_service import FormMappingService
from app.services.job_analysis_service import JobAnalysisService
from app.services.openrouter_service import OpenRouterService
from app.services.resume_tailoring_service import ResumeTailoringService

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post(
    "/analyze-job",
    response_model=JobAnalysisResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def analyze_job(
    payload: AnalyzeJobRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobAnalysisResponse:
    analysis = await JobAnalysisService.analyze_job(db, current_user.id, payload.job_id)
    return JobAnalysisResponse.model_validate(analysis)


@router.post("/tailor-resume", response_model=TailoredResumeResponse)
async def tailor_resume(
    payload: TailorResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredResumeResponse:
    return await ResumeTailoringService.tailor_resume(
        db,
        user_id=current_user.id,
        job_id=payload.job_id,
        job_description=payload.job_description,
        job_title=payload.job_title,
        company=payload.company,
        master_resume_id=payload.master_resume_id,
        template=payload.template,
    )


@router.post("/generate-answer", response_model=ApplicationAnswerResponse)
async def generate_answer(
    payload: GenerateAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationAnswerResponse:
    return await AnswerGenerationService.resolve_or_generate(
        db,
        user_id=current_user.id,
        question=payload.question,
        job_id=payload.job_id,
    )


@router.post("/map-fields", response_model=list[FieldMappingItem])
async def map_fields(
    payload: MapFieldsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FieldMappingItem]:
    return await FormMappingService.map_fields(
        db,
        user_id=current_user.id,
        fields=payload.fields,
        job_id=payload.job_id,
    )


@router.get("/models", response_model=AIModelsResponse)
def get_models(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIModelsResponse:
    return OpenRouterService.get_models_summary(db, current_user.id)


@router.put("/settings", response_model=AISettingResponse)
def update_ai_setting(
    payload: AISettingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AISettingResponse:
    return OpenRouterService.update_task_setting(db, current_user.id, payload)


@router.get("/usage", response_model=list[AIUsageLogResponse])
def get_ai_usage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AIUsageLogResponse]:
    logs = db.scalars(
        select(AIUsageLog)
        .where(AIUsageLog.user_id == current_user.id)
        .order_by(AIUsageLog.created_at.desc())
        .limit(100)
    )
    return [AIUsageLogResponse.model_validate(log) for log in logs]
