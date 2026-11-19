from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[4]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Intelligence Platform API"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str
    direct_database_url: str | None = None
    valkey_url: str = "redis://valkey:6379/0"
    social_api_keys: str
    internal_service_token: SecretStr
    agent1_url: str
    agent1_timeout_seconds: float = 180
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    default_report_window_days: int = 30
    email_enabled: bool = False
    resend_api_key: SecretStr | None = None
    email_from: str = "Exposure Reports <reports@example.com>"
    scheduler_poll_seconds: int = 30
    outbox_poll_seconds: int = 2
    agent1_evaluation_version: str = "1.0.0"

    @property
    def api_keys(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for item in self.social_api_keys.split(","):
            if ":" in item:
                key, label = item.split(":", 1)
                key, label = key.strip(), label.strip()
                if key:
                    result[key] = label or "integration"
        return result


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
