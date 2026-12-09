from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.answer import AnswerStatus
from app.models.user import User
from app.schemas.answer import ApplicationAnswerResponse, ApplicationAnswerUpdate
from app.services.answer_generation_service import AnswerGenerationService

router = APIRouter(prefix="/answers", tags=["answers"])


@router.get("", response_model=list[ApplicationAnswerResponse])
def list_answers(
    status_filter: AnswerStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationAnswerResponse]:
    return AnswerGenerationService.list_answers(db, current_user.id, status_filter=status_filter)


@router.put("/{answer_id}", response_model=ApplicationAnswerResponse)
def update_answer(
    answer_id: UUID,
    payload: ApplicationAnswerUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationAnswerResponse:
    return AnswerGenerationService.update_answer(db, current_user.id, answer_id, payload)


@router.delete("/{answer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_answer(
    answer_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    AnswerGenerationService.delete_answer(db, current_user.id, answer_id)
