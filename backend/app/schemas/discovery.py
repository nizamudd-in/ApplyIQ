from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ExperienceLevel = Literal["any", "internship", "entry", "mid", "senior"]
EmploymentType = Literal["any", "full_time", "part_time", "contract", "internship"]
WorkMode = Literal["any", "remote", "hybrid", "onsite"]
DiscoveryProviderName = Literal["jobspy", "firecrawl"]


class JobSearchPreferencePayload(BaseModel):
    primary_role: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=200)
    experience_level: ExperienceLevel = "any"
    employment_type: EmploymentType = "any"
    work_mode: WorkMode = "any"
    excluded_terms: list[str] = Field(default_factory=list, max_length=30)
    custom_terms: list[str] = Field(default_factory=list, max_length=20)
    enabled_providers: list[DiscoveryProviderName] = Field(
        default_factory=lambda: ["jobspy", "firecrawl"]
    )
    jobspy_sites: list[str] = Field(
        default_factory=lambda: ["indeed", "linkedin", "google"], max_length=10
    )
    results_per_provider: int = Field(default=15, ge=1, le=25)


class JobSearchPreferenceResponse(BaseModel):
    id: UUID | None = None
    primary_role: str = ""
    location: str = ""
    experience_level: ExperienceLevel = "any"
    employment_type: EmploymentType = "any"
    work_mode: WorkMode = "any"
    excluded_terms: list[str] = Field(default_factory=list)
    custom_terms: list[str] = Field(default_factory=list)
    enabled_providers: list[DiscoveryProviderName] = Field(
        default_factory=lambda: ["jobspy", "firecrawl"]
    )
    jobspy_sites: list[str] = Field(default_factory=lambda: ["indeed", "linkedin", "google"])
    results_per_provider: int = 15
    updated_at: datetime | None = None


class QueryExpansionRequest(BaseModel):
    primary_role: str = Field(min_length=1, max_length=200)
    experience_level: ExperienceLevel = "any"
    employment_type: EmploymentType = "any"
    work_mode: WorkMode = "any"
    excluded_terms: list[str] = Field(default_factory=list, max_length=30)
    custom_terms: list[str] = Field(default_factory=list, max_length=20)


class QueryExpansionResponse(BaseModel):
    primary_role: str
    generated_terms: list[str]
    active_terms: list[str]
    excluded_terms: list[str]


class DiscoverySearchRequest(JobSearchPreferencePayload):
    save_preferences: bool = True
    force_refresh: bool = False
    hours_old: int = Field(default=168, ge=1, le=720)
    page: int = Field(default=1, ge=1, le=10)


class DiscoveredJobItem(BaseModel):
    fingerprint: str
    external_job_id: str = ""
    title: str
    company: str = ""
    location: str = ""
    employment_type: str = ""
    work_mode: str = ""
    experience_level: str = ""
    description: str = ""
    source_url: str = ""
    canonical_url: str = ""
    posted_at: str = ""
    providers: list[DiscoveryProviderName] = Field(default_factory=list)
    source_labels: list[str] = Field(default_factory=list)
    provider_metadata: dict[str, Any] = Field(default_factory=dict)
    saved_job_id: UUID | None = None


class ProviderExecutionReport(BaseModel):
    provider: DiscoveryProviderName
    status: Literal["success", "failed", "skipped", "cached"]
    result_count: int = 0
    queries_executed: list[str] = Field(default_factory=list)
    cached: bool = False
    duration_ms: int = 0
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DiscoverySearchResponse(BaseModel):
    primary_role: str
    expanded_queries: list[str]
    total_results: int
    duplicates_removed: int
    saved_count: int = 0
    jobs: list[DiscoveredJobItem]
    provider_reports: dict[str, ProviderExecutionReport]


class SaveDiscoveredJobRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    company: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    employment_type: str = Field(default="", max_length=80)
    description: str = ""
    source_url: str = Field(default="", max_length=1024)
    providers: list[DiscoveryProviderName] = Field(default_factory=list)


class PersistedJobHistoryItem(BaseModel):
    job_id: UUID
    title: str
    company: str = ""
    location: str = ""
    employment_type: str = ""
    description: str = ""
    source_url: str = ""
    application_url: str = ""
    extraction_source: str = ""
    application_id: UUID | None = None
    lifecycle_status: str = "SEARCHED"
    searched_at: datetime
    applied_at: datetime | None = None
    updated_at: datetime | None = None


class DiscoveryHistoryResponse(BaseModel):
    total_count: int
    jobs: list[PersistedJobHistoryItem]
