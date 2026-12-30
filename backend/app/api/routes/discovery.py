from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.discovery import (
    DiscoveryHistoryResponse,
    DiscoverySearchRequest,
    DiscoverySearchResponse,
    JobSearchPreferencePayload,
    JobSearchPreferenceResponse,
    QueryExpansionRequest,
    QueryExpansionResponse,
    SaveDiscoveredJobRequest,
)
from app.schemas.job import JobResponse
from app.services.discovery.discovery_service import DiscoveryService

router = APIRouter(prefix="/discovery", tags=["discovery"])


@router.get("/preferences", response_model=JobSearchPreferenceResponse)
def get_search_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSearchPreferenceResponse:
    return DiscoveryService.get_preferences(db, current_user.id)


@router.put("/preferences", response_model=JobSearchPreferenceResponse)
def update_search_preferences(
    payload: JobSearchPreferencePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSearchPreferenceResponse:
    return DiscoveryService.upsert_preferences(db, current_user.id, payload)


@router.post("/expand-queries", response_model=QueryExpansionResponse)
def expand_queries(
    payload: QueryExpansionRequest,
    current_user: User = Depends(get_current_user),
) -> QueryExpansionResponse:
    _ = current_user
    return DiscoveryService.expand_queries(payload)


@router.post("/search", response_model=DiscoverySearchResponse)
async def search_jobs(
    payload: DiscoverySearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoverySearchResponse:
    return await DiscoveryService.search_jobs(db, current_user.id, payload)


@router.get("/latest", response_model=DiscoverySearchResponse)
def get_latest_discovery_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoverySearchResponse:
    return DiscoveryService.get_latest_results(db, current_user.id)


@router.get("/history", response_model=DiscoveryHistoryResponse)
def get_discovery_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoveryHistoryResponse:
    return DiscoveryService.get_job_history(db, current_user.id)


@router.post("/save", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def save_discovered_job(
    payload: SaveDiscoveredJobRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = DiscoveryService.save_discovered_job(db, current_user.id, payload)
    return JobResponse.model_validate(job)
