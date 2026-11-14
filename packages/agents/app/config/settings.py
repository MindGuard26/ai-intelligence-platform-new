from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="AGENT_",
        extra="ignore",
    )

    # Model provider
    MODEL_PROVIDER: Literal["openai", "groq"] = "groq"

    MODEL_NAME: str = "openai/gpt-oss-20b"

    API_KEY: SecretStr = SecretStr("")

    BASE_URL: str | None = None

    TEMPERATURE: float = Field(default=0.0, ge=0.0, le=2.0)

    REQUEST_TIMEOUT: int = Field(default=60, gt=0)

    MAX_RETRIES: int = Field(default=2, ge=0)

    MAX_OUTPUT_TOKENS: int = Field(default=4000, gt=0)

    # RAG service
    RAG_ENABLED: bool = True

    RAG_BASE_URL: str = "http://localhost:8000"

    RAG_SEARCH_PATH: str = "/api/v1/retrieval/search"

    RAG_API_KEY: SecretStr | None = None

    RAG_TOP_K: int = Field(default=10, ge=1, le=50)

    RAG_MIN_SIMILARITY: float = Field(
        default=0.65,
        ge=0.0,
        le=1.0,
    )

    RAG_TIMEOUT: int = Field(default=15, gt=0)

    # Web search
    WEB_SEARCH_ENABLED: bool = True

    TAVILY_API_KEY: SecretStr | None = None
    
    WEB_SEARCH_DEPTH: Literal["basic", "advanced"] = "advanced"

    WEB_SEARCH_MAX_RESULTS: int = Field(
        default=5,
        ge=1,
        le=10,
    )

    WEB_SEARCH_TIMEOUT: int = Field(default=20, gt=0)

    # Evaluation
    EVALUATION_VERSION: str = "1.0.0"

    PROMPT_VERSION: str = "1.0.0"

    # HIT/MISS thresholds
    MISINFORMATION_THRESHOLD: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
    )

    DISTURBING_THRESHOLD: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
    )

    FEAR_ANXIETY_THRESHOLD: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
    )

    MINIMUM_CONFIDENCE: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()