from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.profile import Certification, Education, Experience, Project, Skill
from app.models.user import User
from app.schemas.profile import (
    CandidateProfileBaseResponse,
    CertificationCreate,
    CertificationResponse,
    CertificationUpdate,
    EducationCreate,
    EducationResponse,
    EducationUpdate,
    ExperienceCreate,
    ExperienceResponse,
    ExperienceUpdate,
    FullProfileResponse,
    JsonResumeImportRequest,
    JsonResumeImportResponse,
    ProfileUpdateRequest,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    SkillCreate,
    SkillResponse,
    SkillUpdate,
    VerifyEntityRequest,
)
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=FullProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FullProfileResponse:
    return ProfileService.get_full_profile(db, current_user.id, default_email=current_user.email)


@router.put("", response_model=CandidateProfileBaseResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateProfileBaseResponse:
    profile = ProfileService.update_profile(db, current_user.id, payload)
    return CandidateProfileBaseResponse.model_validate(profile)


@router.post("/verify")
def verify_entity(
    payload: VerifyEntityRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ProfileService.verify_entity(db, current_user.id, payload)


@router.get("/export", response_model=FullProfileResponse)
def export_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FullProfileResponse:
    return ProfileService.get_full_profile(db, current_user.id, default_email=current_user.email)


@router.post("/import-json", response_model=JsonResumeImportResponse)
def import_json_resume(
    payload: JsonResumeImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JsonResumeImportResponse:
    return ProfileService.import_json_resume(db, current_user.id, payload)


# Education CRUD
@router.post("/education", response_model=EducationResponse, status_code=status.HTTP_201_CREATED)
def add_education(
    payload: EducationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EducationResponse:
    item = ProfileService.create_item(db, Education, current_user.id, "education", payload)
    return EducationResponse.model_validate(item)


@router.put("/education/{item_id}", response_model=EducationResponse)
def update_education(
    item_id: UUID,
    payload: EducationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EducationResponse:
    item = ProfileService.update_item(db, Education, current_user.id, item_id, payload)
    return EducationResponse.model_validate(item)


@router.delete("/education/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_education(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ProfileService.delete_item(db, Education, current_user.id, item_id)


# Skills CRUD
@router.post("/skills", response_model=SkillResponse, status_code=status.HTTP_201_CREATED)
def add_skill(
    payload: SkillCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SkillResponse:
    item = ProfileService.create_item(db, Skill, current_user.id, "skill", payload)
    return SkillResponse.model_validate(item)


@router.put("/skills/{item_id}", response_model=SkillResponse)
def update_skill(
    item_id: UUID,
    payload: SkillUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SkillResponse:
    item = ProfileService.update_item(db, Skill, current_user.id, item_id, payload)
    return SkillResponse.model_validate(item)


@router.delete("/skills/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_skill(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ProfileService.delete_item(db, Skill, current_user.id, item_id)


# Experiences CRUD
@router.post("/experiences", response_model=ExperienceResponse, status_code=status.HTTP_201_CREATED)
def add_experience(
    payload: ExperienceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExperienceResponse:
    item = ProfileService.create_item(db, Experience, current_user.id, "experience", payload)
    return ExperienceResponse.model_validate(item)


@router.put("/experiences/{item_id}", response_model=ExperienceResponse)
def update_experience(
    item_id: UUID,
    payload: ExperienceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExperienceResponse:
    item = ProfileService.update_item(db, Experience, current_user.id, item_id, payload)
    return ExperienceResponse.model_validate(item)


@router.delete("/experiences/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ProfileService.delete_item(db, Experience, current_user.id, item_id)


# Projects CRUD
@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def add_project(
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    item = ProfileService.create_item(db, Project, current_user.id, "project", payload)
    return ProjectResponse.model_validate(item)


@router.put("/projects/{item_id}", response_model=ProjectResponse)
def update_project(
    item_id: UUID,
    payload: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    item = ProfileService.update_item(db, Project, current_user.id, item_id, payload)
    return ProjectResponse.model_validate(item)


@router.delete("/projects/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ProfileService.delete_item(db, Project, current_user.id, item_id)


# Certifications CRUD
@router.post(
    "/certifications", response_model=CertificationResponse, status_code=status.HTTP_201_CREATED
)
def add_certification(
    payload: CertificationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CertificationResponse:
    item = ProfileService.create_item(db, Certification, current_user.id, "certification", payload)
    return CertificationResponse.model_validate(item)


@router.put("/certifications/{item_id}", response_model=CertificationResponse)
def update_certification(
    item_id: UUID,
    payload: CertificationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CertificationResponse:
    item = ProfileService.update_item(db, Certification, current_user.id, item_id, payload)
    return CertificationResponse.model_validate(item)


@router.delete("/certifications/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_certification(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ProfileService.delete_item(db, Certification, current_user.id, item_id)
