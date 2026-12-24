import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.profile import JSONType
from app.models.user import utc_now


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    normalized_url: Mapped[str] = mapped_column(
        String(1024), index=True, default="", nullable=False
    )
    job_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    application_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extraction_source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    extraction_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class JobAnalysis(Base):
    __tablename__ = "job_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    required_skills_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    preferred_skills_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    responsibilities_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    requirements_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    matches_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    missing_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    unverified_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    keyword_coverage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
