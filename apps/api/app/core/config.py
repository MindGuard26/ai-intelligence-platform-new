from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    app_name: str = "AI Intelligence Platform API"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+asyncpg://platform:platform@postgres:5432/platform"
    valkey_url: str = "redis://valkey:6379/0"
    social_api_keys: str = "dev-social-key:development"
    internal_service_token: str = "change-me-internal-token"
    agent1_url: str = "http://agent1:8100"
    agent1_timeout_seconds: float = 180
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    default_report_window_days: int = 30
    email_enabled: bool = False
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "reports@example.com"
    scheduler_poll_seconds: int = 30

    @property
    def api_keys(self) -> dict[str, str]:
        result = {}
        for item in self.social_api_keys.split(","):
            if ":" in item:
                key, label = item.split(":", 1)
                result[key.strip()] = label.strip()
        return result

@lru_cache
def get_settings() -> Settings:
    return Settings()
settings = get_settings()
