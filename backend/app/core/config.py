"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Video Drama API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://localhost:8080"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/aivideodrama"
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    temporal_address: str = "localhost:7233"
    temporal_task_queue: str = "aivideodrama-story-generation"
    hf_api_token: str | None = None
    hf_model: str | None = None
    hf_base_url: str = "https://router.huggingface.co/v1/chat/completions"
    hf_timeout_seconds: float = 120

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
