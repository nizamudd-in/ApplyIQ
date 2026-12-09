import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.profile import JSONType
from app.models.user import utc_now


class PreparationStatus(enum.StrEnum):
    CREATED = "CREATED"
    EXTRACTING = "EXTRACTING"
    ANALYZING = "ANALYZING"
    GENERATING_RESUME = "GENERATING_RESUME"
    GENERATING_ANSWERS = "GENERATING_ANSWERS"
    MAPPING_FIELDS = "MAPPING_FIELDS"
    READY_TO_AUTOFILL = "READY_TO_AUTOFILL"
    AUTOFILLING = "AUTOFILLING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ApplicationStatus(enum.StrEnum):
    SAVED = "SAVED"
    PREPARING = "PREPARING"
    APPLIED = "APPLIED"
    ASSESSMENT = "ASSESSMENT"
    INTERVIEW = "INTERVIEW"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ContextSource(enum.StrEnum):
    CURRENT_PAGE = "CURRENT_PAGE"
    PREVIOUS_JOB_PAGE = "PREVIOUS_JOB_PAGE"
    SAVED_JOB = "SAVED_JOB"
    PROFILE_ONLY = "PROFILE_ONLY"


class PreparationMode(enum.StrEnum):
    JOB_SPECIFIC = "JOB_SPECIFIC"
    PROFILE_ONLY = "PROFILE_ONLY"


class ApplicationContext(Base):
    __tablename__ = "application_contexts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), index=True, nullable=True
    )
    tab_key: Mapped[str] = mapped_column(String(128), index=True, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    normalized_source_url: Mapped[str] = mapped_column(
        String(1024), index=True, default="", nullable=False
    )
    application_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    normalized_application_url: Mapped[str] = mapped_column(
        String(1024), index=True, default="", nullable=False
    )
    job_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    company: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    has_jd: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    context_source: Mapped[ContextSource] = mapped_column(
        Enum(ContextSource, native_enum=False),
        default=ContextSource.CURRENT_PAGE,
        nullable=False,
    )
    preparation_mode: Mapped[PreparationMode] = mapped_column(
        Enum(PreparationMode, native_enum=False),
        default=PreparationMode.JOB_SPECIFIC,
        nullable=False,
    )
    context_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class Preparation(Base):
    __tablename__ = "preparations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), index=True, nullable=True
    )
    tailored_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tailored_resumes.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[PreparationStatus] = mapped_column(
        Enum(PreparationStatus, native_enum=False),
        default=PreparationStatus.CREATED,
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(128), index=True, default="", nullable=False
    )
    progress_json: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    result_json: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class AutofillLog(Base):
    __tablename__ = "autofill_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    preparation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("preparations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    field_id: Mapped[str] = mapped_column(String(255), nullable=False)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    mapping_source: Mapped[str] = mapped_column(String(64), default="deterministic", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tailored_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tailored_resumes.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, native_enum=False),
        default=ApplicationStatus.PREPARING,
        nullable=False,
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
