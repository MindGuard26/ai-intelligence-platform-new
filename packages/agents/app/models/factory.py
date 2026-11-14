from langchain_openai import ChatOpenAI

from app.models.config import get_model_settings


def create_chat_model() -> ChatOpenAI:
    settings = get_model_settings()

    if not settings.api_key:
        raise ValueError(
            "AGENT_API_KEY is required to initialize the evaluation model."
        )

    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.api_key,
        base_url=settings.base_url,
        temperature=settings.temperature,
        timeout=settings.timeout,
        max_retries=settings.max_retries,
        max_tokens=settings.max_output_tokens,
    )