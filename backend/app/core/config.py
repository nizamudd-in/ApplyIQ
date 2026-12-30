from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_APPROVED_FREE_MODELS: tuple[str, ...] = (
    "openrouter/free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "recursive/flint-v1.1:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "z-ai/glm-5.3:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "deepseek/deepseek-r1:free",
    "google/gemini-2.0-flash-exp:free",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    backend_url: str = Field(default="http://localhost:8000", alias="BACKEND_URL")
    frontend_url: str = Field(default="http://localhost:5173", alias="FRONTEND_URL")
    database_url: str = Field(
        default="sqlite:///./jobpilot_dev.db",
        alias="DATABASE_URL",
    )

    jwt_secret_key: str = Field(..., min_length=16, alias="JWT_SECRET_KEY")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(
        default=20, ge=1, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES"
    )
    jwt_refresh_token_expire_days: int = Field(
        default=14, ge=1, alias="JWT_REFRESH_TOKEN_EXPIRE_DAYS"
    )

    zero_cost_mode: bool = Field(default=True, alias="ZERO_COST_MODE")
    zero_cost_approved_models_raw: str = Field(
        default="", alias="ZERO_COST_APPROVED_MODELS"
    )
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL"
    )
    openrouter_default_model: str = Field(default="", alias="OPENROUTER_DEFAULT_MODEL")
    openrouter_fallback_model: str = Field(default="", alias="OPENROUTER_FALLBACK_MODEL")
    openrouter_extraction_model: str = Field(default="", alias="OPENROUTER_EXTRACTION_MODEL")
    openrouter_analysis_model: str = Field(default="", alias="OPENROUTER_ANALYSIS_MODEL")
    openrouter_resume_model: str = Field(default="", alias="OPENROUTER_RESUME_MODEL")
    openrouter_answer_model: str = Field(default="", alias="OPENROUTER_ANSWER_MODEL")
    openrouter_mapping_model: str = Field(default="", alias="OPENROUTER_MAPPING_MODEL")
    openrouter_contact_research_model: str = Field(
        default="", alias="OPENROUTER_CONTACT_RESEARCH_MODEL"
    )
    openrouter_company_research_model: str = Field(
        default="", alias="OPENROUTER_COMPANY_RESEARCH_MODEL"
    )
    openrouter_email_personalization_model: str = Field(
        default="", alias="OPENROUTER_EMAIL_PERSONALIZATION_MODEL"
    )
    openrouter_reply_classification_model: str = Field(
        default="", alias="OPENROUTER_REPLY_CLASSIFICATION_MODEL"
    )
    openrouter_followup_generation_model: str = Field(
        default="", alias="OPENROUTER_FOLLOWUP_GENERATION_MODEL"
    )

    # Career Outreach Providers, Gmail OAuth & Token Encryption
    outreach_encryption_key: str = Field(default="", alias="OUTREACH_ENCRYPTION_KEY")
    hunter_api_key: str = Field(default="", alias="HUNTER_API_KEY")
    apollo_api_key: str = Field(default="", alias="APOLLO_API_KEY")
    snov_client_id: str = Field(default="", alias="SNOV_CLIENT_ID")
    snov_client_secret: str = Field(default="", alias="SNOV_CLIENT_SECRET")
    prospeo_api_key: str = Field(default="", alias="PROSPEO_API_KEY")
    zerobounce_api_key: str = Field(default="", alias="ZEROBOUNCE_API_KEY")
    neverbounce_api_key: str = Field(default="", alias="NEVERBOUNCE_API_KEY")
    google_oauth_client_id: str = Field(default="", alias="GOOGLE_OAUTH_CLIENT_ID")
    google_oauth_client_secret: str = Field(default="", alias="GOOGLE_OAUTH_CLIENT_SECRET")
    google_oauth_redirect_uri: str = Field(
        default="http://localhost:5173/outreach/gmail/callback",
        alias="GOOGLE_OAUTH_REDIRECT_URI",
    )
    outreach_provider_timeout_seconds: float = Field(
        default=15.0, ge=3.0, le=60.0, alias="OUTREACH_PROVIDER_TIMEOUT_SECONDS"
    )
    auto_outreach_on_apply: bool = Field(default=True, alias="AUTO_OUTREACH_ON_APPLY")
    auto_outreach_send_enabled: bool = Field(default=False, alias="AUTO_OUTREACH_SEND_ENABLED")
    auto_outreach_daily_limit: int = Field(
        default=10, ge=1, le=50, alias="AUTO_OUTREACH_DAILY_LIMIT"
    )

    # Job Discovery (JobSpy + Firecrawl)
    firecrawl_api_key: str = Field(default="", alias="FIRECRAWL_API_KEY")
    firecrawl_base_url: str = Field(
        default="https://api.firecrawl.dev/v2", alias="FIRECRAWL_BASE_URL"
    )
    discovery_timeout_seconds: float = Field(
        default=30.0, ge=5.0, le=120.0, alias="DISCOVERY_TIMEOUT_SECONDS"
    )
    discovery_cache_ttl_seconds: int = Field(
        default=900, ge=0, le=86400, alias="DISCOVERY_CACHE_TTL_SECONDS"
    )

    max_upload_size_mb: int = Field(default=10, ge=1, alias="MAX_UPLOAD_SIZE_MB")
    file_storage_path: Path = Field(default=Path("./private_uploads"), alias="FILE_STORAGE_PATH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @field_validator("jwt_secret_key")
    @classmethod
    def reject_placeholder_secret_in_prod(cls, v: str, info) -> str:
        env = info.data.get("app_env", "development")
        if env == "production" and "replace_with" in v:
            raise ValueError("JWT_SECRET_KEY must be replaced with a real secret in production")
        return v

    @property
    def approved_free_models(self) -> frozenset[str]:
        raw = self.zero_cost_approved_models_raw.strip()
        if raw:
            return frozenset(m.strip() for m in raw.split(",") if m.strip())
        return frozenset(DEFAULT_APPROVED_FREE_MODELS)

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.frontend_url]
        if self.app_env == "development":
            for dev_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
