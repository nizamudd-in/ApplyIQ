import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.profile import JSONType
from app.models.user import utc_now


class JobSearchPreference(Base):
    __tablename__ = "job_search_preferences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    primary_role: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    location: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    experience_level: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    work_mode: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    excluded_terms_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    custom_terms_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    enabled_providers_json: Mapped[list] = mapped_column(
        JSONType, default=lambda: ["jobspy", "firecrawl"], nullable=False
    )
    jobspy_sites_json: Mapped[list] = mapped_column(
        JSONType, default=lambda: ["indeed", "linkedin", "google"], nullable=False
    )
    results_per_provider: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class JobDiscoveryCache(Base):
    __tablename__ = "job_discovery_cache"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    cache_key: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    query_summary: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    response_json: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
