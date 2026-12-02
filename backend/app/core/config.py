"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    ingest_api_key: str = Field(default="sp_ingest_dev_key_change_me")
    admin_api_token: str = Field(default="sp_admin_dev_token_change_me")
    cors_origins: str = Field(default="http://localhost:5173,http://localhost:3000")

    database_url: str = Field(
        default="postgresql+asyncpg://streampulse:streampulse_dev_password@timescaledb:5432/streampulse"
    )
    database_pool_size: int = Field(default=20)
    database_max_overflow: int = Field(default=10)

    event_retention_days: int = Field(default=30)
    event_compression_days: int = Field(default=7)

    worker_poll_interval_seconds: int = Field(default=2)
    session_idle_timeout_seconds: int = Field(default=60)
    alert_eval_interval_seconds: int = Field(default=30)

    qoe_weight_startup: float = Field(default=0.25)
    qoe_weight_rebuffer: float = Field(default=0.35)
    qoe_weight_bitrate: float = Field(default=0.25)
    qoe_weight_error: float = Field(default=0.15)

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
