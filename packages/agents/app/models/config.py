from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="AGENT_",
        extra="ignore",
    )

    provider: str = "openai"
    model_name: str = "gpt-4.1-mini"

    api_key: str = Field(default="")
    base_url: str | None = None

    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    timeout: int = Field(default=60, gt=0)
    max_retries: int = Field(default=2, ge=0)

    max_output_tokens: int = Field(default=3000, gt=0)


@lru_cache
def get_model_settings() -> ModelSettings:
    return ModelSettings()